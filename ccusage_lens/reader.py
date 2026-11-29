"""Claude Code 대화 기록(*.jsonl)에서 사용량 숫자만 읽는다.

읽는 칸: type, timestamp, message.id, message.usage(네 토큰), isSidechain, sessionId,
agentId, 그리고 Task/Agent 도구 호출 입력의 subagent_type. 본문(메시지 내용·도구 결과)은
꺼내 쓰지 않고, 이 모듈이 돌려주는 값에도 넣지 않는다.

사람 메시지(HumanMsg)는 세션·시각·꼬리표 여부만 남긴다 — 글이 `<`로 시작하는지만 보고 글은 버린다.
세션을 띄운 횟수(spawns)는 assistant 도구 호출의 이름만 센다(입력·브리프는 보지 않는다).
"""

from __future__ import annotations

import json
import os
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

TOKEN_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)
AGENT_TOOLS = {"Task", "Agent"}
MAIN_AGENT = "main"
UNKNOWN_AGENT = "subagent(unknown)"
# 다른 세션을 띄우는 도구(이름 끝). 이것을 부른 세션이 총괄이다.
SPAWN_TOOLS = ("start_session", "hand_off_to_session")
# Task/Agent 호출에 subagent_type이 없으면 Claude Code는 general-purpose로 띄운다.
DEFAULT_SUBAGENT = "general-purpose"


# 기간 경계: date면 그날 전체(예전 그대로), datetime이면 그 분부터·그 분까지(이 PC 시간대, Docker는 TZ).
Bound = date | datetime


def parse_bound(s: str) -> Bound:
    """'YYYY-MM-DD' -> date, 'YYYY-MM-DD HH:MM'·'YYYY-MM-DDTHH:MM' -> 로컬 시각(datetime)."""
    s = str(s).strip()
    if len(s) == 10:
        return date.fromisoformat(s)
    dt = datetime.fromisoformat(s.replace(" ", "T", 1))
    if dt.tzinfo is None:  # 시간대 없이 적은 시각은 이 PC 시간대로
        dt = dt.astimezone()
    return dt.replace(second=0, microsecond=0)


def fmt_bound(b: Bound | None) -> str | None:
    """versions.json·출력에 적는 꼴: 날짜만이면 'YYYY-MM-DD', 시각이면 'YYYY-MM-DD HH:MM'(로컬)."""
    if b is None:
        return None
    if isinstance(b, datetime):
        return b.astimezone().strftime("%Y-%m-%d %H:%M")
    return b.isoformat()


def bound_start(b: Bound | None) -> datetime | None:
    """경계 시작(이 시각 포함)."""
    if b is None or isinstance(b, datetime):
        return b
    return datetime.combine(b, time()).astimezone()


def bound_end(b: Bound | None) -> datetime | None:
    """경계 끝(이 시각 빼고): 날짜면 다음 날 0시, 시각이면 그 분의 끝(17:59 -> 18:00)."""
    if b is None:
        return None
    if isinstance(b, datetime):
        return b + timedelta(minutes=1)
    return datetime.combine(b + timedelta(days=1), time()).astimezone()


def in_bounds(ts: datetime | None, since: Bound | None, until: Bound | None) -> bool:
    """응답(또는 커밋) 시각 하나가 기간 안인가. 경계가 있는데 시각이 없으면 뺀다."""
    if since is None and until is None:
        return True
    if ts is None:
        return False
    lo, hi = bound_start(since), bound_end(until)
    return (lo is None or ts >= lo) and (hi is None or ts < hi)


def day_share(day: str, since: Bound | None, until: Bound | None) -> float:
    """그날 24시간 가운데 기간 안에 든 몫. 날짜 경계면 늘 1, 시각 경계로 잘린 날은 시간/24."""
    if day == "unknown":
        return 0.0
    d = date.fromisoformat(day)
    lo, hi = bound_start(d), bound_end(d)
    full = (hi - lo).total_seconds()
    s, e = bound_start(since), bound_end(until)
    if s and s > lo:
        lo = s
    if e and e < hi:
        hi = e
    return max(0.0, (hi - lo).total_seconds() / full)


