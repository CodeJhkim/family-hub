import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

import httpx
from lxml import etree, html

from .db import settings

WEB_REQUEST = re.compile(r"웹(?:에서|으로)?\s*(?:찾아\s*줘|검색(?:해\s*줘)?)\s*[:：]?", re.IGNORECASE)
PRIVATE_QUERY = re.compile(
    r"(?:우리\s*(?:집|가족|아이|엄마|아빠)|가족\s*(?:기록|캘린더|일정)|"
    r"내\s*(?:일정|주소|전화|가족)|비밀번호|패스워드|인증\s*코드|주민\s*등록|카드\s*번호|연락처|API\s*키|"
    r"https?://|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\d{2,4}[- ]\d{3,4}[- ]\d{4})",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class WebHit:
    title: str
    url: str
    snippet: str


def public_url(value):
    if not isinstance(value, str) or any(char.isspace() for char in value):
        return None
    if value.startswith("//"):
        value = "https:" + value
    if value.startswith("/l/"):
        value = "https://duckduckgo.com" + value
    try:
        parsed = urlsplit(value)
        if parsed.hostname in {"duckduckgo.com", "www.duckduckgo.com", "html.duckduckgo.com"} and parsed.path.startswith("/l/"):
            value = parse_qs(parsed.query).get("uddg", [""])[0]
            parsed = urlsplit(value)
        if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username and len(value) <= 500:
            return value
    except ValueError:
        return None
    return None


def duckduckgo(client, query):
    response = client.post("https://html.duckduckgo.com/html/", data={"q": query, "kl": "kr-kr", "kp": "1"})
    response.raise_for_status()
    root = html.fromstring(response.content)
    results = []
    for anchor in root.xpath('//a[contains(concat(" ", normalize-space(@class), " "), " result__a ")]'):
        url = public_url(anchor.get("href"))
        if not url:
            continue
        snippets = anchor.xpath(
            'ancestor::div[contains(concat(" ", normalize-space(@class), " "), " result__body ")][1]'
            '//*[contains(concat(" ", normalize-space(@class), " "), " result__snippet ")]'
        )
        snippet = snippets[0].text_content().strip() if snippets else ""
        results.append(WebHit(anchor.text_content().strip(), url, snippet))
        if len(results) == 3:
            break
    return results


def tavily(client, query, key):
    response = client.post("https://api.tavily.com/search", headers={"Authorization": f"Bearer {key}"}, json={
        "query": query, "max_results": 3, "search_depth": "basic", "safe_search": True,
    })
    response.raise_for_status()
    results = []
    for row in response.json().get("results", []):
        url = public_url(row.get("url"))
        if url and isinstance(row.get("title"), str) and isinstance(row.get("content"), str):
            results.append(WebHit(row["title"], url, row["content"]))
    return results[:3]


def search_public(query):
    """Only accepts the public terms supplied by the user, with no Hub context."""
    key = settings.tavily_api_key
    with httpx.Client(timeout=8, follow_redirects=False) as client:
        try:
            return tavily(client, query, key.get_secret_value()) if key else duckduckgo(client, query)
        except (httpx.HTTPError, etree.ParserError, ValueError, TypeError, AttributeError):
            return []
