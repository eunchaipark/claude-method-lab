"""기록의 사용량 숫자를 SQLite에 쌓는다(ingest)와 DB에서 다시 읽는다(load_result).

Claude Code는 오래된 기록을 지운다(기본 30일). DB에 숫자를 쌓아 두면 지워진 뒤에도
방법론 버전을 오래 비교할 수 있다. 넣는 것은 reader가 꺼내는 것뿐이다:
message.id·프로젝트 폴더 이름·세션 id·날짜·시각·에이전트 이름·agentId·네 토큰,
그리고 커밋 저장소를 짐작하는 데 쓰는 작업 폴더(cwd) 횟수. 대화 본문·도구 결과는 넣지 않는다.
사람 메시지는 줄 uuid·프로젝트·세션·시각·꼬리표 여부만(humans), 세션은 다른 세션을 띄운 횟수만(sessions).

DB 위치는 저장소 밖 ~/.ccusage-lens/usage.db (CCUSAGE_LENS_HOME으로 바꿈).

날짜(day)는 이 PC 시간대 날짜다. 다른 시간대로 돈 ingest(예: TZ 없는 Docker 컨테이너는 UTC)가 넣은
행이 섞여도 ingest가 매번 시각(ts)에서 지금 시간대 날짜를 다시 계산해 맞춘다. 행은 지우지 않는다.
"""

from __future__ import annotations

import hashlib
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path

from .kinds import lens_home
from .reader import (UNKNOWN_AGENT, Bound, HumanMsg, Record, ScanResult, Stats, bound_end, bound_start, in_bounds,
                     project_terms, scan)

