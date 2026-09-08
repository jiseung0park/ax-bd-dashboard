# 지역 AX 제안기획형 BD Hub

`/home/jpark790sss/dashboard` — 실제 개발 폴더입니다. 예전에는 Claude 세션의 임시 스크래치패드에서 작업했지만(세션 종료 시 사라짐), 이제 이 폴더가 소스 오브 트루스이고 그대로 실행됩니다.

## 실행 방법

```bash
cd backend/pipeline
../../.venv/bin/python3 run_all.py        # 전체 파이프라인 실행 → frontend/dashboard_v2.html 생성
../../.venv/bin/python3 run_all.py --skip-pool   # Pool 엑셀/saturn.db 접근 안 될 때
```

최초 1회는 가상환경 세팅이 필요합니다: `python3 -m venv --without-pip .venv && .venv/bin/python3 <(curl -s https://bootstrap.pypa.io/get-pip.py) && .venv/bin/pip install openpyxl requests beautifulsoup4 scikit-learn`

## 아키텍처 요약

**프론트/백엔드가 분리된 정식 웹앱이 아닙니다.** 서버, DB, API, 인증이 없습니다.

- **프론트 (`frontend/`)**: 단일 정적 HTML 파일. CSS/JS/데이터(JSON)가 전부 그 안에 인라인으로 들어있습니다. 브라우저에서 열리면 그 안의 JS가 인라인 JSON을 읽어서 화면을 렌더링합니다.
- **백엔드 (`backend/`)**: 상시 구동되는 서버가 아니라, **엑셀 원본 → JSON → HTML**을 만드는 오프라인 파이썬 파이프라인입니다. 데이터가 바뀌면 사람이 다시 실행해서 `frontend/`의 최종 HTML을 재생성합니다.
- **`backend/update_center/`**: 위 파이프라인과 별개로 도는 서브시스템. 뉴스/공고를 자동 수집해서 108건 사업의 최신동향 후보를 찾아낸다. 아직 상시 자동화(스케줄링)는 안 붙어있고, 사람이 필요할 때 직접 실행하는 "온디맨드" 단계까지만 구축됨.

## 프론트 (`frontend/`)

| 파일 | 설명 |
|---|---|
| `dashboard_template.html` | 소스 템플릿. `__DATA_JSON__`, `__PLEDGE_HTML__`, `__RADAR_HTML__` 같은 플레이스홀더에 백엔드 파이프라인이 데이터를 끼워넣습니다. **수정은 이 파일에서.** |
| `dashboard_v2.html` | 템플릿 + 데이터를 합쳐서 만든 최종 결과물. 지금 실제로 발행되어 있는 페이지와 동일합니다. |

탭 구성: 01 정책·사업 파이프라인 / 02 선제 진입 기회 / 앵커기업 탐색 / **03 관제센터 알림(예비)** / 기업 Pool 현황 / 기업 탐색.

## 백엔드 (`backend/`)

### `pipeline/` — 공약·사업 트래커

