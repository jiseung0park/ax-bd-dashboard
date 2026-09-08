"""관제센터 알림 탭(예비) — update_center가 만든 검토대기/신규후보를 대시보드에 노출.

여기 뜨는 항목은 전부 "검토필요" 상태다 — 사람이 확인하기 전까지는 확정된 사실이
아니라는 걸 화면에서도 명시한다(이 프로젝트 전체의 원칙: 검증 안 된 걸 사실처럼
보여주지 않는다). update_center를 아직 한 번도 안 돌렸으면 파일이 없을 수 있어서,
그 경우 빈 상태 화면으로 대체하고 전체 빌드가 죽지 않게 한다.
"""
import sys
import json
import html
import os
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")
from paths import OUTPUT_DIR

# 판단(높음/낮음)된 버전이 있으면 그걸 우선 쓴다 — 없으면 판단 전 원본으로 폴백해서
# 빌드가 죽지 않게 한다(judged 파일은 온디맨드로 사람이 만드는 거라 항상 있진 않음).
_CANDIDATES_JUDGED = OUTPUT_DIR / "update_candidates_judged.json"
_AGENDA_JUDGED = OUTPUT_DIR / "new_agenda_candidates_judged.json"
CANDIDATES_PATH = _CANDIDATES_JUDGED if _CANDIDATES_JUDGED.exists() else OUTPUT_DIR / "update_candidates.json"
AGENDA_PATH = _AGENDA_JUDGED if _AGENDA_JUDGED.exists() else OUTPUT_DIR / "new_agenda_candidates.json"

GRADE_SHORT = {
    "1순위: 선제 제안 대상": "기획단계", "2순위: 공식 입찰 대상": "공고단계",
    "3순위: 경쟁열위": "경쟁단계", "미조사": "미조사",
}
GRADE_CLASS = {
    "1순위: 선제 제안 대상": "grade1", "2순위: 공식 입찰 대상": "grade2",
    "3순위: 경쟁열위": "grade3", "미조사": "grade0",
}


def esc(s):
    return html.escape(str(s) if s is not None else "")


def _load(path, key):
    if not path.exists():
        return None, []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data, data.get(key, [])
    except (json.JSONDecodeError, OSError):
        return None, []


candidates_meta, inbox = _load(CANDIDATES_PATH, "inbox")
agenda_meta, agenda = _load(AGENDA_PATH, "candidates")

EVENT_BADGE_CLASS = {
    "공고": "radar-badge-blue", "선정": "radar-badge-green",
    "예산": "radar-badge-amber", "협약": "radar-badge-purple",
    "기타": "radar-badge-gray",
}


def _judgment_html(item):
    """JUDGMENT_CRITERIA.md 기준으로 사람이 판단한 결과(온디맨드) — 없으면 빈 문자열
    (아직 판단 안 거친 원본 데이터일 수 있어서 그런 경우엔 배지 자체를 안 띄운다)."""
    j = item.get("judgment")
    if not j:
        return ""
    cls = "radar-judgment-high" if j == "높음" else "radar-judgment-low"
    reason = item.get("reason", "")
    return f'<div class="radar-judgment {cls}"><span class="radar-judgment-label">{esc(j)}</span>{esc(reason)}</div>'


def _thumb_html(url):
    if not url:
        return '<div class="radar-thumb radar-thumb-empty"></div>'
    return f'<div class="radar-thumb" style="background-image:url(\'{esc(url)}\')"></div>'


def _candidate_preview_html(cands):
    rows = []
    for c in cands:
        if c["field"] == "log_append":
            continue  # 로그추가는 항상 붙는 항목이라 노이즈, 카드엔 실질적 변경 후보만
        rows.append(
            f'<div class="radar-field-row">'
            f'<span class="radar-field-label">{esc(c["field_label"])}</span>'
            f'<span class="radar-field-old">{esc(c["old_value"] or "—")}</span>'
            f'<span class="radar-field-arrow">→</span>'
            f'<span class="radar-field-new">{esc(c["new_value"])}</span>'
            f'</div>'
        )
    return "".join(rows)


