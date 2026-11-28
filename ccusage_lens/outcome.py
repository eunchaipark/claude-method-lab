"""토큰과 git 커밋(결과)을 날짜·세션별로 나란히 놓는다."""

from __future__ import annotations

import bisect
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from .gitlog import KINDS, Commit
from .reader import Record, ScanResult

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


def in_range(c: Commit, since: date | None, until: date | None) -> bool:
    d = c.when.date()
    return not ((since and d < since) or (until and d > until))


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


def _empty() -> dict:
    return {"tokens": 0, "commits": 0, **{k: 0 for k in KINDS}, "lines_added": 0, "lines_deleted": 0}


def _metrics(row: dict) -> dict:
    lines = row["lines_added"] + row["lines_deleted"]
    row["tokens_per_build_commit"] = round(row["tokens"] / row["build"]) if row["build"] else None
    row["tokens_per_1k_lines"] = round(1000 * row["tokens"] / lines) if lines else None
    return row


def join(
    records: list[Record],
    commits: list[Commit],
    by: str,
    since: date | None = None,
    until: date | None = None,
) -> tuple[list[dict], dict]:
    commits = [c for c in commits if in_range(c, since, until)]
    rows: dict[str, dict] = defaultdict(_empty)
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
    total = _empty()
    for r in out:
        for k in total:
            total[k] += r[k]
    return out, _metrics(total)
