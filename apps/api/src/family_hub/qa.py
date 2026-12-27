import json
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from threading import BoundedSemaphore

from sqlalchemy import text
from sqlalchemy.orm import Session

from .calendar import SEOUL, query_events
from .knowledge import chunks_for
from .knowledge_extract import ExtractionError, ask_local
from .models import KnowledgeDocument
from .qa_web import PRIVATE_QUERY, WEB_REQUEST, search_public

CHAT_LIMIT = BoundedSemaphore(2)
CALENDAR_WORDS = re.compile(r"일정|스케줄|캘린더|약속")
OWN = re.compile(r"(?<!\S)(?:내|제|나의|본인)\s*(?:일정|스케줄|캘린더|약속)")
STOPWORDS = {"우리", "우리집", "가족", "언제", "어떻게", "뭐야", "뭐예요", "뭔가요",
             "방법", "알려줘", "알려주세요", "보여줘", "해줘", "있어", "있는지", "어디", "찾아줘"}
PARTICLES = ("에서는", "으로는", "에서", "으로", "부터", "까지", "어요", "인가요", "에는", "은", "는", "을", "를", "이", "가", "도", "의")


@dataclass(frozen=True)
class Evidence:
    title: str
    content: str
    source: str


def schedule_window(question, now):
    midnight = datetime.combine(now.date(), time.min)
    monday = midnight - timedelta(days=midnight.weekday())
    if "다음 주말" in question:
        return monday + timedelta(days=12), monday + timedelta(days=14), "다음 주말"
    if "이번 주말" in question or "주말" in question:
        return monday + timedelta(days=5), monday + timedelta(days=7), "이번 주말"
    if "이번 주" in question:
        return monday, monday + timedelta(days=7), "이번 주"
    if "다음 주" in question or "다음주" in question:
        return monday + timedelta(days=7), monday + timedelta(days=14), "다음 주"
    if "모레" in question:
        return midnight + timedelta(days=2), midnight + timedelta(days=3), "모레"
    if "내일" in question:
        return midnight + timedelta(days=1), midnight + timedelta(days=2), "내일"
    if "오늘" in question:
        return midnight, midnight + timedelta(days=1), "오늘"
    return now, now + timedelta(days=7), "향후 7일"


def schedule_lines(events, heading):
    return [heading, *(f"• {format_when(event)} {event['title']}" for event in events)]


def format_when(event):
    start = datetime.fromisoformat(event["start_at"])
    return start.strftime("%m/%d 종일" if event["is_all_day"] else "%m/%d %H:%M")


def terms_for(question):
    result = []
    for token in re.findall(r"[가-힣A-Za-z0-9][가-힣A-Za-z0-9_-]+", question.casefold()):
        if token in STOPWORDS:
            continue
        for suffix in PARTICLES:
            if token.endswith(suffix) and len(token) - len(suffix) >= 2:
                token = token[:-len(suffix)]
                break
        if token not in STOPWORDS and token not in result:
            result.append(token)
        if len(result) == 8:
            break
    return result


def relevant_passage(content, terms, limit=420):
    folded = content.casefold()
    matches = [folded.find(term) for term in terms if term in folded]
    if not matches:
        return ""
    bounded = max(0, min(matches) - 55)
    return content[bounded:bounded + limit].strip()


def find_evidence(db, question):
    terms = terms_for(question)
    if not terms:
        return []
    exact = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
    escaped = {
        f"term{index}": "%" + term.replace("_", "\\_") + "%"
        for index, term in enumerate(terms)
    }
    matches = [f"lower(knowledge_fts.content) LIKE :{name} ESCAPE '\\'" for name in escaped]
    score = " + ".join(f"CASE WHEN {match} THEN 1 ELSE 0 END" for match in matches)
    rows = db.execute(text(
        f"SELECT knowledge_documents.id FROM knowledge_documents "
        f"JOIN knowledge_fts ON knowledge_fts.document_id = knowledge_documents.id "
        f"WHERE knowledge_documents.published = 1 "
        f"AND (knowledge_fts.rowid IN (SELECT rowid FROM knowledge_fts WHERE knowledge_fts MATCH :exact) "
        f"OR {' OR '.join(matches)}) "
        f"ORDER BY ({score}) DESC, knowledge_documents.updated_at DESC LIMIT 6"
    ), {"exact": exact, **escaped})
    result = []
    for (document_id,) in rows:
        document = db.get(KnowledgeDocument, document_id)
        narrative = "\n".join(filter(None, (document.summary, document.body)))
        passage = relevant_passage(narrative, terms)
        if passage:
            result.append(Evidence(document.title, passage, document.title))
        for row, attachment in chunks_for(db, document_id):
            selected = relevant_passage(row.content, terms)
            if selected:
                page = f" {row.page}페이지" if row.page else ""
                result.append(Evidence(document.title, selected, f"{document.title} · {attachment.filename}{page}"))
                break
        if not passage and not any(row.title == document.title for row in result):
            result.append(Evidence(document.title, (narrative or document.title)[:420], document.title))
        if len(result) >= 4:
            break
    return result[:4]