def _inbox_card(item):
    doc = item["doc"]
    matches = item["top_matches"]
    badge_cls = EVENT_BADGE_CLASS.get(item["event_type"], "radar-badge-gray")
    field_html = _candidate_preview_html(item["change_candidates_preview"])
    field_block = f'<div class="radar-field-block">{field_html}</div>' if field_html else ""
    # 2순위 매칭도 있으면(애매한 케이스) 작게 각주로 표시 — 1순위 확신도가 낮을 수 있다는 신호
    alt_html = ""
    if len(matches) > 1:
        alt = matches[1]
        alt_html = f'<div class="radar-alt-match">2순위 후보: {esc(alt["name"])} ({esc(alt["region"])}, {alt["score"]*100:.0f}%)</div>'
    return f'''
<div class="radar-card">
  {_thumb_html(doc.get("thumbnail_url"))}
  <div class="radar-card-body">
    <div class="radar-card-top">
      <span class="radar-badge {badge_cls}">{esc(item["event_type"])}</span>
      <span class="radar-source">{esc(doc["source"])}</span>
      <span class="radar-date">{esc(doc.get("published_at") or "")}</span>
      <span class="radar-score">일치도 {matches[0]["score"]*100:.0f}%</span>
    </div>
    <a class="radar-title" href="{esc(doc["url"])}" target="_blank" rel="noopener">{esc(doc["title"])}</a>
    {_judgment_html(item)}
    {field_block}
    {alt_html}
  </div>
</div>'''


def _agenda_card(item):
    doc = item["doc"]
    return f'''
<div class="radar-card radar-card-compact">
  {_thumb_html(doc.get("thumbnail_url"))}
  <div class="radar-card-body">
    <div class="radar-card-top">
      <span class="radar-source">{esc(doc["source"])}</span>
      <span class="radar-date">{esc(doc.get("published_at") or "")}</span>
    </div>
    <a class="radar-title" href="{esc(doc["url"])}" target="_blank" rel="noopener">{esc(doc["title"])}</a>
    {_judgment_html(item)}
  </div>
</div>'''


