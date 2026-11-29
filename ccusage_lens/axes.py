"""세 축(속도·정확성·토큰)의 지표와 판정. 평가 틀은 docs/methods/README.md.

지표는 개수·시각·이름에서만 뽑는다(대화 본문 없음). 이름은 JSON 키 그대로 쓴다.
- 속도: request_minutes_median(주), active_hours, turns_per_build_commit, build_commits_per_active_hour
- 정확성: rework_ratio(주), first_push_green, followups_per_request, review_first_pass
- 토큰: tokens_per_build_commit(주, versions.summarize가 셈), avg_context_per_turn, lead_share
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import timedelta

from .gitlog import Commit
from .kinds import BUILD, FIX, REVERT
from .outcome import NO_SESSION, in_range, session_of
from .reader import MAIN_AGENT, Bound, ScanResult

ACTIVE_GAP = timedelta(minutes=30)  # 응답 사이 틈이 이보다 길면 쉰 것으로 본다
SAME = 0.15  # 앞 버전 대비 ±15% 안은 '같음'
MIN_BUILD = 10  # 만들기 커밋이 이보다 적으면 보류
MIN_DAYS = 3  # 온전한 날이 이보다 적으면 보류

# 축: (이름, 주 지표, 작을수록 좋은가). 위가 우선순위 높음 — 정확성 > 속도 > 토큰.
AXES = (
    ("accuracy", "정확성", "rework_ratio", True),
    ("speed", "속도", "request_minutes_median", True),
    ("tokens", "토큰", "tokens_per_build_commit", True),
)
KEYS = ("request_minutes_median", "active_hours", "turns_per_build_commit", "build_commits_per_active_hour",
        "rework_ratio", "first_push_green", "followups_per_request", "review_first_pass",
        "avg_context_per_turn", "lead_share", "requests")


def lead_sessions(result: ScanResult) -> set[str]:
    """총괄 = 이 기간에 기록이 있고 다른 세션을 띄운 세션. 없으면 메인 대화가 가장 큰 세션 하나(예전 셈)."""
    present = {r.session for r in result.records}
    leads = {s for s, n in result.spawns.items() if n >= 1 and s in present}
    if leads:
        return leads
    main: dict[str, int] = defaultdict(int)
    for r in result.records:
        if r.agent == MAIN_AGENT:
            main[r.session] += sum(r.tokens)
    top = max(main, key=lambda s: (main[s], s), default=None)
    return {top} if top else set()


def active_hours(result: ScanResult) -> float | None:
    times = sorted(r.ts for r in result.records if r.ts)
    if not times:
        return None
    gaps = (b - a for a, b in zip(times, times[1:]))
    return sum((g for g in gaps if g <= ACTIVE_GAP), timedelta()).total_seconds() / 3600


def _ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def metrics(result: ScanResult, commits: list[Commit] | None, actions: dict[str, str] | None,
            since: Bound | None, until: Bound | None) -> dict:
    """세 축 지표 한 벌. 잴 수 없는 것은 None."""
    recs = result.records
    responses = len(recs)
    tokens = sum(sum(r.tokens) for r in recs)
    hours = active_hours(result)
    m: dict = {k: None for k in KEYS}
    m["active_hours"] = round(hours, 2) if hours is not None else None
    if responses:
        m["avg_context_per_turn"] = round(sum(r.tokens[0] + r.tokens[2] + r.tokens[3] for r in recs) / responses)
    if tokens:
        leads = lead_sessions(result)
        m["lead_share"] = sum(sum(r.tokens) for r in recs if r.session in leads) / tokens

    # 요청 하나 = 메인 대화가 있는 세션 하나: 첫 사람 메시지 → 그 세션의 마지막 커밋(없으면 마지막 응답)
    main_sessions = {r.session for r in recs if r.agent == MAIN_AGENT}
    last_resp: dict[str, object] = {}
    for r in recs:
        if r.ts and (r.session not in last_resp or r.ts > last_resp[r.session]):
            last_resp[r.session] = r.ts
    first_human: dict[str, object] = {}
    untagged: dict[str, int] = defaultdict(int)
    for h in result.humans:
        if h.session not in main_sessions:
            continue
        if h.ts and (h.session not in first_human or h.ts < first_human[h.session]):
            first_human[h.session] = h.ts
        if not h.tagged:
            untagged[h.session] += 1
    in_commits = [c for c in commits if in_range(c, since, until)] if commits is not None else None
    last_commit: dict[str, object] = {}
    if in_commits:
        for s, c in zip(session_of(in_commits, recs), in_commits):
            if s != NO_SESSION and (s not in last_commit or c.when > last_commit[s]):
                last_commit[s] = c.when
    minutes = []
    for s, start in first_human.items():
        end = last_commit.get(s) or last_resp.get(s)
        if end and end >= start:
            minutes.append((end - start).total_seconds() / 60)
    m["requests"] = len(minutes)
    if minutes:
        m["request_minutes_median"] = round(statistics.median(minutes), 1)
    if first_human:
        m["followups_per_request"] = round(
            sum(max(untagged.get(s, 0) - 1, 0) for s in first_human) / len(first_human), 2)

    if in_commits is not None:
        build = sum(c.kind == BUILD for c in in_commits)
        rework = sum(c.kind in (FIX, REVERT) for c in in_commits)
        m["rework_ratio"] = _ratio(rework, build)
        m["turns_per_build_commit"] = round(responses / build, 1) if build else None
        m["build_commits_per_active_hour"] = round(build / hours, 2) if build and hours else None
        merges = [c for c in in_commits if c.merge]
        m["review_first_pass"] = _ratio(sum(not c.rejected for c in merges), len(merges))
        if actions is not None:
            ran = [actions[c.sha] for c in in_commits if c.sha and c.sha in actions]
            m["first_push_green"] = _ratio(sum(x == "success" for x in ran), len(ran))
            m["actions_runs"] = len(ran)
    return m


# ---------- 판정 ----------

def compare(now: float | None, before: float | None, lower_better: bool = True) -> str | None:
    """'better'·'same'·'worse', 잴 수 없으면 None. ±15% 안은 같음. 앞이 0이면 지금도 0이어야 같음."""
    if now is None or before is None:
        return None
    if before == 0:
        if now == 0:
            return "same"
        return "worse" if lower_better else "better"
    change = (now - before) / abs(before)
    if abs(change) <= SAME:
        return "same"
    return "better" if (change < 0) == lower_better else "worse"


VERDICT_LABELS = {"upgrade": "업그레이드", "trade": "교환", "regress": "후퇴", "hold": "보류"}
STATUS_LABELS = {"better": "좋아짐", "same": "같음", "worse": "나빠짐", None: "못 잼"}


def judge(now: dict, before: dict | None, build_commits: int | None, full_days: float | None) -> tuple[list, dict]:
    """세 축 표와 판정. now·before는 지표 한 벌(평평한 dict). README의 판정 규칙 그대로."""
    rows = []
    for key, label, metric, lower in AXES:
        st = compare(now.get(metric), (before or {}).get(metric), lower)
        rows.append({"axis": key, "label": label, "metric": metric, "now": now.get(metric),
                     "before": (before or {}).get(metric), "status": st, "status_label": STATUS_LABELS[st]})
    statuses = {r["axis"]: r["status"] for r in rows}
    better = [r["label"] for r in rows if r["status"] == "better"]
    worse = [r["label"] for r in rows if r["status"] == "worse"]
    short = []
    if build_commits is None:
        short.append("만들기 커밋 모름(git 없음)")
    elif build_commits < MIN_BUILD:
        short.append(f"만들기 커밋 {build_commits}개(<{MIN_BUILD})")
    if (full_days or 0) < MIN_DAYS:
        short.append(f"온전한 날 {full_days or 0:g}일(<{MIN_DAYS})")
    if before is None:
        v, why = "hold", "앞 버전이 없다"
    elif short:
        v, why = "hold", "표본이 작다: " + ", ".join(short)
    elif statuses["accuracy"] == "worse" or (worse and not better):
        v, why = "regress", "나빠짐: " + ", ".join(worse)
    elif better and worse:
        v, why = "trade", f"좋아짐: {', '.join(better)} / 나빠짐: {', '.join(worse)}"
    elif better:
        v, why = "upgrade", "좋아짐: " + ", ".join(better)
    else:
        v, why = "hold", "달라진 축이 없다(또는 잴 수 없다)"
    # 보류여도 지금 숫자로 어느 쪽인지는 적어 둔다
    lean = None
    if v == "hold" and before is not None and (better or worse):
        lean = "regress" if statuses["accuracy"] == "worse" or not better else "trade" if worse else "upgrade"
    return rows, {"verdict": v, "label": VERDICT_LABELS[v], "why": why,
                  "lean": lean, "lean_label": VERDICT_LABELS.get(lean) if lean else None}


def attach(rows: list[dict]) -> list[dict]:
    """버전 줄(versions.summarize)마다 앞 버전(시작 순서) 대비 세 축 표·판정을 붙인다."""
    ordered = sorted(rows, key=lambda r: (r.get("since") or "", r.get("name") or ""))
    prev = None
    for r in ordered:
        c = r.get("commits") or {}
        r["axes"], r["verdict"] = judge(r, prev, c.get(BUILD) if r.get("commits") else None, r.get("counted_days"))
        prev = r
    return rows