- **`paths.py`** — 모든 스크립트가 공유하는 경로 설정. `RAW_DIR`/`DB_DIR`(OneDrive 원본 엑셀·DB, env var로 override 가능), `INPUT_DIR`(`backend/inputs/`), `OUTPUT_DIR`(`backend/output/`, 파생 데이터 전용·git 미추적), `FRONTEND_DIR`을 정의합니다.
- **`run_all.py`** — 아래 단계를 순서대로 실행하는 오케스트레이터. `--skip-pool`로 pool_pipeline 단계 생략 가능.
- 1. **`extract_pledges.py`** — 원본 엑셀(민선9기 공약 및 과제분석)을 읽어 프로젝트/공약/PwC계정 데이터를 JSON으로 추출·정제(예산 텍스트 정규식 추출, 진입등급 계산 등). `backend/inputs/competitor_findings.json`(리서치 결과)을 조인합니다.
- 2. **`build_anchor_data.py`** — 앵커기업별로 관련 사업을 집계하고 PwC 계정과 매칭.
- 3. **`kpi_snapshot.py`** — 현재 KPI 집계를 이전 스냅샷(`backend/inputs/kpi_snapshot.json`)과 비교해 증감(delta) 계산 후 baseline 갱신.
- 4. **`generate_pledge_html.py`** — 위 결과들을 조합해 공약트래커 탭/앵커기업 탭/기회인텔리전스 탭의 HTML 조각을 생성. 지도 SVG는 이 스크립트가 내부적으로 import하는 **`korea_map.py`**(독립 실행 단계 아님, `backend/inputs/korea_paths.json` 사용, CC BY 4.0 외부 소스)가 만듭니다.
- 5. **`build_radar_fragment.py`** — `backend/update_center/`가 만든 검토대기/신규후보 데이터를 "03 관제센터 알림" 탭 HTML로 변환. `update_candidates_judged.json`/`new_agenda_candidates_judged.json`(판단 완료본)이 있으면 그걸 우선 쓰고, 없으면 판단 전 원본으로 폴백.
- 6. **`build_font_css.py`** — Pretendard 폰트(`backend/inputs/fonts/`)를 base64로 인라인 임베드 (CSP 제약상 외부 폰트 링크 불가).
- 7. **`build_dashboard.py`** — 위에서 생성된 모든 조각을 `dashboard_template.html`에 끼워넣어 `frontend/dashboard_v2.html`을 만듭니다.

### `pool_pipeline/` — 충남 AX 기업 Pool

- **`extract_dashboard_data2.py`** — 충남 산업단지 기업 Pool 엑셀 + `db/saturn.db`(DART/NPS 매칭 캐시)를 조합해 `pool_data.json`(경영진 대시보드 탭 데이터)을 생성. DART/NPS 원본 수집·매칭 스크립트(팩토리온 크롤링, DART corpCode 대조, NPS 사업장조회 등)는 별도의 탐색적 스크립트 묶음이라 포함하지 않았습니다.

### `update_center/` — 관제센터 (뉴스/공고 자동 수집 + 판단, 온디맨드)

108건 사업의 최신동향을 사람이 일일이 찾아다니지 않게, 뉴스·정책브리핑·나라장터를 자동 수집해서 후보를 추려주는 서브시스템. **아직 사람이 필요할 때 직접 실행**하며, 상시 스케줄링은 붙어있지 않다.

```
수집 → 영구 로그 적재(전부) → 사업 매칭(TF-IDF) → 필드추출(정규식) → 사람이 판단(높음/낮음)
```

- **`collectors/`** — `naver_news_collector.py`(NAVER API HUB 뉴스검색, 원문 페이지에서 썸네일+본문 텍스트까지 같이 추출), `naramarket_collector.py`(나라장터 사전규격/입찰공고 API, **2026-09-07부로 미사용** — 카테고리 누락 리스크 미검증 상태라 보류 중, 코드는 남아있어 언제든 재활성화 가능), `korea_kr_collector.py`(정책브리핑 보도자료 크롤링)
- **`raw_document.py`** — 모든 수집기가 공통으로 쓰는 문서 규격(`RawDocument`). `doc_id`는 `sha1(source+url)`로 안정적으로 계산돼서 재수집해도 중복이 안 됨.
- **`matcher.py`** — 문자 n-gram TF-IDF + 코사인 유사도로 새 문서가 108건 중 뭐랑 제일 비슷한지 계산. 사업명/유형/최신동향/최근로그뿐 아니라 지역·정치인명도 비교 대상에 포함.
- **`extractor.py`** — 정규식 기반으로 수행기관/예산/진행단계 변경 후보를 뽑아냄. LLM 자유요약이 아니라 규칙 기반이라 결정적·설명 가능함(단, 오탐 가능성 있어 사람 검토 필수).
- **`log_store.py`** — 수집된 모든 문서를 append-only로 쌓는 영구 로그(JSONL, git 추적 대상 — SQLite 대신 쓰는 이유는 코드 주석 참고). `backend/update_center/data/collected_log.jsonl`.
- **`run_update_center.py`** — 위 전체를 순서대로 실행하는 오케스트레이터. 매칭 점수 미달인 문서는 버리지 않고 "신규 아젠다 후보"로 분기. 재실행해도 미검토 항목이 사라지지 않게 이전 결과와 병합.
- **`JUDGMENT_CRITERIA.md`** — "이 후보가 사람이 볼 가치가 있는가(높음/낮음)"를 판단하는 기준 문서. **반드시 실제 기사 내용을 읽고 판단해야 하며 키워드 매칭으로 대체 불가** — 이 판단은 지금 Claude 세션을 통해 수행하고, 결과를 `*_judged.json`으로 저장한다.
- **산출물**(`backend/output/`, git 미추적): `update_candidates.json`(기존 108건 매칭 후보), `new_agenda_candidates.json`(108건 밖 신규 아젠다 후보), 각각의 `*_judged.json`(위 기준으로 판단 완료본, 있으면 대시보드가 우선 사용).