def counted_days(records: list["Record"], since: Bound | None, until: Bound | None) -> float:
    """하루 토큰의 '일수': 기록이 있는 날마다 day_share를 더한다(날짜만 쓴 기간이면 기록 있는 날 수)."""
    return sum(day_share(d, since, until) for d in {r.day for r in records} if d != "unknown")


@dataclass
class Record:
    """assistant 응답 하나의 사용량. 숫자와 이름·시각만 든다."""

    project: str
    session: str
    day: str  # 로컬 날짜 YYYY-MM-DD, 시각이 없으면 "unknown"
    agent: str
    tokens: tuple[int, int, int, int]
    ts: datetime | None = None  # 로컬 시각 (커밋과 잇는 데 씀)
    run: str | None = None  # 하위 에이전트 한 번 띄운 것의 agentId (메인이면 None)
    mid: str | None = None  # message.id (DB에 한 번만 넣는 열쇠, 출력하지 않음)


@dataclass
class Stats:
    files: int = 0
    lines: int = 0
    broken_lines: int = 0
    assistant_lines: int = 0
    duplicate_lines: int = 0  # 이미 센 message.id라 건너뛴 줄


@dataclass
class _Pending:
    project: str
    session: str
    day: str
    agent_id: str | None  # 하위 에이전트 파일이면 그 agentId
    tokens: tuple[int, int, int, int]
    ts: datetime | None
    mid: str | None = None


@dataclass
class HumanMsg:
    """메인 대화의 사람(또는 다른 세션이 보낸) 메시지 하나. 글은 없다 — 시각과 꼬리표 여부만."""

    session: str
    ts: datetime | None
    tagged: bool  # 글이 `<`로 시작(세션 사이 메시지·알림·명령)
    uid: str | None = None  # 줄의 uuid (DB에 한 번만 넣는 열쇠, 출력하지 않음)
    project: str = ""


@dataclass
class ScanResult:
    records: list[Record] = field(default_factory=list)
    stats: Stats = field(default_factory=Stats)
    # 프로젝트별 작업 폴더(cwd) 횟수. git 저장소를 찾는 데만 쓰고 출력하지 않는다.
    cwds: dict[str, Counter] = field(default_factory=dict)
    humans: list[HumanMsg] = field(default_factory=list)  # 기간 안의 것만
    spawns: dict[str, int] = field(default_factory=dict)  # 세션 → 다른 세션을 띄운 횟수(기간과 상관없이)


def default_root() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".claude") / "projects"


def local_time(ts: object) -> datetime | None:
    if not isinstance(ts, str) or not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return None
    if dt.tzinfo is None:  # 기록 시각은 UTC로 적힌다
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone()


def local_day(ts: object) -> str:
    dt = local_time(ts)
    return dt.date().isoformat() if dt else "unknown"


def _int(v: object) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def _project_of(path: Path, root: Path) -> str:
    rel = path.relative_to(root).parts
    return rel[0] if len(rel) > 1 else root.name


def _subagent_id(path: Path) -> str | None:
    if path.parent.name == "subagents" and path.name.startswith("agent-"):
        return path.stem[len("agent-") :]
    return None


def project_terms(project: str | None) -> list[str]:
    """'--project a,b' → ['a', 'b'] (소문자). 폴더 이름을 바꿔 기록이 두 곳에 나뉠 때 둘 다 보려고."""
    return [t.strip().lower() for t in (project or "").split(",") if t.strip()]


def matches_project(name: str, project: str | None) -> bool:
    terms = project_terms(project)
    return not terms or any(t in name.lower() for t in terms)


def find_files(root: Path, project: str | None = None) -> list[Path]:
    files = []
    for p in sorted(root.rglob("*.jsonl")):
        if not matches_project(_project_of(p, root), project):
            continue
        files.append(p)
    return files


