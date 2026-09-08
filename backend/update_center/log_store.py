"""수집된 모든 원본 문서를 append-only로 쌓는 영구 로그 저장소 (기능 1의 "다 적재" 부분).

SQLite가 아니라 JSONL(한 줄에 문서 하나)을 쓰는 이유: 이 프로젝트는 깃으로 버전관리
하는데, SQLite는 바이너리라 diff/merge가 안 됨(같은 시간에 두 프로세스가 커밋하면
병합이 아니라 충돌). JSONL은 새 문서 추가 = 파일 끝에 한 줄 추가라 diff가 깨끗함.

gitignore 대상이 아님(backend/output/의 재생성 캐시들과 다름): 지나간 뉴스나 마감된
공고는 원본이 내려가면 다시 못 긁어올 수도 있는, 유일하게 재생성 불가능한 원본 자산이라
input과 같은 성격으로 취급한다.
"""
import json
from pathlib import Path


def load_seen_doc_ids(log_path: Path) -> set:
    """이미 로그에 있는 doc_id 집합. 재실행 시 같은 문서를 또 후보로 올리지 않기 위함."""
    if not log_path.exists():
        return set()
    seen = set()
    with open(log_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                seen.add(json.loads(line)["doc_id"])
            except (json.JSONDecodeError, KeyError):
                continue  # 손상된 한 줄 때문에 전체 로그를 못 읽는 사고 방지
    return seen


def append_entries(log_path: Path, entries: list):
    if not entries:
        return
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        for entry in entries:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
