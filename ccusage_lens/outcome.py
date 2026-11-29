"""토큰과 git 커밋(결과)을 날짜·세션별로 나란히 놓는다."""

from __future__ import annotations

import bisect
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from .gitlog import Commit
from .kinds import BUILD, load_kinds, names_for
from .reader import Bound, Record, ScanResult, in_bounds

# 커밋 바로 앞 이만큼 안에 응답이 있던 세션이 그 커밋을 만들었다고 본다(어림).
SESSION_GAP = timedelta(minutes=60)
NO_SESSION = "(no session)"


def guess_repo(result: ScanResult) -> Path | None:
    """기록에 적힌 작업 폴더로 저장소를 짐작한다. 프로젝트가 하나일 때만."""
    if len(result.cwds) != 1:
        return None
    (counter,) = result.cwds.values()
    for cwd, _ in counter.most_common():
        p = Path(cwd)
        if (p / ".git").exists():
            return p
    return None


def in_range(c: Commit, since: Bound | None, until: Bound | None) -> bool:
    """커밋 시각이 기간 안인가 — 응답과 같은 경계(reader.in_bounds)를 쓴다."""
    return in_bounds(c.when, since, until)


def session_of(commits: list[Commit], records: list[Record]) -> list[str]:
    timeline = sorted((r.ts, r.session) for r in records if r.ts)
    times = [t for t, _ in timeline]
    out = []
    for c in commits:
        i = bisect.bisect_right(times, c.when) - 1
        if i >= 0 and c.when - times[i] <= SESSION_GAP:
            out.append(timeline[i][1])
        else:
            out.append(NO_SESSION)
    return out


BASE_KEYS = ("key", "tokens", "commits", "lines_added", "lines_deleted",
             "tokens_per_build_commit", "tokens_per_1k_lines")


def kind_keys(row: dict) -> list[str]:
    """join이 낸 줄에서 커밋 종류 칸 이름만, 순서대로."""
    return [k for k in row if k not in BASE_KEYS]


def _empty(names: list[str]) -> dict:
    return {"tokens": 0, "commits": 0, **{k: 0 for k in names}, "lines_added": 0, "lines_deleted": 0}


def _metrics(row: dict) -> dict:
    lines = row["lines_added"] + row["lines_deleted"]
    build = row.get(BUILD, 0)
    row["tokens_per_build_commit"] = round(row["tokens"] / build) if build else None
    row["tokens_per_1k_lines"] = round(1000 * row["tokens"] / lines) if lines else None
    return row


def join(
    records: list[Record],
    commits: list[Commit],
    by: str,
    since: Bound | None = None,
    until: Bound | None = None,
) -> tuple[list[dict], dict]:
    commits = [c for c in commits if in_range(c, since, until)]
    names = names_for(load_kinds(), [c.kind for c in commits])
    rows: dict[str, dict] = defaultdict(lambda: _empty(names))
    for r in records:
        rows[r.session if by == "session" else r.day]["tokens"] += sum(r.tokens)
    keys = session_of(commits, records) if by == "session" else [c.when.date().isoformat() for c in commits]
    for key, c in zip(keys, commits):
        row = rows[key]
        row["commits"] += 1
        row[c.kind] += 1
        row["lines_added"] += c.added
        row["lines_deleted"] += c.deleted
    out = [_metrics({"key": k, **v}) for k, v in rows.items()]
    if by == "day":
        out.sort(key=lambda r: r["key"])
    else:
        out.sort(key=lambda r: (-r["tokens"], -r["commits"], r["key"]))
    total = _empty(names)
    for r in out:
        for k in total:
            total[k] += r[k]
    return out, _metrics(total)