def scan(
    root: Path,
    since: Bound | None = None,
    until: Bound | None = None,
    project: str | None = None,
) -> ScanResult:
    result = ScanResult()
    stats = result.stats
    seen_ids: set[str] = set()
    pending: list[_Pending] = []
    tool_type: dict[str, str] = {}  # Task/Agent tool_use id -> subagent_type
    agent_tool: dict[str, str] = {}  # agentId -> 띄운 tool_use id
    meta_type: dict[str, str] = {}  # agentId -> meta.json의 agentType (보조)
    spawn_ids: set[str] = set()  # 이미 센 세션 띄우기 tool_use id (한 응답이 여러 줄로 나뉘어 적힌다)
    humans: list[HumanMsg] = []

    for path in find_files(root, project):
        stats.files += 1
        proj = _project_of(path, root)
        sub_id = _subagent_id(path)
        if sub_id:
            _read_meta(path.with_suffix(".meta.json"), sub_id, agent_tool, meta_type)
        with path.open(encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                if not raw.strip():
                    continue
                stats.lines += 1
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError:
                    stats.broken_lines += 1
                    continue
                if not isinstance(obj, dict):
                    stats.broken_lines += 1
                    continue
                kind = obj.get("type")
                msg = obj.get("message")
                msg = msg if isinstance(msg, dict) else {}
                if kind == "assistant":
                    stats.assistant_lines += 1
                    _collect_agent_calls(msg, tool_type)
                    if sub_id is None and obj.get("isSidechain") is not True:
                        n = _count_spawns(msg, spawn_ids)
                        if n:
                            sess = str(obj.get("sessionId") or path.stem)
                            result.spawns[sess] = result.spawns.get(sess, 0) + n
                    mid = msg.get("id")
                    if isinstance(mid, str) and mid:
                        if mid in seen_ids:
                            stats.duplicate_lines += 1
                            continue
                        seen_ids.add(mid)
                    usage = msg.get("usage")
                    usage = usage if isinstance(usage, dict) else {}
                    tokens = tuple(_int(usage.get(k)) for k in TOKEN_FIELDS)
                    cwd = obj.get("cwd")
                    if isinstance(cwd, str) and cwd:
                        result.cwds.setdefault(proj, Counter())[cwd] += 1
                    agent_id = sub_id
                    if agent_id is None and obj.get("isSidechain") is True:
                        aid = obj.get("agentId")
                        agent_id = aid if isinstance(aid, str) else ""
                    pending.append(
                        _Pending(
                            project=proj,
                            session=str(obj.get("sessionId") or path.stem),
                            day=local_day(obj.get("timestamp")),
                            agent_id=agent_id,
                            tokens=tokens,  # type: ignore[arg-type]
                            ts=local_time(obj.get("timestamp")),
                            mid=mid if isinstance(mid, str) and mid else None,
                        )
                    )
                elif kind == "user":
                    _collect_agent_result(obj, msg, agent_tool)
                    if sub_id is None and obj.get("isSidechain") is not True and obj.get("isMeta") is not True:
                        tagged = human_tag(msg.get("content"))
                        if tagged is not None:
                            uid = obj.get("uuid")
                            humans.append(HumanMsg(
                                session=str(obj.get("sessionId") or path.stem),
                                ts=local_time(obj.get("timestamp")), tagged=tagged,
                                uid=uid if isinstance(uid, str) and uid else None, project=proj,
                            ))

    for p in pending:
        if not in_bounds(p.ts, since, until):
            continue
        result.records.append(
            Record(
                project=p.project,
                session=p.session,
                day=p.day,
                agent=_agent_label(p.agent_id, tool_type, agent_tool, meta_type),
                tokens=p.tokens,
                ts=p.ts,
                run=p.agent_id or None,
                mid=p.mid,
            )
        )
    result.humans = [h for h in humans if in_bounds(h.ts, since, until)]
    return result


def human_tag(content: object) -> bool | None:
    """사람 메시지인가와 꼬리표인가: None = 사람 메시지 아님(도구 결과·글 없음), True = 글이 모두 `<`로 시작.

    글은 돌려주지 않는다. 하네스가 사람 글 앞에 붙이는 `<system-reminder>` 덩이가 있어, 덩이 가운데
    하나라도 `<`로 시작하지 않으면 사람이 친 메시지로 본다.
    """
    if isinstance(content, str):
        t = content.strip()
        return t.startswith("<") if t else None
    if not isinstance(content, list):
        return None
    texts = []
    for c in content:
        if not isinstance(c, dict):
            continue
        if c.get("type") == "tool_result":
            return None
        if c.get("type") == "text" and isinstance(c.get("text"), str) and c["text"].strip():
            texts.append(c["text"].lstrip().startswith("<"))
    return all(texts) if texts else None


def _count_spawns(msg: dict, seen: set[str]) -> int:
    content = msg.get("content")
    if not isinstance(content, list):
        return 0
    n = 0
    for c in content:
        if not (isinstance(c, dict) and c.get("type") == "tool_use" and isinstance(c.get("name"), str)):
            continue
        if not c["name"].endswith(SPAWN_TOOLS):
            continue
        tid = c.get("id")
        if isinstance(tid, str):
            if tid in seen:
                continue
            seen.add(tid)
        n += 1
    return n


def _agent_label(
    agent_id: str | None,
    tool_type: dict[str, str],
    agent_tool: dict[str, str],
    meta_type: dict[str, str],
) -> str:
    if agent_id is None:
        return MAIN_AGENT
    tid = agent_tool.get(agent_id)
    if tid and tid in tool_type:
        return tool_type[tid]
    return meta_type.get(agent_id) or UNKNOWN_AGENT


def _collect_agent_calls(msg: dict, tool_type: dict[str, str]) -> None:
    content = msg.get("content")
    if not isinstance(content, list):
        return
    for c in content:
        if (
            isinstance(c, dict)
            and c.get("type") == "tool_use"
            and c.get("name") in AGENT_TOOLS
            and isinstance(c.get("id"), str)
        ):
            inp = c.get("input")
            st = inp.get("subagent_type") if isinstance(inp, dict) else None
            tool_type[c["id"]] = st if isinstance(st, str) and st else DEFAULT_SUBAGENT


def _collect_agent_result(obj: dict, msg: dict, agent_tool: dict[str, str]) -> None:
    """Task/Agent 결과 줄에서 agentId ↔ tool_use id만 잇는다(결과 본문은 보지 않는다)."""
    tur = obj.get("toolUseResult")
    if not isinstance(tur, dict) or not isinstance(tur.get("agentId"), str):
        return
    content = msg.get("content")
    if not isinstance(content, list):
        return
    for c in content:
        if isinstance(c, dict) and c.get("type") == "tool_result":
            tid = c.get("tool_use_id")
            if isinstance(tid, str):
                agent_tool.setdefault(tur["agentId"], tid)
                return


def _read_meta(
    path: Path, agent_id: str, agent_tool: dict[str, str], meta_type: dict[str, str]
) -> None:
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(meta, dict):
        return
    if isinstance(meta.get("toolUseId"), str):
        agent_tool.setdefault(agent_id, meta["toolUseId"])
    if isinstance(meta.get("agentType"), str) and meta["agentType"]:
        meta_type[agent_id] = meta["agentType"]


def group(records: list[Record], by: str) -> list[dict]:
    sums: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    counts: dict[str, int] = defaultdict(int)
    for r in records:
        key = getattr(r, by)
        acc = sums[key]
        for i, v in enumerate(r.tokens):
            acc[i] += v
        counts[key] += 1
    rows = [
        {"key": k, "messages": counts[k], **dict(zip(TOKEN_FIELDS, v)), "total": sum(v)}
        for k, v in sums.items()
    ]
    # 날짜는 시간 순서가 읽기 쉽고, 나머지는 큰 것부터
    if by == "day":
        rows.sort(key=lambda r: r["key"])
    else:
        rows.sort(key=lambda r: (-r["total"], r["key"]))
    return rows


def totals(rows: list[dict]) -> dict:
    return {k: sum(r[k] for r in rows) for k in ("messages", *TOKEN_FIELDS, "total")}