if candidates_meta is None and agenda_meta is None:
    radar_fragment = '''
<div class="exec-head">
  <h1>관제센터 알림 <span class="radar-beta">예비</span></h1>
  <div class="sub">아직 수집 이력이 없습니다. backend/update_center/run_update_center.py를 먼저 실행하세요.</div>
</div>
<div class="empty-state" style="padding:40px;">표시할 데이터가 없습니다.</div>
'''
else:
    generated_at = (candidates_meta or agenda_meta or {}).get("generated_at", "—")

    # 뉴스 목록이 아니라 "사업별 진행상황"으로 읽히게, 1순위 매칭 사업 기준으로 묶는다.
    project_groups = defaultdict(list)
    for item in inbox:
        top = item["top_matches"][0]
        project_groups[top["no"]].append(item)

    def _is_high(item):
        return item.get("judgment") == "높음"

    def _group_has_high(no):
        return any(_is_high(it) for it in project_groups[no])

    def _group_max_score(no):
        return max(it["top_matches"][0]["score"] for it in project_groups[no])

    # judged 데이터가 있으면 높음 그룹을 항상 최상단에 — JUDGMENT_CRITERIA.md 기준 반영
    sorted_project_nos = sorted(
        project_groups.keys(),
        key=lambda no: (not _group_has_high(no), -_group_max_score(no)),
    )

    high_inbox_count = sum(1 for it in inbox if _is_high(it))
    high_agenda_count = sum(1 for it in agenda if _is_high(it))
    has_judgment = any("judgment" in it for it in inbox) or any("judgment" in it for it in agenda)
    high_kpi_tile = (
        f'<div class="kpi-tile"><div class="kpi-num" style="color:#dc2626;">{high_inbox_count + high_agenda_count}</div>'
        f'<div class="kpi-label">높음 판정 (사람이 볼 것)</div></div>'
    ) if has_judgment else ""

    kpi_html = f'''
<div class="kpi-grid pledge-kpi-grid">
  {high_kpi_tile}
  <div class="kpi-tile"><div class="kpi-num">{len(project_groups)}</div><div class="kpi-label">동향 감지된 사업 (108건 중)</div></div>
  <div class="kpi-tile"><div class="kpi-num">{len(inbox)}</div><div class="kpi-label">업데이트 후보 기사 수</div></div>
  <div class="kpi-tile"><div class="kpi-num">{len(agenda)}</div><div class="kpi-label">신규 아젠다 후보</div></div>
  <div class="kpi-tile"><div class="kpi-num" style="font-size:16px;">{esc(generated_at)}</div><div class="kpi-label">마지막 수집 시각</div></div>
</div>'''

    VISIBLE_PER_GROUP = 3  # 같은 사건을 여러 언론사가 다르게 표현하면 제목 유사도로는
    # 못 걸러진다(실측: 같은 사건 쌍도 유사도 0.1~0.38 밖에 안 나옴). 대신 그룹당 상위
    # 몇 건만 바로 보여주고 나머지는 접어서, 화면이 같은 뉴스로 도배되는 것만 막는다.

    group_blocks = []
    for no in sorted_project_nos:
        items = sorted(project_groups[no], key=lambda x: (not _is_high(x), -x["top_matches"][0]["score"]))
        top = items[0]["top_matches"][0]
        visible_cards = "".join(_inbox_card(it) for it in items[:VISIBLE_PER_GROUP])
        overflow = items[VISIBLE_PER_GROUP:]
        overflow_html = ""
        if overflow:
            overflow_cards = "".join(_inbox_card(it) for it in overflow)
            overflow_html = f'''
<details class="radar-more">
  <summary>+{len(overflow)}건 더보기 (같은 사업 관련 추가 보도)</summary>
  <div class="radar-grid">{overflow_cards}</div>
</details>'''
        grade_cls = GRADE_CLASS.get(top["entry_grade"], "grade0")
        grade_short = GRADE_SHORT.get(top["entry_grade"], top["entry_grade"])
        group_blocks.append(f'''
<div class="radar-project-group">
  <div class="radar-project-head">
    <span class="entry-grade-badge {grade_cls}">{esc(grade_short)}</span>
    <span class="radar-project-region">{esc(top["region"])}</span>
    <span class="radar-project-name">{esc(top["name"])} <span class="radar-project-no">#{top["no"]}</span></span>
    <span class="radar-project-count">동향 {len(items)}건</span>
  </div>
  <div class="radar-grid">{visible_cards}</div>
  {overflow_html}
</div>''')
    inbox_html = "".join(group_blocks) or '<div class="empty-state" style="padding:24px;">검토대기 항목이 없습니다.</div>'
    # 높음 판정된 건 항상 다 보여주고(60건 상한에 안 잘리게), 낮음은 나머지 슬롯을 채움
    agenda_sorted = sorted(agenda, key=lambda x: not _is_high(x))
    agenda_high = [it for it in agenda_sorted if _is_high(it)]
    agenda_rest = [it for it in agenda_sorted if not _is_high(it)]
    agenda_visible = agenda_high + agenda_rest[:max(0, 60 - len(agenda_high))]
    agenda_html = "".join(_agenda_card(it) for it in agenda_visible) or '<div class="empty-state" style="padding:24px;">신규 아젠다 후보가 없습니다.</div>'
    agenda_more = f'<div class="radar-more-note">전체 {len(agenda)}건 중 {len(agenda_visible)}건만 표시합니다(높음 판정은 전부 포함).</div>' if len(agenda) > len(agenda_visible) else ""

    radar_fragment = f'''
<style>
.radar-beta {{ font-size:12px; font-weight:800; color:var(--accent); border:1px solid var(--accent); border-radius:999px; padding:2px 10px; margin-left:10px; vertical-align:middle; }}
.radar-warn {{ background: color-mix(in srgb, orange 12%, transparent); border:1px solid orange; border-radius:10px; padding:10px 14px; font-size:13.5px; margin-bottom:18px; }}
.radar-grid {{ display:grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap:14px; }}
.radar-card {{ display:flex; gap:12px; border:1px solid var(--border-strong); background:var(--surface-raised); border-radius:12px; padding:12px; }}
.radar-thumb {{ flex:0 0 84px; height:84px; border-radius:8px; background-size:cover; background-position:center; background-color:var(--bg-sunken); }}
.radar-thumb-empty {{ opacity:0.35; }}
.radar-card-body {{ flex:1; min-width:0; display:flex; flex-direction:column; gap:6px; }}
.radar-card-top {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; font-size:12px; color: var(--ink-soft, #888); }}
.radar-badge {{ font-size:11px; font-weight:800; border-radius:6px; padding:2px 7px; }}
.radar-badge-blue {{ background:#dbeafe; color:#1e40af; }}
.radar-badge-green {{ background:#dcfce7; color:#166534; }}
.radar-badge-amber {{ background:#fef3c7; color:#92400e; }}
.radar-badge-purple {{ background:#f3e8ff; color:#6b21a8; }}
.radar-badge-gray {{ background:var(--bg-sunken); color:var(--ink); }}
.radar-title {{ font-size:14.5px; font-weight:700; color:var(--ink); text-decoration:none; line-height:1.35; }}
.radar-title:hover {{ text-decoration:underline; }}
.radar-matches {{ display:flex; flex-direction:column; gap:3px; }}
.radar-match-row {{ display:flex; align-items:center; gap:6px; font-size:12.5px; }}
.radar-match-name {{ font-weight:700; }}
.radar-score {{ margin-left:auto; font-variant-numeric:tabular-nums; color:var(--accent); font-weight:800; }}
.radar-field-block {{ border-top:1px dashed var(--border-strong); padding-top:6px; display:flex; flex-direction:column; gap:3px; }}
.radar-field-row {{ display:flex; gap:6px; font-size:12px; flex-wrap:wrap; }}
.radar-field-label {{ font-weight:700; color:var(--ink); min-width:60px; }}
.radar-field-old {{ color:#999; text-decoration:line-through; }}
.radar-field-new {{ color:var(--accent); font-weight:700; }}
.radar-card-compact .radar-thumb {{ flex-basis:60px; height:60px; }}
.radar-more-note {{ font-size:12.5px; color:#888; padding:10px 2px; }}
.radar-alt-match {{ font-size:11.5px; color:#999; }}
.radar-project-group {{ margin-bottom:22px; border:1px solid var(--border-strong); border-radius:14px; padding:14px 16px; background: color-mix(in srgb, var(--surface-raised) 60%, transparent); }}
.radar-project-head {{ display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:12px; padding-bottom:10px; border-bottom:1px solid var(--border-strong); }}
.radar-project-region {{ font-size:12.5px; font-weight:700; color:#888; }}
.radar-project-name {{ font-size:16px; font-weight:800; color:var(--ink); }}
.radar-project-no {{ font-size:12px; font-weight:600; color:#999; }}
.radar-project-count {{ margin-left:auto; font-size:12.5px; font-weight:700; color:var(--accent); }}
.radar-more {{ margin-top:10px; }}
.radar-more summary {{ cursor:pointer; font-size:12.5px; font-weight:700; color:var(--accent); list-style:none; padding:4px 0; }}
.radar-more summary::-webkit-details-marker {{ display:none; }}
.radar-more summary::before {{ content:'▸ '; }}
.radar-more[open] summary::before {{ content:'▾ '; }}
.radar-more .radar-grid {{ margin-top:10px; }}
.radar-judgment {{ font-size:12px; border-radius:6px; padding:5px 8px; display:flex; gap:6px; align-items:flex-start; }}
.radar-judgment-label {{ font-weight:800; flex:0 0 auto; }}
.radar-judgment-high {{ background:#fee2e2; color:#991b1b; }}
.radar-judgment-high .radar-judgment-label {{ color:#dc2626; }}
.radar-judgment-low {{ background:var(--bg-sunken); color:#888; }}
</style>

<div class="exec-head">
  <h1>관제센터 알림 <span class="radar-beta">예비</span></h1>
  <div class="sub">뉴스/정책브리핑을 자동 수집해 기존 108건 사업과 대조한 결과입니다. 전부 자동 매칭 — 사람이 확인 전까지는 확정된 사실이 아닙니다.</div>
</div>

<div class="radar-warn">⚠ 이 탭은 예비 기능입니다. 여기 뜬 항목은 전부 <strong>검토 전(자동수집)</strong> 상태이며, 매칭이 틀리거나 추출값이 부정확할 수 있습니다. 실제 자료 반영 전 반드시 원문 링크를 직접 확인하세요.</div>

{kpi_html}

<div class="section-head" style="margin-top:24px;"><h2>사업별 최신 동향</h2><div class="hint">108건 중 동향이 감지된 사업만 — 사업당 최근 동향을 모아서 보여줍니다</div></div>
{inbox_html}

<div class="section-head" style="margin-top:30px;"><h2>신규 아젠다 후보</h2><div class="hint">기존 108건에 매칭 안 됨 — 새로운 사업/이슈일 수 있음</div></div>
<div class="radar-grid">{agenda_html}</div>
{agenda_more}
'''

with open(OUTPUT_DIR / "radar_fragment.html", "w", encoding="utf-8") as f:
    f.write(radar_fragment)

print("radar fragment KB:", os.path.getsize(OUTPUT_DIR / "radar_fragment.html") / 1024)
