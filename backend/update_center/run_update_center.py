"""Update Center 파이프라인 오케스트레이터.

collectors(나라장터/정책브리핑/네이버뉴스) → 영구 로그 적재(전부) → matcher(Top3)
→ 점수 기준으로 분기:
    - 기존 108건에 매칭됨   → update_candidates.json (검토 대기열, 변경후보 미리보기 포함)
    - 매칭 안 됐지만 AX 관련 → new_agenda_candidates.json (버리지 않고 별도 큐에 쌓음)

이 스크립트는 후보만 만든다 — 사람이 검토/승인하기 전까지 Project Master
(pledges_data.json)는 절대 건드리지 않는다. 승인 흐름(review_server.py)은 다음 단계.

재실행 안전성: 영구 로그(collected_log.jsonl)에 이미 있는 doc_id는 다시 후보로 안 올림.
또한 update_candidates.json/new_agenda_candidates.json은 매번 통째로 덮어쓰지만,
이전 실행에서 아직 검토 안 된 항목은 이번 실행 결과와 병합해서 유지한다 — 안 그러면
사람이 검토하기 전에 다음 실행이 대기열을 지워버리는 사고가 남.
"""
import sys
import os
import json
import difflib
from datetime import datetime, timezone

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
from paths import OUTPUT_DIR, BACKEND_DIR

from collectors import korea_kr_collector, naver_news_collector
# naramarket_collector는 일단 손 뗌(2026-09-07) — 나라장터 카테고리(용역/물품/공사)
# 누락 리스크가 미검증 상태라, 네이버뉴스 적재부터 안정화한 뒤 다시 붙이기로 함.
# 코드 자체는 collectors/naramarket_collector.py에 그대로 남아있어서 필요할 때 바로 재사용 가능.
from matcher import build_project_index, top_matches
from extractor import extract_change_candidates
from log_store import load_seen_doc_ids, append_entries

MIN_SCORE_TO_SURFACE = 0.15  # 실측(2026-09-07 첫 시범): 0.08은 476건 중 상당수가
# "AI"라는 단어만 겹친 완전 무관 뉴스(주식/증권 기사 등)였음. 0.15로 올리면 476→26건으로
# 줄어듦. 이 값도 완벽하진 않음(0.12~0.16 구간에 좋은/나쁜 매칭이 섞여있는 걸 육안 확인) —
# TF-IDF 문자 유사도의 한계라, 최종 필터링은 사람 검토 단계에서 하는 게 설계 의도.

# "민선9기"/"5극3특" 같은 지자체 공약 도메인 고유 용어가 있으면 TF-IDF 점수에 가산점을
# 준다. 처음엔 이걸 수집 단계의 AND 필터(무조건 있어야 통과)로 만들었다가, 실측해보니
# 648건→20건으로 과하게 줄면서 이 단어를 안 쓴 진짜 관련 기사까지 통째로 유실되는 걸
# 확인하고 "가산점" 방식으로 바꿈(2026-09-07) — 아무것도 조용히 버리지 않는 게 원칙.
REGIONAL_CONTEXT_KEYWORDS = [
    "민선9기", "민선 9기", "5극3특", "5극 3특",
    "지자체", "지방정부", "지역균형발전", "공약",
]
CONTEXT_BOOST = 0.05


def _has_regional_context(doc):
    text = f"{doc.title} {doc.body}"
    return any(k in text for k in REGIONAL_CONTEXT_KEYWORDS)


TITLE_DUP_THRESHOLD = 0.85  # 참고 블로그 사례와 동일한 값 — 같은 사건을 여러 언론사가
# 다른 URL로 보도해서 관제센터 화면이 같은 뉴스로 도배되는 문제를 막기 위함.


def _dedupe_by_title(docs, threshold=TITLE_DUP_THRESHOLD):
    """제목 유사도가 threshold 이상이면 같은 사건으로 보고 먼저 나온 것만 남긴다.
    O(n^2)이지만 문서 개수가 수백~천 단위라 실제로는 몇 초 안에 끝남."""
    kept = []
    dropped_count = 0
    for doc in docs:
        if any(difflib.SequenceMatcher(None, doc.title, k.title).ratio() >= threshold for k in kept):
            dropped_count += 1
            continue
        kept.append(doc)
    return kept, dropped_count


LOG_PATH = BACKEND_DIR / "update_center" / "data" / "collected_log.jsonl"


def _load_prior(out_path, key):
    """이전 실행 결과 중 아직 검토 안 끝난 항목만 살려서 병합에 쓴다.
    (승인/거절 상태를 추적하는 review_server.py가 아직 없어서, 지금은 모든 이전 항목이
    "아직 검토 전"이라고 가정 — 승인 흐름이 생기면 여기서 필터링을 추가해야 함.)"""
    if not out_path.exists():
        return []
    try:
        with open(out_path, encoding="utf-8") as f:
            return json.load(f).get(key, [])
    except (json.JSONDecodeError, OSError):
        return []