def answer_from_records(question, evidence):
    entries = [{"id": index, "excerpt": hit.content} for index, hit in enumerate(evidence, 1)]
    if not CHAT_LIMIT.acquire(blocking=False):
        return record_excerpts(evidence, "다른 질문을 처리 중입니다. 관련 기록을 먼저 보여드립니다.")
    try:
        reply = ask_local(
            "ollama",
            "질문에 답하는 원문 문장을 가장 관련 있는 자료에서 그대로 인용하세요. "
            "문장을 바꿔 쓰거나 날짜와 숫자를 생략하지 마세요. "
            "답이 없으면 answer를 빈 문자열로 반환하세요. "
            '다른 문구 없이 JSON {"answer":"답변","source_ids":[1]}을 반환하세요.',
            json.dumps({"question": question, "sources": entries}, ensure_ascii=False),
            timeout=35,
            think=False,
            json_output=True,
        )
        if reply.startswith("```"):
            reply = re.sub(r"^```(?:json)?\s*|\s*```$", "", reply)
        response = json.loads(reply)
        answer, ids = response["answer"], response["source_ids"]
        if not isinstance(answer, str) or not answer.strip() or not isinstance(ids, list) or not ids:
            raise ValueError("missing source")
        if any(type(index) is not int or not 1 <= index <= len(evidence) for index in ids):
            raise ValueError("invalid source")
        normalized = " ".join(answer.split())
        cited = [evidence[index - 1] for index in ids]
        if not any(normalized in " ".join(hit.content.split()) for hit in cited):
            raise ValueError("answer is not a source excerpt")
        references = list(dict.fromkeys(hit.source for hit in cited))
        return ["[가족 기록]", answer.strip()[:1600], "근거: " + " / ".join(references)]
    except (ExtractionError, TypeError, ValueError, KeyError):
        return record_excerpts(evidence, "확정 답변을 만들지 못했습니다. 관련 기록을 직접 확인해 주세요.")
    finally:
        CHAT_LIMIT.release()


def record_excerpts(evidence, note):
    return ["[가족 기록]", note, *(f"• {hit.source}\n{hit.content}" for hit in evidence[:3])]


def answer_question(db_engine, member_id, question, *, now=None):
    question = question.strip()
    if not question or len(question) > 350:
        return ["질문을 350자 이내로 입력해 주세요."]
    if WEB_REQUEST.search(question):
        query = WEB_REQUEST.sub("", question).strip(" :：,.!?")
        if not query or PRIVATE_QUERY.search(query) or OWN.search(query):
            return ["웹 검색에는 공개 정보만 입력해 주세요. 가족 일정이나 내부 정보는 일반 질문으로 물어보세요."]
        results = search_public(query)
        if not results:
            return ["[웹 검색] 지금은 검색 결과를 가져오지 못했습니다. 잠시 후 다시 시도해 주세요."]
        return ["[웹 검색]", *(f"• {hit.title[:130]}\n{hit.snippet[:280]}\n{hit.url}" for hit in results)]
    with Session(db_engine) as db:
        if CALENDAR_WORDS.search(question):
            start, end, label = schedule_window(question, now or datetime.now(SEOUL).replace(tzinfo=None))
            own = bool(OWN.search(question))
            events = query_events(db, start, end, member_id=member_id if own else None)
            heading = f"[가족 캘린더] {label} · {'내 일정과 가족 공통 일정' if own else '가족 전체 일정'}"
            return schedule_lines(events[:80], heading) if events else [heading, "등록된 일정이 없습니다."]
        evidence = find_evidence(db, question)
    if not evidence:
        return ["[가족 기록] 일치하는 공유 기록을 찾지 못했습니다. 핵심 단어를 바꿔 질문해 보세요."]
    return answer_from_records(question, evidence)
