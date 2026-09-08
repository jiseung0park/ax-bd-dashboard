"""네이버 뉴스 검색 API 수집기 — 국내 주요 언론사 키워드 검색.

2026년에 구 개발자센터 검색 API가 NAVER API HUB(네이버클라우드플랫폼)로 이관되면서
엔드포인트/인증 헤더가 바뀌었다. 아래 스펙은 공식 문서로 직접 확인한 것:
https://api.ncloud-docs.com/docs/naver-api-hub-search-news (확인일 2026-09-07)
- 엔드포인트: GET https://naverapihub.apigw.ntruss.com/search/v1/news
- 인증 헤더: X-NCP-APIGW-API-KEY-ID / X-NCP-APIGW-API-KEY (구버전의 X-Naver-Client-Id와 다름)
- 날짜 범위 파라미터가 따로 없어서(display/start/sort/format만 있음), sort=date로
  최신순 정렬 후 클라이언트에서 days_back 기준으로 잘라낸다.

썸네일: API 응답엔 이미지가 없어서, 원문 페이지의 og:image 메타태그를 별도로 가져온다
(실패해도 전체 수집은 안 죽게 조용히 None 처리).
"""
import sys
import os
import re
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "pipeline"))
from paths import INPUT_DIR

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from raw_document import RawDocument

AX_KEYWORDS = ["인공지능", "AI 전환", "AX", "디지털전환", "지능정보"]
# 도메인 컨텍스트 키워드(민선9기, 5극3특 등)는 수집 단계의 하드 필터가 아니라
# run_update_center.py의 매칭 점수 가산점으로 적용한다 — 컨텍스트 단어를 문자 그대로
# 안 쓴 진짜 관련 기사까지 수집 단계에서 통째로 유실되는 걸 막기 위함 (2026-09-07,
# 실측해보니 648건→20건으로 과하게 줄어드는 걸 확인하고 방식 변경).
NEWS_URL = "https://naverapihub.apigw.ntruss.com/search/v1/news"

# 무료 한도(하루 25,000건)엔 전혀 안 걸리는 수준이지만, 버그로 루프가 안 멈추는
# 상황 자체를 코드 레벨에서 막아두기 위한 안전장치.
MAX_CALLS_PER_RUN = 50

KST = timezone(timedelta(hours=9))
_TAG_RE = re.compile(r"</?b>")


def _load_credentials():
    """backend/inputs/secrets/naver_api_key.txt 에 'client_id,client_secret' 한 줄로 저장.
    (구 나라장터 키 파일과 같은 폴더, 같은 관례 — 크레덴셜은 절대 git 추적 안 함)"""
    key_path = INPUT_DIR / "secrets" / "naver_api_key.txt"
    if not key_path.exists():
        raise FileNotFoundError(
            f"네이버 API 키 파일이 없습니다: {key_path}\n"
            "NAVER API HUB에서 발급받은 'Client ID,Client Secret'을 콤마로 구분해 한 줄로 저장하세요."
        )
    raw = key_path.read_text(encoding="utf-8")
    # "Client ID : xxx Client Secret : yyy" 처럼 화면 문구를 통째로 복사해도 되도록
    # 레이블 단어와 콜론을 지우고 남는 값 2개만 취한다.
    cleaned = re.sub(r"(?i)\b(client|secret|id|key)\b", " ", raw).replace(":", " ")
    parts = [p for p in re.split(r"[,\s]+", cleaned.strip()) if p]
    if len(parts) != 2:
        raise ValueError(
            f"{key_path} 형식을 못 읽었습니다 — 값이 정확히 2개 있어야 하는데 {len(parts)}개 발견됨. "
            "'client_id,client_secret' 형태(레이블 없이 값만) 한 줄로 다시 저장해주세요."
        )
    return parts[0], parts[1]


def _matches_ax_keyword(text):
    text = text or ""
    return any(k.lower() in text.lower() for k in AX_KEYWORDS)


def _parse_pubdate(pub_date_str):
    """네이버 뉴스 pubDate는 RFC822 형식(예: 'Mon, 07 Sep 2026 09:00:00 +0900').
    파싱 실패해도 문서 자체는 버리지 않고 None으로 둔다 — 날짜 파싱 실패가 데이터 유실로
    이어지면 안 됨."""
    try:
        dt = parsedate_to_datetime(pub_date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt
    except (TypeError, ValueError):
        return None


def _fetch_article_details(url, timeout=6):
    """원문 페이지 하나를 열어서 썸네일(og:image)과 본문 텍스트를 한 번에 가져온다
    (요청을 두 번 안 하려고 합침). 사이트마다 기사 본문 태그 구조가 다 달라서
    <p> 태그를 전부 모아 근사치로 뽑는다 — 완벽하진 않지만 API의 짧은 description보다
    는 "후속 하도급 여지" 같은 문장을 판단하기에 훨씬 낫다. 실패해도 조용히 None 반환."""
    try:
        resp = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        thumb_tag = soup.find("meta", property="og:image")
        thumbnail_url = thumb_tag.get("content") if thumb_tag else None
        paragraphs = [p.get_text(strip=True) for p in soup.find_all("p")]
        full_text = " ".join(p for p in paragraphs if len(p) > 20)[:3000] or None
        return thumbnail_url, full_text
    except Exception:
        return None, None


def collect(days_back=14, display=100, max_pages=3, fetch_article_details=True):
    client_id, client_secret = _load_credentials()
    headers = {"X-NCP-APIGW-API-KEY-ID": client_id, "X-NCP-APIGW-API-KEY": client_secret}

    # KST 기준으로 명시적으로 계산 — 실행 환경이 UTC 기반 클라우드일 경우
    # "오늘" 판단이 어긋나면서 방금 나온 최신 기사까지 다 걸러지는 사고를 방지.
    cutoff = datetime.now(KST) - timedelta(days=days_back)

    docs = {}
    calls = 0
    for kw in AX_KEYWORDS:
        for page in range(max_pages):
            if calls >= MAX_CALLS_PER_RUN:
                break
            start = page * display + 1
            if start > 1000:  # API 상한
                break
            resp = requests.get(NEWS_URL, headers=headers, params={
                "query": kw, "display": display, "start": start, "sort": "date",
            }, timeout=15)
            calls += 1
            resp.raise_for_status()
            items = resp.json().get("items", [])
            if not items:
                break

            stop_paging = False
            for it in items:
                pub_dt = _parse_pubdate(it.get("pubDate", ""))
                if pub_dt is not None and pub_dt < cutoff:
                    stop_paging = True  # sort=date라 여기부터는 더 오래된 것만 나옴
                    continue
                title = _TAG_RE.sub("", it.get("title", ""))
                description = it.get("description", "")
                if not _matches_ax_keyword(f"{title} {description}"):
                    continue
                url = it.get("originallink") or it.get("link")
                if not url or url in docs:
                    continue
                docs[url] = RawDocument(
                    source="네이버뉴스",
                    title=title,
                    body=_TAG_RE.sub("", it.get("description", "")),
                    published_at=pub_dt.strftime("%Y-%m-%d") if pub_dt else None,
                    url=url,
                )
            if stop_paging or len(items) < display:
                break

    result = list(docs.values())
    if fetch_article_details:
        for d in result:
            d.thumbnail_url, d.full_text = _fetch_article_details(d.url)
    return result


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    results = collect(fetch_article_details=False)
    print(f"네이버뉴스 AX 관련: {len(results)}건")
    for d in results[:10]:
        print(f" - [{d.published_at}] {d.title}")