### `inputs/` — 파이프라인 입력값 (git 추적 대상)

- `competitor_findings.json` — 109개 사업에 대한 경쟁현황/공고상태 리서치 결과 (웹서치 기반 추정치, 사람 검증 안 됨 — TODO 참고)
- `korea_paths.json` — 지도 SVG path 원본 데이터 (외부 소스, CC BY 4.0)
- `kpi_snapshot.json` — KPI 증감 계산용 이전 스냅샷 baseline (매 실행마다 갱신됨)
- `fonts/` — Pretendard-Regular/Bold.woff2
- `secrets/` — API 크레덴셜(나라장터, 네이버). **git 추적 제외.** 형식은 각 수집기 코드 참고.

### `output/` — 파이프라인 산출물 (git 미추적, 재실행 때마다 재생성)

`pledges_data.json`, `anchor_summary.json`, `kpi_snapshot_result.json`, `pool_data.json`, `pledge_fragment.html`, `anchor_fragment.html`, `intel_fragment.html`, `radar_fragment.html`, `font_face.css`, `update_candidates(_judged).json`, `new_agenda_candidates(_judged).json` 등 — 손으로 편집할 필요 없는 중간 산출물.

## 원본 데이터 위치

원본 엑셀/DB는 이 프로젝트 폴더에 포함하지 않고 OneDrive를 그대로 참조합니다 (PwC 고객 데이터라 git에 넣지 않음):

- `.../개인폴더/한글 saturn 개발/data/raw/00. 민선9기 공약 및 과제분석 종합_개발용.xlsx`
- `.../개인폴더/한글 saturn 개발/data/raw/(260812)충남산업단지기업_Pool_v0.1_개발용.xlsx`
- `.../개인폴더/한글 saturn 개발/db/saturn.db`

경로가 바뀌면 `DASHBOARD_RAW_DIR`, `DASHBOARD_DB_DIR` 환경변수로 override.

## 알려진 한계

- **이 GitHub 저장소가 현재 퍼블릭(public)입니다.** 배포된 GitHub Pages 사이트도 인터넷에 공개돼있어, URL만 알면 로그인 없이 누구나 열람 가능한 상태입니다. 108건 경쟁현황·진입전략 등급 등 민감한 BD 정보가 담겨있어 프라이빗 전환 또는 사내 전용 호스팅 검토가 필요합니다.
- 최신동향 로그 편집(artifact-sync)은 Claude Artifact 플랫폼 자체 기능에 의존하고 있어, 이 코드만으로는 재현되지 않습니다.
- `update_center`는 상시 자동화(스케줄링)가 안 붙어있어, 매번 사람이 직접 `run_update_center.py`를 실행해야 합니다.
- `update_center`의 "판단(높음/낮음)" 단계는 코드가 아니라 사람이 Claude 세션에 요청해서 수행하는 절차입니다 — 매일 자동으로 도는 구조가 아직 아닙니다.
- 나라장터 수집기(`naramarket_collector.py`)는 카테고리(용역/물품/공사/외자) 전체를 다 받아오는지 실측 검증이 안 돼서 현재 비활성 상태입니다.

## 관련 문서

- `backend/update_center/JUDGMENT_CRITERIA.md` — 관제센터 알림 판단 기준(높음/낮음, 사업 단위 영업 트리거 조건 포함)
- 지난 대화에서 정리한 1차/2차 마일스톤 TODO 리스트(디자인·데이터정제·아키텍처 정립·컨택필드 등)는 별도 보고 자료로 전달드린 상태입니다.
