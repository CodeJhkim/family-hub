from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy.orm import Session

from family_hub import knowledge
from family_hub.main import app
from family_hub.knowledge_extract import ExtractionError
from test_calendar import family, login


def prepare(family, tmp_path, monkeypatch):
    monkeypatch.setattr(knowledge, "uploads", tmp_path / "uploads")
    with Session(family) as db:
        db.connection().exec_driver_sql("PRAGMA foreign_keys=ON")
        db.connection().exec_driver_sql(
            "CREATE VIRTUAL TABLE knowledge_fts USING fts5(document_id UNINDEXED, content)"
        )
        db.commit()
    client = TestClient(app)
    login(client, 3)
    result = client.post("/api/v1/knowledge", json={"title": "우리 집 정보", "body": "분리 배출은 화요일", "tags": ["생활"]})
    assert result.status_code == 201, result.text
    return client, f"/api/v1/knowledge/{result.json()['id']}"


def test_markdown_fallback_and_search_access(family, tmp_path, monkeypatch):
    client, path = prepare(family, tmp_path, monkeypatch)
    login(client, 1)
    assert client.put("/api/v1/knowledge/settings", json={"priorities": ["ollama", "ollama", "markdown"]}).status_code == 422
    assert client.put("/api/v1/knowledge/settings", json={"priorities": ["lm_studio", "ollama", "markdown"]}).status_code == 200
    login(client, 3)
    assert client.put("/api/v1/knowledge/settings", json={"priorities": ["markdown", "unused", "unused"]}).status_code == 403
    attachment = client.post(path+"/attachments", files={"file": ("help.txt", "세탁기 오류 E04".encode(), "text/plain")})
    assert attachment.status_code == 201, attachment.text
    calls = []

    def unavailable(provider, *_):
        calls.append(provider)
        raise ExtractionError("테스트 모델 실패")

    monkeypatch.setattr(knowledge, "summarize", unavailable)
    result = client.post(path+"/extract")
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "needs_markdown"
    assert calls == ["lm_studio", "ollama"]
    imported = client.post(path+"/markdown", files={"file": ("result.md", "# 필터 청소".encode(), "text/markdown")})
    assert imported.json()["body"] == "# 필터 청소"
    assert client.put(path, json={"title":"세탁 안내", "body":imported.json()["body"], "published":True}).status_code == 200

    other = TestClient(app)
    assert other.get(path).status_code == 401
    login(other, 4)
    assert other.put(path, json={"title":"다른 사람의 수정"}).status_code == 403
    result = other.get("/api/v1/knowledge", params={"q":"E04"})
    assert result.status_code == 200, result.text
    assert result.json()[0]["matches"][0]["filename"] == "help.txt"
    attachment_path = path + f"/attachments/{attachment.json()['id']}"
    assert other.get(attachment_path).content == "세탁기 오류 E04".encode()
    assert other.get("/api/v1/knowledge", params={"q":"청소"}).json()[0]["title"] == "세탁 안내"
    assert client.delete(attachment_path).status_code == 204
    assert other.get("/api/v1/knowledge", params={"q":"E04"}).json() == []
    assert client.delete(path).status_code == 204
    assert other.get("/api/v1/knowledge", params={"q":"청소"}).json() == []


def test_image_understanding_stops_after_success_and_draft_is_private(family, tmp_path, monkeypatch):
    client, path = prepare(family, tmp_path, monkeypatch)
    image = BytesIO()
    Image.new("RGB", (64, 64), "white").save(image, format="PNG")
    assert client.post(path+"/attachments", files={"file": ("notice.png", image.getvalue(), "image/png")}).status_code == 201
    other = TestClient(app)
    login(other, 4)
    assert other.get(path).status_code == 404
    providers = []

    def fake_vision(provider, _instruction, _content, image=None):
        providers.append(provider)
        return "그림의 열린 창문" if image else "환기 방법"

    monkeypatch.setattr("family_hub.knowledge_extract.ask_local", fake_vision)
    result = client.post(path+"/extract")
    assert result.status_code == 200, result.text
    assert result.json()["summary_draft"] == "환기 방법"
    assert providers == ["ollama", "ollama"]
    assert client.get(path).json()["summary"] == ""
    assert client.put(path, json={"title":"환기", "summary":"환기 방법", "published":True}).is_success
    assert other.get("/api/v1/knowledge", params={"q":"창문"}).json()[0]["matches"][0]["filename"] == "notice.png"


def test_markdown_first_skips_models_and_docx_text_is_searchable(family, tmp_path, monkeypatch):
    client, path = prepare(family, tmp_path, monkeypatch)
    login(client, 1)
    assert client.put("/api/v1/knowledge/settings", json={"priorities": ["markdown", "ollama", "lm_studio"]}).is_success
    login(client, 3)
    raw = BytesIO()
    word = Document()
    word.add_paragraph("안전 점검표")
    word.save(raw)
    assert client.post(path+"/attachments", files={"file": ("check.docx",raw.getvalue(),"application/octet-stream")}).is_success
    monkeypatch.setattr(knowledge, "summarize", lambda *args: pytest.fail("Markdown first must skip models"))
    assert client.post(path+"/extract").json()["status"] == "needs_markdown"
    assert client.put(path,json={"title":"점검", "published":True}).is_success
    assert client.get("/api/v1/knowledge",params={"q":"점검표"}).json()[0]["matches"][0]["filename"] == "check.docx"


def test_scanned_pdf_produces_page_image_and_search_reference(family, tmp_path, monkeypatch):
    client, path = prepare(family, tmp_path, monkeypatch)
    pdf = BytesIO()
    Image.new("RGB", (200, 120), "white").save(pdf, format="PDF")
    assert client.post(path+"/attachments", files={"file": ("scan.pdf", pdf.getvalue(), "application/pdf")}).is_success
    def fake_vision(_provider, _instruction, _content, image=None):
        return "스캔 공지 테스트" if image else "공지 요약"
    monkeypatch.setattr("family_hub.knowledge_extract.ask_local", fake_vision)
    response = client.post(path+"/extract")
    assert response.json()["status"] == "ready", response.text
    assert client.put(path, json={"title":"스캔", "summary":response.json()["summary_draft"], "published":True}).is_success
    match = client.get("/api/v1/knowledge", params={"q":"테스트"}).json()[0]["matches"][0]
    assert (match["filename"], match["page"]) == ("scan.pdf", 1)
