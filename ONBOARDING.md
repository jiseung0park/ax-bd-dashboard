# 온보딩 (5분)

## 이 프로젝트가 뭔지
지역 AX 기획제안형 BD Hub — PwC 파트너들이 지자체 AX 공약 관련 영업 기회를 판단하는 대시보드. 최근에 뉴스/공고를 자동 수집·판단하는 "관제센터" 기능을 붙이는 중.

## 시작 전에 읽을 것 (순서대로)
1. `README.md` (5분) — 전체 구조, 각 파일이 뭘 하는지
2. `ARCHITECTURE.md` (3분) — 지금 뭐가 구현됐고 뭐가 계획 단계인지
3. `backend/update_center/JUDGMENT_CRITERIA.md` — AI 판단 담당자만
4. 본인 담당 TODO 항목 (`기획제안형_BD_TODO_배분.xlsx`)

## 로컬 환경 세팅
```bash
python3 -m venv --without-pip .venv
.venv/bin/python3 <(curl -s https://bootstrap.pypa.io/get-pip.py)
.venv/bin/pip install openpyxl requests beautifulsoup4 scikit-learn
```

## 로컬에서 확인하는 법
```bash
cd backend/pipeline
../../.venv/bin/python3 run_all.py --skip-pool   # 정상 빌드되면 frontend/dashboard_v2.html 생성됨
```
브라우저로 `frontend/dashboard_v2.html` 열어서 확인.

## 작업 흐름
1. `main`에서 본인 브랜치 생성 (예: `collect/naver-normalize`, `judge/prompt-v1`)
2. 본인 담당 파일만 수정 (TODO 엑셀의 "파일/폴더 경로" 참고)
3. 로컬에서 `run_all.py` 돌려서 정상 빌드되는지 확인
4. PR 생성 — 제목 앞에 담당영역 표기 (예: `[AI판단] 프롬프트 템플릿 구조화`)
5. 리뷰 후 `main` 머지

## 꼭 지켜주실 것
- `main` 직접 푸시 금지, 항상 브랜치 → PR
- 공통 CSS는 `frontend/shared_style.css`로 분리돼 있습니다 — "공통 디자인정리" 담당자는 이 파일만 수정하면 되고, `dashboard_template.html`은 건드릴 필요 없습니다.
- ⚠️ **`frontend/dashboard_template.html`의 공통 `<script>` 블록(네비게이션·데이터로딩 등)은 여전히 한 파일입니다.** 탭별 신규 인터랙션(예: 관제센터 카드 클릭 팝업)은 이 공통 스크립트를 건드리지 말고, **본인 탭의 프래그먼트 생성 스크립트(예: `build_radar_fragment.py`) 안에서 자체 `<script>` 태그로 완결**시켜 주세요. onclick으로 호출되는 함수는 페이지 로딩이 끝난 뒤 실행되니, 이 방식으로도 문제없이 동작합니다.
- `backend/output/`, `backend/inputs/secrets/` 폴더는 git에 안 올라갑니다(의도된 것) — 신경 안 쓰셔도 됨
- API 키 등 크레덴셜은 절대 커밋 금지 — `backend/inputs/secrets/`에만 로컬로 저장
- 색상·크기는 하드코딩 대신 기존 CSS 변수(`var(--*)`) 사용