def _doc_id_of(entry):
    return entry.get("doc", {}).get("doc_id")


def run(days_back=14):
    print("=== 1. 수집 ===")
    docs = []
    try:
        docs += korea_kr_collector.collect(days_back=days_back)
    except Exception as e:
        print(f"[건너뜀] 정책브리핑: {e}")
    try:
        docs += naver_news_collector.collect(days_back=days_back)
    except FileNotFoundError as e:
        print(f"[건너뜀] 네이버뉴스: {e}")
    print(f"수집된 문서: {len(docs)}건")

    print("=== 2. 영구 로그 대조 (중복 재수집 제외) ===")
    seen_ids = load_seen_doc_ids(LOG_PATH)
    new_docs = [d for d in docs if d.doc_id not in seen_ids]
    print(f"신규 문서: {len(new_docs)}건 (기존 로그 {len(seen_ids)}건과 대조해 중복 {len(docs) - len(new_docs)}건 제외)")

    print("=== 2b. 제목 유사도 중복제거 (같은 사건, 다른 언론사) ===")
    new_docs, dup_dropped = _dedupe_by_title(new_docs)
    print(f"제목 유사도 {TITLE_DUP_THRESHOLD*100:.0f}% 이상 중복 {dup_dropped}건 제외 → {len(new_docs)}건 남음")

    print("=== 3. 사업 매칭 + 분기 ===")
    index = build_project_index()
    projects_by_no = {p["no"]: p for p in index["projects"]}

    new_inbox, new_agenda, log_entries = [], [], []
    for doc in new_docs:
        matches = top_matches(doc, index, k=3)
        if _has_regional_context(doc):
            for m in matches:
                m["score"] = round(m["score"] + CONTEXT_BOOST, 4)
            matches.sort(key=lambda m: -m["score"])
        surfaced = [m for m in matches if m["score"] >= MIN_SCORE_TO_SURFACE]

        if surfaced:
            top_project = projects_by_no[surfaced[0]["no"]]
            preview = extract_change_candidates(top_project, doc)
            new_inbox.append({
                "doc": doc.to_dict(), "top_matches": surfaced,
                "event_type": preview["event_type"],
                "change_candidates_preview": preview["candidates"],
                "status": "검토필요",
            })
            match_status, matched_no, match_score = "기존매칭", surfaced[0]["no"], surfaced[0]["score"]
        else:
            new_agenda.append({
                "doc": doc.to_dict(), "top_matches": matches,
                "status": "신규 아젠다 후보",
            })
            match_status, matched_no = "신규후보", None
            match_score = matches[0]["score"] if matches else 0.0

        log_entries.append({
            **doc.to_dict(),
            "matched_project_no": matched_no,
            "match_status": match_status,
            "match_score": match_score,
        })

    append_entries(LOG_PATH, log_entries)
    print(f"영구 로그 누적: +{len(log_entries)}건 → {LOG_PATH}")

    print("=== 4. 이전 미검토 항목과 병합 ===")
    candidates_path = OUTPUT_DIR / "update_candidates.json"
    agenda_path = OUTPUT_DIR / "new_agenda_candidates.json"

    prior_inbox = _load_prior(candidates_path, "inbox")
    prior_agenda = _load_prior(agenda_path, "candidates")

    seen_inbox_ids = {_doc_id_of(e) for e in new_inbox}
    inbox = new_inbox + [e for e in prior_inbox if _doc_id_of(e) not in seen_inbox_ids]

    seen_agenda_ids = {_doc_id_of(e) for e in new_agenda}
    agenda = new_agenda + [e for e in prior_agenda if _doc_id_of(e) not in seen_agenda_ids]

    inbox.sort(key=lambda x: x["top_matches"][0]["score"], reverse=True)

    now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    out = {
        "generated_at": now, "days_back": days_back,
        "collected_count": len(docs), "new_count": len(new_docs),
        "surfaced_count": len(inbox), "inbox": inbox,
    }
    with open(candidates_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    agenda_out = {
        "generated_at": now, "days_back": days_back,
        "candidate_count": len(agenda), "candidates": agenda,
    }
    with open(agenda_path, "w", encoding="utf-8") as f:
        json.dump(agenda_out, f, ensure_ascii=False, indent=1)

    print(f"검토 대기열(기존 108건 매칭): {len(inbox)}건 (이번 실행 신규 {len(new_inbox)}건 포함) → {candidates_path}")
    print(f"신규 아젠다 후보: {len(agenda)}건 (이번 실행 신규 {len(new_agenda)}건 포함) → {agenda_path}")
    return out


if __name__ == "__main__":
    run()
