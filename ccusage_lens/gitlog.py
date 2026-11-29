"""git 커밋에서 시각·바뀐 줄 수·제목 접두어 종류만 읽는다.

셸 없이 리스트 인자로 git을 부른다. 커밋 본문·diff 내용·파일 경로·제목 글은 돌려주지 않는다.
제목에서는 종류와, v1·v2 검토 셈에 쓰는 표시 둘(병합 커밋인가·반려가 있었나)만 꺼낸다.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .kinds import Kind, classify, load_kinds

_SEP_REC, _SEP_FLD = "\x1e", "\x1f"


class GitError(RuntimeError):
    pass


@dataclass
class Commit:
    when: datetime  # 로컬 시각
    kind: str
    added: int
    deleted: int
    sha: str = ""  # Actions 실행 결과와 잇는 데만 쓴다
    merge: bool = False  # 제목에 '병합'
    rejected: bool = False  # 제목에 '반려 1'~'반려 9' (첫 검토에서 반려됨)


_REJECTED = re.compile(r"반려\s*[1-9]")


def kind_of(subject: str, kinds: list[Kind] | None = None) -> str:
    """제목 앞부분으로 종류를 정한다. 규칙은 kinds.py (기본 + ~/.ccusage-lens/kinds.json)."""
    return classify(subject, kinds if kinds is not None else load_kinds())


def read_commits(repo: Path, kinds: list[Kind] | None = None) -> list[Commit]:
    cmd = [
        "git", "-C", str(repo), "-c", "i18n.logOutputEncoding=UTF-8",
        "log", "--all", "--numstat", "--no-renames",
        f"--format={_SEP_REC}%aI{_SEP_FLD}%H{_SEP_FLD}%s",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, check=False)
    except FileNotFoundError as e:
        raise GitError("git not found") from e
    if proc.returncode != 0:
        raise GitError(f"git log failed in {repo}")
    return parse_log(proc.stdout.decode("utf-8", errors="replace"), kinds)


def parse_log(text: str, kinds: list[Kind] | None = None) -> list[Commit]:
    kinds = kinds if kinds is not None else load_kinds()
    commits = []
    for chunk in text.split(_SEP_REC):
        if not chunk.strip():
            continue
        head, _, rest = chunk.partition("\n")
        when_s, _, rest_head = head.partition(_SEP_FLD)
        sha, sep, subject = rest_head.partition(_SEP_FLD)
        if not sep:  # 예전 꼴(시각·제목만)
            sha, subject = "", rest_head
        try:
            when = datetime.fromisoformat(when_s.strip()).astimezone()
        except ValueError:
            continue
        added = deleted = 0
        for line in rest.splitlines():
            parts = line.split("\t", 2)
            if len(parts) == 3:  # 바이너리는 "-"라 0으로
                added += int(parts[0]) if parts[0].isdigit() else 0
                deleted += int(parts[1]) if parts[1].isdigit() else 0
        commits.append(Commit(when=when, kind=classify(subject, kinds), added=added, deleted=deleted,
                              sha=sha.strip(), merge="병합" in subject, rejected=bool(_REJECTED.search(subject))))
    return commits