SCHEMA = """
CREATE TABLE IF NOT EXISTS usage (
    message_id  TEXT PRIMARY KEY,
    project     TEXT NOT NULL,
    session     TEXT NOT NULL,
    day         TEXT NOT NULL,
    ts          TEXT,
    agent       TEXT NOT NULL,
    run         TEXT,
    input       INTEGER NOT NULL,
    output      INTEGER NOT NULL,
    cache_write INTEGER NOT NULL,
    cache_read  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_day ON usage(day);
CREATE TABLE IF NOT EXISTS cwds (
    project TEXT NOT NULL,
    cwd     TEXT NOT NULL,
    n       INTEGER NOT NULL,
    PRIMARY KEY (project, cwd)
);
CREATE TABLE IF NOT EXISTS humans (
    uid     TEXT PRIMARY KEY,
    project TEXT NOT NULL,
    session TEXT NOT NULL,
    ts      TEXT,
    tagged  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    session TEXT PRIMARY KEY,
    spawns  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

# 같은 message.id가 다시 들어오면 숫자는 처음 것을 둔다(reader가 처음 본 줄만 세는 것과 같게).
# 에이전트 이름만, 앞서 못 찾았던 것(subagent(unknown))을 이번에 찾았으면 바꾼다.
UPSERT = f"""
INSERT INTO usage (message_id, project, session, day, ts, agent, run, input, output, cache_write, cache_read)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(message_id) DO UPDATE SET agent = excluded.agent
WHERE usage.agent = '{UNKNOWN_AGENT}' AND excluded.agent != '{UNKNOWN_AGENT}'
"""


def db_path() -> Path:
    return lens_home() / "usage.db"


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    return con


def _key(r: Record) -> str:
    """message.id가 없는 응답은 숫자·이름·시각으로 열쇠를 지어 다시 넣어도 한 번만 들어가게."""
    if r.mid:
        return r.mid
    raw = "|".join(map(str, (r.project, r.session, r.ts and r.ts.isoformat(), r.agent, r.run, *r.tokens)))
    return "noid:" + hashlib.sha256(raw.encode()).hexdigest()[:24]


def _hkey(h: HumanMsg) -> str:
    if h.uid:
        return h.uid
    raw = "|".join(map(str, (h.project, h.session, h.ts and h.ts.isoformat(), h.tagged)))
    return "noid:" + hashlib.sha256(raw.encode()).hexdigest()[:24]


def fix_days(con: sqlite3.Connection, tz: tzinfo | None = None) -> int:
    """시각(ts)이 있는 행의 day를 tz(기본: 이 PC 시간대) 날짜로 다시 맞춘다. 바꾼 행 수를 돌려준다."""
    changed = []
    for mid, day, ts in con.execute("SELECT message_id, day, ts FROM usage WHERE ts IS NOT NULL"):
        right = datetime.fromisoformat(ts).astimezone(tz).date().isoformat()
        if right != day:
            changed.append((right, mid))
    con.executemany("UPDATE usage SET day = ? WHERE message_id = ?", changed)
    return len(changed)


def ingest(root: Path, path: Path | None = None, project: str | None = None, tz: tzinfo | None = None) -> dict:
    """기록 폴더를 읽어 DB에 넣는다. 돌려주는 값: 읽은 응답 수, 새로 들어간 수, DB에 든 수, 날짜를 고친 수."""
    result = scan(root, project=project)
    con = connect(path)
    with con:
        before = con.execute("SELECT COUNT(*) FROM usage").fetchone()[0]
        con.executemany(
            UPSERT,
            [
                (_key(r), r.project, r.session, r.day, r.ts.isoformat() if r.ts else None, r.agent, r.run, *r.tokens)
                for r in result.records
            ],
        )
        for proj, counter in result.cwds.items():
            con.executemany(
                "INSERT INTO cwds (project, cwd, n) VALUES (?, ?, ?) "
                "ON CONFLICT(project, cwd) DO UPDATE SET n = max(n, excluded.n)",
                [(proj, cwd, n) for cwd, n in counter.items()],
            )
        con.executemany(
            "INSERT OR IGNORE INTO humans (uid, project, session, ts, tagged) VALUES (?, ?, ?, ?, ?)",
            [(_hkey(h), h.project, h.session, h.ts.isoformat() if h.ts else None, int(h.tagged))
             for h in result.humans],
        )
        con.executemany(  # 기록이 지워져 덜 세어도 줄지 않게 큰 값을 둔다
            "INSERT INTO sessions (session, spawns) VALUES (?, ?) "
            "ON CONFLICT(session) DO UPDATE SET spawns = max(spawns, excluded.spawns)",
            list(result.spawns.items()),
        )
        after = con.execute("SELECT COUNT(*) FROM usage").fetchone()[0]
        fixed = fix_days(con, tz)
        con.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('last_ingest', ?)",
            (datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"),),
        )
    con.close()
    s = result.stats
    return {"files": s.files, "read": len(result.records), "added": after - before, "in_db": after, "days_fixed": fixed,
            "broken_lines": s.broken_lines, "duplicate_lines": s.duplicate_lines}


def load_result(
    path: Path | None = None,
    since: Bound | None = None,
    until: Bound | None = None,
    project: str | None = None,
) -> ScanResult:
    """DB에서 reader.scan과 같은 꼴(ScanResult)로 읽는다. 엔진 함수들을 그대로 쓰려고.

    기간은 먼저 날짜 칸으로 크게 거르고(빠르게), 응답 하나하나의 시각(ts)으로 다시 거른다(시각 경계).
    """
    con = connect(path)
    sql = "SELECT project, session, day, ts, agent, run, input, output, cache_write, cache_read, message_id FROM usage"
    where, args = [], []
    if since or until:
        where.append("day != 'unknown' AND ts IS NOT NULL")
    if since:  # 앞뒤 하루 여유: day 칸은 ingest한 시간대 날짜라 경계 근처는 ts로 판정
        where += ["day >= ?"]
        args.append((bound_start(since).date() - timedelta(days=1)).isoformat())
    if until:
        where += ["day <= ?"]
        args.append((bound_end(until).date() + timedelta(days=1)).isoformat())
    terms = project_terms(project)
    if terms:
        where.append("(" + " OR ".join("instr(lower(project), ?) > 0" for _ in terms) + ")")
        args += terms
    if where:
        sql += " WHERE " + " AND ".join(where)
    result = ScanResult()
    for proj, session, day, ts, agent, run, i, o, cw, cr, mid in con.execute(sql + " ORDER BY ts", args):
        when = datetime.fromisoformat(ts) if ts else None
        if not in_bounds(when, since, until):
            continue
        result.records.append(
            Record(project=proj, session=session, day=day, agent=agent, tokens=(i, o, cw, cr),
                   ts=when, run=run, mid=mid)
        )
    projects = {r.project for r in result.records}
    hsql, hargs = "SELECT project, session, ts, tagged, uid FROM humans", []
    if terms:
        hsql += " WHERE (" + " OR ".join("instr(lower(project), ?) > 0" for _ in terms) + ")"
        hargs = list(terms)
    for proj, session, ts, tagged, uid in con.execute(hsql + " ORDER BY ts", hargs):
        when = datetime.fromisoformat(ts) if ts else None
        if in_bounds(when, since, until):
            result.humans.append(HumanMsg(session=session, ts=when, tagged=bool(tagged), uid=uid, project=proj))
    sessions = {r.session for r in result.records}
    for session, spawns in con.execute("SELECT session, spawns FROM sessions"):
        if session in sessions and spawns:
            result.spawns[session] = spawns
    for proj, cwd, n in con.execute("SELECT project, cwd, n FROM cwds"):
        if proj in projects:
            result.cwds.setdefault(proj, Counter())[cwd] = n
    con.close()
    n = len(result.records)
    result.stats = Stats(assistant_lines=n)
    return result


def last_ingest(path: Path | None = None) -> str | None:
    con = connect(path)
    row = con.execute("SELECT value FROM meta WHERE key = 'last_ingest'").fetchone()
    con.close()
    return row[0] if row else None
