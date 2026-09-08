# 아키텍처 — 현재 구현 vs 목표

지금 뭐가 실제로 도는지, 앞으로 뭘 더 만들어야 하는지 한눈에 보려고 만든 다이어그램입니다.
**실선 = 이미 구현됨(코드 있음). 점선 = 아직 구현 안 됨(설계만 됨, 계획 단계).**

```mermaid
flowchart TD
    subgraph SRC["1. 수집"]
        A1["네이버뉴스 API<br/>(NAVER API HUB)"]
        A2["정책브리핑 크롤링<br/>(중앙부처 보도자료)"]
        A3["나라장터 API<br/>(보류중 — 카테고리 누락 리스크 미검증)"]
    end

    subgraph LOG["2. 영구 로그"]
        B1["collected_log.jsonl<br/>(append-only, git 추적)"]
    end

    subgraph MATCH["3. 매칭 · 추출"]
        C1["TF-IDF 매칭<br/>108건 사업 대조"]
        C2["정규식 필드추출<br/>수행기관 / 예산 / 진행단계"]
    end

    subgraph JUDGE["4. 판단"]
        D1["높음 / 낮음 분류<br/>JUDGMENT_CRITERIA.md 기준<br/>(지금은 사람이 Claude 세션으로 수행)"]
    end

    subgraph APPROVE["5. 승인"]
        E1["review_server.py<br/>사람이 최종 승인 / 거절 화면"]
    end

    subgraph WRITE["6. 데이터 반영"]
        F1["approved_updates.json"]
        F2["pledges_data.json<br/>기존 사업 log에 추가<br/>또는 신규 사업으로 등록(+알파)"]
    end

    subgraph TRIGGER["7. 영업 트리거"]
        G1["4조건 체크<br/>등급 / 공석 / 모멘텀 / 역방향"]
        G2["'지금 영업 나가세요' 알림"]
    end

    subgraph DEPLOY["8. 빌드 · 배포"]
        H1["run_all.py<br/>(정적 HTML 빌드)"]
        H2["GitHub Pages<br/>(⚠ 현재 퍼블릭 저장소)"]
    end

    subgraph SCHED["9. 자동화"]
        I1["스케줄링<br/>(cron / 클라우드 에이전트)"]
    end

    A1 --> B1
    A2 --> B1
    A3 -.-> B1
    B1 --> C1 --> C2 --> D1
    D1 -->|낮음: 로그에만 보존| B1
    D1 -.->|높음| E1
    E1 -.->|승인| F1 -.-> F2
    F2 -.-> G1 -.-> G2
    F2 -.-> H1 --> H2
    I1 -.->|미연결| A1
    I1 -.->|미연결| D1

    classDef done fill:#dcfce7,stroke:#166534,color:#166534;
    classDef todo fill:#fef3c7,stroke:#92400e,color:#92400e,stroke-dasharray: 4 3;
    class A1,A2,B1,C1,C2,D1,H1,H2 done;
    class A3,E1,F1,F2,G1,G2,I1 todo;
```

## 단계별 상태

| # | 단계 | 상태 | 코드/문서 |
|---|---|---|---|
| 1 | 수집 | ✅ 구현됨 (나라장터만 보류) | `backend/update_center/collectors/` |
| 2 | 영구 로그 | ✅ 구현됨 | `backend/update_center/log_store.py` |
| 3 | 매칭·추출 | ✅ 구현됨 | `matcher.py`, `extractor.py` |
| 4 | 판단(높음/낮음) | ✅ 기준 확정, 실행은 수동 | `JUDGMENT_CRITERIA.md` |
| 5 | 승인 화면 | ❌ 미구현 | 설계만 됨 (로컬 전용 웹서버 예정) |
| 6 | 데이터 반영 | ❌ 미구현 | `extract_pledges.py`에 2줄 추가 예정 |
| 7 | 영업 트리거 | ❌ 미구현 | 조건은 `JUDGMENT_CRITERIA.md`에 문서화 |
| 8 | 빌드·배포 | ✅ 구현됨, 수동 실행 | `run_all.py` |
| 9 | 자동화(스케줄링) | ❌ 보류 | 우선순위 낮춰서 뒤로 미룸 |

## 개발자 논의 시 참고

- 지금 4~7단계가 전부 "설계는 됐는데 코드가 없는" 상태입니다 — 이게 다음 개발 범위입니다.
- 8단계 배포 대상(GitHub Pages)이 현재 퍼블릭이라 사내 전용으로 옮길지 먼저 결정이 필요합니다(`README.md`의 "알려진 한계" 참고).
- 4단계 판단은 지금 사람이 매번 Claude 세션을 열어서 수행하는데, 이걸 API 호출 기반으로 코드화할지, 아니면 계속 사람 개입형으로 둘지가 9단계(자동화) 설계에 영향을 줍니다.
