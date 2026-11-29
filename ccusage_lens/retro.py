"""버전 회고: 지금 버전과 앞 버전의 숫자를 규칙에 대 보고 병목·개선 후보·성공 기준 달성 여부를 낸다.

모델을 부르지 않는다(토큰 0). 재료는 셋이다.
- 숫자: versions.summarize(토큰·하루 토큰·만들기 커밋 1개당 토큰·커밋 종류·세 축 지표)와
  structure.breakdown(칸별 몫·병목). 세 축(속도·정확성·토큰) 판정은 axes.judge — 평가 틀은 docs/methods/README.md.
- 성공 기준: docs/methods/<vN>.md의 '성공 기준' 표. 표의 기준 이름을 낱말로 지표에 잇고, 목표 칸의
  "30% 이하"·"0.79억보다 낮게"·"v3보다 낮게"를 규칙으로 읽는다. 표가 없으면 '기준 없음'.
- 처방 규칙표: 병목 → 처방. 기본값은 아래 DEFAULT_REMEDIES, ~/.ccusage-lens/remedies.json으로 더하거나
  바꾼다(같은 name은 바꾸고 새 name은 더함, "enabled": false면 끔).

    {"remedies": [{"name": "lane_heavy", "metric": "node.lane.share", "op": ">", "value": 0.3,
                   "title": "레인 줄이기", "do": "레인을 둘로 줄인다", "why": "레인 몫 {pct}"}],
     "criteria": [{"match": "레인", "metric": "node.lane.share"}]}

지표 이름: METRICS의 것, node.<칸>.share(그 칸의 몫), node.<칸>.delta(앞 버전보다 늘어난 몫, %p/100),
<지표>.ratio(앞 버전 대비 배수 — tokens_per_day.ratio 등).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from .kinds import lens_home
from .reader import MAIN_AGENT, in_bounds, parse_bound

# 회고가 쓰는 지표 (node.*·*.ratio는 따로 만든다)
METRICS = {
    "tokens": "토큰 합",
    "tokens_per_day": "하루 토큰",
    "tokens_per_build_commit": "만들기 커밋 1개당 토큰",
    "cache_read_share": "다시 읽은 양 몫",
    "main_share": "메인 대화 몫",
    "subagent_share": "하위 에이전트 몫",
    "agent_kinds": "하위 에이전트 종류 수",
    "start_cost_per_run": "하위 에이전트 한 번 띄울 때 새로 기억한 양",
    "cleanup_to_build": "정리 커밋 ÷ 만들기 커밋",
    "top_share": "병목 칸 몫",
    "long_main_share": "오래 산 세션 몫",
    "long_main_count": "오래 산 세션 수",
    # 세 축 (axes.py)
    "request_minutes_median": "요청 하나 걸린 시간(중앙값)",
    "active_hours": "기계 시간",
    "turns_per_build_commit": "만들기 커밋 1개당 턴",
    "build_commits_per_active_hour": "기계 시간 1시간당 만들기 커밋",
    "rework_ratio": "다시 손댄 비율",
    "first_push_green": "첫 push Actions 초록",
    "followups_per_request": "요청 하나에 덧붙인 메시지",
    "review_first_pass": "첫 검토 통과율",
    "avg_context_per_turn": "턴당 평균 문맥",
    "lead_share": "총괄 세션 몫",
}
SHARE_METRICS = {"cache_read_share", "main_share", "subagent_share", "top_share", "long_main_share",
                 "rework_ratio", "first_push_green", "review_first_pass", "lead_share"}
AXIS_KEYS = ("request_minutes_median", "active_hours", "turns_per_build_commit", "build_commits_per_active_hour",
             "rework_ratio", "first_push_green", "followups_per_request", "review_first_pass",
             "avg_context_per_turn", "lead_share")


@dataclass
class Remedy:
    name: str
    metric: str
    op: str  # ">" 또는 "<"
    value: float
    title: str  # 다음 버전 이름에 붙는 짧은 말
    do: str  # 다음 버전 규칙 한 줄 (NEXT.md 규칙 줄·version note에 들어감)
    why: str  # 근거 글. {pct}·{num}·{x}·{pp}를 넣을 수 있다
    enabled: bool = True


# 위에서부터 중요한 순. 걸린 것 가운데 위 3개가 개선 후보가 된다.
DEFAULT_REMEDIES = (
    # 총괄 = 다른 세션을 띄운 세션(없으면 메인 대화가 가장 큰 세션). 그 몫이 절반을 넘으면 나눠 주는 쪽이 만드는 쪽보다 크다.
    Remedy("lead_rotate", "lead_share", ">", 0.5, "총괄도 교대",
           "총괄 세션도 요청 하나만 맡고 NEXT.md 한 쪽 남기고 닫는다. 새 요청은 새 세션, 문맥 40%면 교대.",
           "총괄 세션(다른 세션을 띄운 세션)이 {pct} — 나눠 주는 쪽이 오래 살아 문맥을 답마다 다시 읽었다."),
    Remedy("short_context", "cache_read_share", ">", 0.95, "문맥 짧게",
           "세션을 짧게 끊고, 시작할 때 읽어 들이는 파일을 줄인다(인계 한 쪽만).",
           "토큰의 {pct}가 다시 읽은 양 — 같은 문맥을 거듭 읽는다."),
    Remedy("fewer_reviews", "node.review.delta", ">", 0.02, "검토 줄이기",
           "태스크마다 검토를 띄우지 않고, 시험·Actions가 초록이면 넣는다. 위험한 곳만 한 번 점검.",
           "검토 몫이 앞 버전보다 {pp} 늘었다."),
    Remedy("less_cleanup", "cleanup_to_build", ">", 1.0, "정리 줄이기",
           "정리·넘김 커밋을 따로 만들지 않고 만들기 커밋에 붙인다.",
           "정리 커밋이 만들기 커밋의 {x}배 — 넘김·정리 비용이 만들기보다 크다."),
    Remedy("less_spec", "node.doc.delta", ">", 0.02, "명세 맞추기 줄이기",
           "명세 문서를 먼저 쓰고 맞추지 않는다. README 한 곳과 시험이 명세.",
           "문서 몫이 앞 버전보다 {pp} 늘었다."),
    Remedy("fewer_agents", "agent_kinds", ">", 4, "에이전트 줄이기",
           "역할 에이전트를 없애고 세션이 직접 한다(꼭 필요한 탐색만).",
           "하위 에이전트가 {num}종 — 띄울 때마다 시작 읽기 비용이 든다."),
    Remedy("agent_start", "start_cost_per_run", ">", 40000, "띄우는 횟수 줄이기",
           "하위 에이전트를 띄우는 횟수를 줄이고, 넘기는 문맥을 짧은 브리프로.",
           "하위 에이전트 1회당 새로 기억한 양 {num}."),
    Remedy("smaller_steps", "tokens_per_build_commit.ratio", ">", 1.0, "단계 작게",
           "한 단계를 더 작게 끊고 단계마다 커밋한다.",
           "만들기 커밋 1개당 토큰이 앞 버전의 {x}배."),
)

# 성공 기준 표의 기준 이름 → 지표 (위에서부터 처음 맞는 낱말)
DEFAULT_CRITERIA = (
    {"match": "요청 하나", "metric": "request_minutes_median"},
    {"match": "다시 손댄", "metric": "rework_ratio"},
    {"match": "첫 push", "metric": "first_push_green"},
    {"match": "총괄", "metric": "lead_share"},
    {"match": "하루 토큰", "metric": "tokens_per_day"},
    {"match": "만들기 커밋", "metric": "tokens_per_build_commit"},
    {"match": "다시 읽", "metric": "cache_read_share"},
    {"match": "캐시 읽기", "metric": "cache_read_share"},
    {"match": "하위 에이전트", "metric": "subagent_share"},
    {"match": "검토", "metric": "node.review.share"},
    {"match": "토큰 합", "metric": "tokens"},
)

CLASS_DEFS = (
    "classDef person fill:#eeeeee,stroke:#777,color:#111",
    "classDef session fill:#dbeafe,stroke:#2563eb,color:#111",
    "classDef agent fill:#ede9fe,stroke:#7c3aed,color:#111",
    "classDef review fill:#ffedd5,stroke:#ea580c,color:#111",
    "classDef doc fill:#dcfce7,stroke:#16a34a,color:#111",
    "classDef decision fill:#fef9c3,stroke:#ca8a04,color:#111",
    "classDef hot fill:#fee2e2,stroke:#dc2626,stroke-width:3px,color:#111",
    "classDef waste fill:#ffffff,stroke:#dc2626,stroke-dasharray:5 3,color:#b91c1c",
)
LEGEND = ("범례: 사람(회색 둥근 칸) · 세션(파랑) · 에이전트(보라) · 검토(주황) · 문서·기록(초록 원통) · "
          "갈림(노랑 마름모) · **빨강 굵은 칸 = 토큰이 가장 많이 간 곳(병목)** · 빨강 점선 = 낭비로 본 장치. "
          "칸의 %는 그 버전 토큰 합에서의 몫(캐시 읽기 포함).")


# ---------- 규칙 파일 ----------

def remedies_path() -> Path:
    return lens_home() / "remedies.json"


def _user_file() -> dict:
    p = remedies_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def load_remedies() -> list[Remedy]:
    fields = Remedy.__dataclass_fields__
    user = [Remedy(**{k: v for k, v in d.items() if k in fields}) for d in _user_file().get("remedies", [])]
    by_name = {r.name: r for r in user}
    out = [by_name.pop(r.name, r) for r in DEFAULT_REMEDIES]
    return [r for r in out + list(by_name.values()) if r.enabled]


def load_criteria_map() -> list[dict]:
    return [*_user_file().get("criteria", []), *DEFAULT_CRITERIA]


# ---------- 버전 고르기 ----------

def version_key(name: str) -> str:
    """'v3 세션 하나' → 'v3' (문서 파일 이름)."""
    return name.split()[0] if name.split() else name


def pick_version(name: str, versions: list) -> object | None:
    """이름 그대로, 아니면 앞부분('v3')이 맞는 버전. 'v1'은 'v10 …'에 맞지 않는다."""
    for v in versions:
        if v.name == name:
            return v
    hits = [v for v in versions if v.name.startswith(name) and not v.name[len(name):len(name) + 1].isalnum()]
    return hits[0] if len(hits) == 1 else None


def ordered(versions: list) -> list:
    return sorted(versions, key=lambda v: (v.since or "", v.name))


def previous_of(v, versions: list):
    vs = ordered(versions)
    i = next(i for i, x in enumerate(vs) if x.name == v.name)
    return vs[i - 1] if i > 0 else None


# ---------- 지표 ----------

def flat_metrics(row: dict | None, bd: dict | None, prev_row: dict | None, prev_bd: dict | None) -> dict:
    """회고 규칙이 보는 지표 한 벌. 없는 값은 None."""
    m: dict = {k: None for k in METRICS}
    if row:
        tokens = row["tokens"]
        a = row.get("metrics") or {}
        m.update({
            "tokens": tokens,
            "tokens_per_day": row.get("tokens_per_day"),
            "tokens_per_build_commit": row.get("tokens_per_build_commit"),
            "cache_read_share": row["cache_read"] / tokens if tokens else None,
            "main_share": row["agents"].get(MAIN_AGENT, 0) / tokens if tokens else None,
            "subagent_share": row["subagent_tokens"] / tokens if tokens else None,
            "agent_kinds": len([k for k, t in row["agents"].items() if k != MAIN_AGENT and t]),
            "start_cost_per_run": a.get("start_cost_per_run"),
            "cleanup_to_build": a.get("cleanup_to_build"),
            **{k: row.get(k) for k in AXIS_KEYS},
        })
    if bd and bd["tokens"]:
        prev_nodes = (prev_bd or {}).get("nodes", {}) if prev_bd and prev_bd["tokens"] else None
        for nid, t in bd["nodes"].items():
            m[f"node.{nid}.share"] = t["share"]
            if prev_nodes is not None:
                m[f"node.{nid}.delta"] = t["share"] - prev_nodes.get(nid, {}).get("share", 0.0)
        m["top_share"] = bd["nodes"][bd["hot"][0]]["share"] if bd["hot"] else None
        m["long_main_share"], m["long_main_count"] = long_sessions(bd)
    if prev_row:
        pm = flat_metrics(prev_row, None, None, None)
        for k in METRICS:
            if m.get(k) is not None and pm.get(k):
                m[f"{k}.ratio"] = m[k] / pm[k]
    return m


def long_sessions(bd: dict) -> tuple[float, int]:
    """오래 산 세션: 메인 대화 혼자 병목 기준(hot_share, 20%)을 넘게 쓴 세션들의 몫 합과 수.

    그림이 메인 대화를 세션별로 나누면(main_rest) 그 세션 숫자로, 아니면 총괄 칸(lead) 하나를 한 세션으로 본다.
    v3의 '총괄 둘'(오래 이어 온 총괄 + 폴더 이름을 바꿔 이어받은 세션)처럼 총괄이 여럿이어도 같이 센다.
    """
    th = bd["hot_share"]
    per = [s["share"] for n in bd["nodes"].values() for s in n["sessions"]]
    if not per and "lead" in bd["nodes"]:
        per = [bd["nodes"]["lead"]["share"]]
    long = [x for x in per if x > th]
    return sum(long), len(long)


def metric_label(metric: str, labels: dict | None = None) -> str:
    parts = metric.split(".")
    if parts[0] == "node" and len(parts) == 3:
        name = (labels or {}).get(parts[1], parts[1])
        return f"{name} 몫" if parts[2] == "share" else f"{name} 몫 증감"
    if metric.endswith(".ratio"):
        return f"{METRICS.get(metric[:-6], metric[:-6])} (앞 버전 대비 배수)"
    return METRICS.get(metric, metric)


def is_share(metric: str) -> bool:
    return metric in SHARE_METRICS or metric.endswith(".share") or metric.endswith(".delta")


def amount(n: float | None) -> str:
    """큰 수는 억·만 (웹 format.ts의 amount와 같은 꼴)."""
    if n is None:
        return "-"
    a = abs(n)
    if a >= 1e8:
        return f"{n / 1e8:.{1 if a >= 1e9 else 2}f}억"
    if a >= 1e6:
        return f"{round(n / 1e4):,}만"
    if a >= 1e4:
        return f"{n / 1e4:.1f}".removesuffix(".0") + "만"
    return f"{round(n):,}"


def show(metric: str, v: float | None) -> str:
    if v is None:
        return "-"
    if metric.endswith(".delta"):
        return f"{100 * v:+.1f}%p"
    if is_share(metric):
        return f"{100 * v:.1f}%"
    if metric.endswith(".ratio") or metric == "cleanup_to_build":
        return f"{v:.2f}배"
    if metric == "agent_kinds":
        return f"{int(v)}종"
    if metric == "request_minutes_median":
        return f"{v:.0f}분"
    if metric == "active_hours":
        return f"{v:.1f}시간"
    if metric == "turns_per_build_commit":
        return f"{v:.0f}턴"
    if metric in ("build_commits_per_active_hour", "followups_per_request"):
        return f"{v:.1f}개"
    return amount(v)


# ---------- 처방 ----------

def run_remedies(m: dict, remedies: list[Remedy], labels: dict | None = None, limit: int = 3) -> tuple[list, list]:
    """걸린 처방(위에서부터 limit개 = 개선 후보)과 걸린 것 전부."""
    hits = []
    for r in remedies:
        v = m.get(r.metric)
        if v is None:
            continue
        if not (v > r.value if r.op == ">" else v < r.value if r.op == "<" else False):
            continue
        values = {"value": v, "pct": f"{100 * v:.1f}%", "num": amount(v) if r.metric != "agent_kinds" else str(int(v)),
                  "x": f"{v:.2f}", "pp": f"{100 * v:.1f}%p"}
        try:
            why = r.why.format_map(values)
        except (KeyError, ValueError, IndexError):
            why = r.why
        hits.append({
            "rule": r.name, "title": r.title, "do": r.do, "why": why,
            "evidence": {"metric": r.metric, "label": metric_label(r.metric, labels), "value": v, "op": r.op,
                         "threshold": r.value, "shown": show(r.metric, v), "threshold_shown": show(r.metric, r.value)},
        })
    picked = [{"n": i + 1, **h} for i, h in enumerate(hits[:limit])]
    return picked, hits


# ---------- 성공 기준 ----------

_CMP = (
    (r"이하", "<="), (r"미만", "<"), (r"보다\s*(?:낮게|작게|적게|짧게)", "<"), (r"아래", "<"),
    (r"이상", ">="), (r"초과", ">"), (r"보다\s*(?:높게|크게|많게)", ">"), (r"넘게", ">"),
)
_UNITS = {"%": 0.01, "억": 1e8, "만": 1e4, "분": 1.0, "": 1.0}  # 분은 지표가 분 단위라 그대로
_NUM = r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(%|억|만|분)?\s*"


def parse_target(text: str) -> tuple[str, float | None] | None:
    """목표 칸 → (비교, 값). 값이 None이면 '앞 버전 값'과 비교. 못 읽으면 None."""
    t = text.replace("*", "").strip()
    if "→" in t:
        t = t.split("→")[-1].strip()
    for word, op in _CMP:
        mm = re.search(_NUM + word, t)
        if mm:
            return op, float(mm.group(1).replace(",", "")) * _UNITS[mm.group(2) or ""]
    for word, op in _CMP:
        if re.search(word, t):  # "v3보다 낮게"처럼 숫자 없이 앞 버전과 견줌
            return op, None
    return None


def read_criteria(doc: Path) -> list[dict]:
    """문서의 '성공 기준' 절에 든 표의 줄: 기준·목표·근거. 절이나 표가 없으면 []."""
    if not doc.is_file():
        return []
    rows, in_section = [], False
    for line in doc.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            in_section = "성공 기준" in line
            continue
        if not in_section or not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2 or set(cells[0]) <= {"-", ":", " "} or cells[0] == "기준":
            continue
        rows.append({"name": cells[0], "target": cells[1], "why": cells[2] if len(cells) > 2 else ""})
    return rows


def _criterion_metric(name: str, cmap: list[dict]) -> str | None:
    return next((c["metric"] for c in cmap if c["match"] in name), None)


def judge_criteria(rows: list[dict], m: dict, prev_m: dict | None, cmap: list[dict], labels: dict | None = None) -> list:
    out = []
    for row in rows:
        metric = _criterion_metric(row["name"], cmap)
        parsed = parse_target(row["target"])
        item = {**row, "metric": metric, "op": None, "threshold": None, "value": None, "met": None, "note": ""}
        if metric is None:
            item["note"] = "이 기준을 잴 지표를 모른다(remedies.json의 criteria로 이을 수 있다)"
        elif parsed is None:
            item["note"] = "목표 칸을 규칙으로 읽지 못했다"
        else:
            op, th = parsed
            if th is None:
                th = (prev_m or {}).get(metric)
                item["note"] = "앞 버전 값과 견줌"
            v = m.get(metric)
            item.update(op=op, threshold=th, value=v)
            if v is None or th is None:
                item["note"] = "아직 숫자가 없다"
            else:
                item["met"] = {"<": v < th, "<=": v <= th, ">": v > th, ">=": v >= th}[op]
            item["value_shown"], item["threshold_shown"] = show(metric, v), show(metric, th)
            item["label"] = metric_label(metric, labels)
        out.append(item)
    return out


def docs_dir_default() -> Path | None:
    """docs/methods를 찾는다: 지금 폴더 → 이 패키지가 든 저장소. 없으면 None."""
    for base in (Path.cwd(), Path(__file__).resolve().parents[1]):
        d = base / "docs" / "methods"
        if d.is_dir():
            return d
    return None


# ---------- 회고 한 벌 ----------

def _vinfo(v) -> dict | None:
    if v is None:
        return None
    return {"name": v.name, "key": version_key(v.name), "since": v.since, "until": v.until, "note": v.note,
            "project": v.project}


def _change(now, before) -> float | None:
    return (now - before) / before if now is not None and before else None


def build(v, prev, row: dict, bd: dict, prev_row: dict | None, prev_bd: dict | None,
          feedback: list, docs: Path | None, remedies: list[Remedy] | None = None,
          cmap: list[dict] | None = None) -> dict:
    """회고 한 벌(JSON 꼴). markdown()이 이것으로 초안을 쓴다."""
    labels = {nid: t["label"] for nid, t in {**(prev_bd or {}).get("nodes", {}), **bd["nodes"]}.items()}
    m = flat_metrics(row, bd, prev_row, prev_bd)
    prev_m = flat_metrics(prev_row, prev_bd, None, None) if prev_row else None
    candidates, hits = run_remedies(m, remedies if remedies is not None else load_remedies(), labels)

    numbers = {}
    for k in ("tokens", "tokens_per_day", "tokens_per_build_commit", "cache_read_share", "subagent_share"):
        before = prev_m.get(k) if prev_m else None
        numbers[k] = {"label": METRICS[k], "now": m.get(k), "before": before,
                      "change": None if is_share(k) else _change(m.get(k), before),
                      "now_shown": show(k, m.get(k)), "before_shown": show(k, before)}
    commits = row.get("commits")

    prev_nodes = (prev_bd or {}).get("nodes", {})
    node_rows = []
    for nid in sorted(set(bd["nodes"]) | set(prev_nodes), key=lambda k: -max(
            bd["nodes"].get(k, {}).get("share", 0), prev_nodes.get(k, {}).get("share", 0))):
        now, before = bd["nodes"].get(nid), prev_nodes.get(nid)
        node_rows.append({
            "id": nid, "label": labels.get(nid, nid),
            "share": now["share"] if now else 0.0, "total": now["total"] if now else 0,
            "before": before["share"] if before else None,
            "delta": (now["share"] if now else 0.0) - (before["share"] if before else 0.0)
            if prev_bd and prev_bd["tokens"] else None,
            "hot": nid in bd["hot"],
        })

    key = version_key(v.name)
    doc = docs / f"{key}.md" if docs else None
    crit_rows = read_criteria(doc) if doc else []
    criteria = {
        "source": f"docs/methods/{key}.md" if crit_rows else None,
        "rows": judge_criteria(crit_rows, m, prev_m, cmap if cmap is not None else load_criteria_map(), labels),
    }
    judged = [c["met"] for c in criteria["rows"] if c["met"] is not None]
    criteria["met"] = sum(judged)
    criteria["judged"] = len(judged)

    from .axes import judge

    axes, verdict = judge(m, prev_m, (commits or {}).get("build") if commits else None, row.get("counted_days"))
    for a in axes:
        a["now_shown"], a["before_shown"] = show(a["metric"], a["now"]), show(a["metric"], a["before"])
    side = {}
    for k in AXIS_KEYS:
        before = prev_m.get(k) if prev_m else None
        side[k] = {"label": METRICS[k], "now": m.get(k), "before": before,
                   "now_shown": show(k, m.get(k)), "before_shown": show(k, before)}

    hot = [{"id": h, "label": labels.get(h, h), "share": bd["nodes"][h]["share"], "total": bd["nodes"][h]["total"]}
           for h in bd["hot"]]
    fb_rows = [asdict(f) for f in feedback_for(v, feedback)]
    out = {
        "version": _vinfo(v), "previous": _vinfo(prev),
        "active_days": row.get("active_days"), "counted_days": row.get("counted_days"), "commits": commits,
        "numbers": numbers, "axes": axes, "verdict": verdict, "axis_metrics": side, "nodes": node_rows, "hot": hot, "hot_share": bd["hot_share"],
        "criteria": criteria, "candidates": candidates, "matched": len(hits),
        "feedback": fb_rows,
        "next_name": next_version_name(v.name, candidates[0]["title"]) if candidates else None,
    }
    out["headline"] = headline(out)
    out["_diagram"] = bd.get("diagram")
    out["_nodes"] = bd["nodes"]
    return out


def _counted(r: dict) -> str:
    n, a = r.get("counted_days"), r.get("active_days")
    return f" (시각 경계로 잘린 날은 시간/24로 세어 {n:g}일)" if n is not None and n != a else ""


def feedback_for(v, items: list) -> list:
    """그 버전 이름이 붙은 피드백, 버전이 없으면 적은 날이 그 버전 기간에 드는 것."""
    out = []
    for f in items:
        if f.version:
            if f.version == v.name:
                out.append(f)
            continue
        try:  # 적은 시각(YYYY-MM-DD HH:MM)을 버전 경계(날짜 또는 시각)에 댄다
            when = parse_bound(f.created) if f.created else None
        except ValueError:
            continue
        if when is None:
            continue
        if not isinstance(when, datetime):
            when = datetime.combine(when, datetime.min.time()).astimezone()
        if in_bounds(when, v.since_bound(), v.until_bound()):
            out.append(f)
    return out


def headline(r: dict) -> str:
    """맨 위 한 줄: 병목과 첫 후보."""
    name = r["version"]["name"]
    if not r["numbers"]["tokens"]["now"]:
        return f"{name}: 아직 기록이 없다."
    hot = r["hot"][0] if r["hot"] else None
    part = f"병목은 {hot['label']} {100 * hot['share']:.1f}%" if hot else "병목 칸 없음"
    if r["candidates"]:
        c = r["candidates"][0]
        return f"{name}: {part} → 다음 후보 '{c['title']}' ({c['evidence']['label']} {c['evidence']['shown']})."
    return f"{name}: {part}, 걸린 처방 규칙 없음."


def next_version_name(name: str, title: str) -> str:
    mm = re.match(r"v(\d+)", name)
    return f"v{int(mm.group(1)) + 1} {title}" if mm else f"{name} 다음 {title}"


# ---------- Mermaid ----------

def _q(s: str) -> str:
    return s.replace('"', "#quot;").replace("\n", "<br/>")


def mermaid(diagram: dict | None, nodes: dict, hot: list[str], tokens: int) -> str:
    """구조 그림(structure.py의 칸·화살표)을 Mermaid로. 칸에 몫·토큰을 붙이고 병목은 hot."""
    lines = ["flowchart TD"]
    shapes = {"pill": ("([", "])"), "cylinder": ("[(", ")]"), "diamond": ("{", "}"), "sub": ("[[", "]]")}

    def num(nid: str) -> str:
        t = nodes.get(nid)
        return f"\n{100 * t['share']:.1f}% · {amount(t['total'])}" if t and t["total"] and tokens else ""

    if diagram:
        for n in diagram["nodes"]:
            a, b = shapes.get(n["shape"], ("[", "]"))
            cls = "hot" if n["id"] in hot else "waste" if n.get("waste") else \
                {"store": "doc", "waste": "waste"}.get(n["kind"], n["kind"])
            lines.append(f'  {n["id"]}{a}"{_q(n["label"] + num(n["id"]))}"{b}:::{cls}')
        for e in diagram["edges"]:
            arrow = "-.->" if e.get("dashed") else "-->"
            label = f'|"{_q(e["label"])}"|' if e.get("label") else ""
            lines.append(f"  {e['from']} {arrow}{label} {e['to']}")
    else:
        lines.append('  U(["사용자"]):::person')
        for nid, t in sorted(nodes.items(), key=lambda kv: -kv[1]["total"]):
            if t["total"]:
                cls = "hot" if nid in hot else "session"
                lines.append(f'  U --> {nid}["{_q(t["label"] + num(nid))}"]:::{cls}')
    lines += [f"  {c}" for c in CLASS_DEFS]
    return "\n".join(lines)


# ---------- 초안 ----------

def _span(v: dict) -> str:
    return f"{v['since'] or '…'} ~ {v['until'] or '…'}"


def _delta(d: float | None) -> str:
    return "-" if d is None else f"{100 * d:+.1f}%p"


def _chg(c: float | None) -> str:
    if c is None:
        return "-"
    n = round(abs(100 * c))
    return "±0%" if n == 0 else f"{'▼' if c < 0 else '▲'}{n}%"


def markdown(r: dict, polished: str | None = None) -> str:
    v, p = r["version"], r["previous"]
    pk = p["key"] if p else "앞 버전"
    out = [
        f"# {v['name']} — 회고 초안 ({_span(v)})",
        "",
        "> `ccusage-lens retro`가 숫자와 규칙으로 쓴 초안이다(모델을 부르지 않음). 고쳐 쓴 뒤 "
        f"`docs/methods/{v['key']}.md`에 옮긴다. 피드백 글은 넣기 전에 경로·코드가 없는지 본다.",
        "",
        f"**한 줄**: {r['headline']}",
        "",
        "## 무엇이었나",
        f"- 규칙: {v['note'] or '(설명 없음 — version add --note)'}",
        f"- 앞 버전: {p['name']} ({_span(p)})" if p else "- 앞 버전: 없음(첫 버전)",
        f"- 기록이 있는 날 {r['active_days'] or 0}일" + _counted(r),
        "",
        "## 구조 그림",
        "",
        "```mermaid",
        mermaid(r.get("_diagram"), r.get("_nodes", {}), [h["id"] for h in r["hot"]], r["numbers"]["tokens"]["now"] or 0),
        "```",
        "",
    ]
    if r["hot"]:
        out.append("**병목**: " + " · ".join(f"{h['label']} {100 * h['share']:.1f}% ({amount(h['total'])})"
                                            for h in r["hot"])
                   + f" — 가장 큰 칸과 {100 * r['hot_share']:.0f}%를 넘는 칸.")
    else:
        out.append("**병목**: 아직 숫자가 없다.")
    out += ["", LEGEND, "", f"## 숫자 ({pk} 대비)", "", f"| 숫자 | {pk} | {v['key']} | 증감 |", "|---|---:|---:|---:|"]
    for k, n in r["numbers"].items():
        ch = _delta(n["now"] - n["before"]) if is_share(k) and n["now"] is not None and n["before"] is not None \
            else _chg(n["change"])
        out.append(f"| {n['label']} | {n['before_shown']} | {n['now_shown']} | {ch} |")
    c = r["commits"]
    if c:
        out.append(f"| 커밋 (만들기·정리·문서) | | {c['commits']} ({c.get('build', 0)}·{c.get('cleanup', 0)}·"
                   f"{c.get('docs', 0)}) | |")
    out += ["", "### 칸별 토큰 몫", "", f"| 칸 | {pk} | {v['key']} | 증감 |", "|---|---:|---:|---:|"]
    for n in r["nodes"]:
        name = f"**{n['label']}** (병목)" if n["hot"] else n["label"]
        before = "-" if n["before"] is None else f"{100 * n['before']:.1f}%"
        out.append(f"| {name} | {before} | {100 * n['share']:.1f}% | {_delta(n['delta'])} |")

    out += axes_markdown(r, pk)
    out += ["", "## 성공 기준", ""]
    cr = r["criteria"]
    if not cr["rows"]:
        out.append(f"기준 없음 — `docs/methods/{v['key']}.md`에 '성공 기준' 표가 없다. 다음 버전 문서에는 표를 둔다"
                   "(| 기준 | 목표 | 근거 |, 목표는 `30% 이하`·`0.79억보다 낮게`처럼).")
    else:
        said = (f"{cr['judged']}개 가운데 {cr['met']}개 달성." if cr["judged"]
                else f"기준 {len(cr['rows'])}개, 아직 잴 숫자가 없다.")
        out += [f"{cr['source']}의 표를 규칙으로 읽음: {said}", "",
                "| 기준 | 목표 | 실제 | 달성 |", "|---|---|---:|---|"]
        for row in cr["rows"]:
            mark = {True: "예", False: "아니오", None: "모름"}[row["met"]]
            note = f" ({row['note']})" if row["note"] else ""
            out.append(f"| {row['name']} | {row['target'].replace('**', '')} | {row.get('value_shown', '-')} | "
                       f"{mark}{note} |")

    out += ["", "## 개선 후보", ""]
    if not r["candidates"]:
        out.append("걸린 처방 규칙이 없다 — 이 버전 규칙을 그대로 두거나 `~/.ccusage-lens/remedies.json`에 규칙을 더한다.")
    for cand in r["candidates"]:
        e = cand["evidence"]
        out.append(f"{cand['n']}. **{cand['title']}** — {cand['why']} (기준 {e['threshold_shown']} "
                   f"{'넘음' if e['op'] == '>' else '밑돎'})  ")
        out.append(f"   할 것: {cand['do']}  ")
        out.append(f"   고르기: `ccusage-lens retro {v['key']} --adopt {cand['n']}`")
    if r["matched"] > len(r["candidates"]):
        out.append(f"\n(걸린 규칙 {r['matched']}개 가운데 위 {len(r['candidates'])}개)")

    out += ["", "## 피드백", ""]
    if not r["feedback"]:
        out.append(f"이 버전에 적힌 피드백이 없다 — `ccusage-lens feedback add \"…\" --version \"{v['name']}\"`.")
    for f in r["feedback"]:
        who = {"user": "사용자", "claude": "Claude"}.get(f["by"], f["by"])
        tags = f" ({', '.join(f['tags'])})" if f["tags"] else ""
        out.append(f"- [{who}] {f['created']} {f['text']}{tags}")
    if polished:
        out += ["", "## 다듬은 글 (`--polish`, claude -p)", "", polished.strip()]
    return "\n".join(out) + "\n"


def axes_markdown(r: dict, pk: str) -> list[str]:
    """'세 축' 절: 축마다 주 지표 앞·지금·좋아짐/같음/나빠짐, 판정, 보조 지표."""
    v, vd = r["version"], r["verdict"]
    out = ["", f"## 세 축 ({pk} 대비, ±15% 안은 같음)", "",
           f"| 축 | 주 지표 | {pk} | {v['key']} | 견줌 |", "|---|---|---:|---:|---|"]
    for a in r["axes"]:
        out.append(f"| {a['label']} | {METRICS[a['metric']]} | {a['before_shown']} | {a['now_shown']} | "
                   f"{a['status_label']} |")
    lean = f" — 지금 숫자로는 {vd['lean_label']} 쪽" if vd.get("lean_label") else ""
    out += ["", f"**판정: {vd['label']}** ({vd['why']}){lean}. 우선순위 정확성 > 속도 > 토큰, "
            "규칙은 docs/methods/README.md.", "", "보조 지표:", "", f"| 지표 | {pk} | {v['key']} |", "|---|---:|---:|"]
    for k, n in r["axis_metrics"].items():
        out.append(f"| {n['label']} | {n['before_shown']} | {n['now_shown']} |")
    return out


def public(r: dict) -> dict:
    """JSON으로 낼 것 (그림 재료는 뺀다)."""
    return {k: v for k, v in r.items() if not k.startswith("_")}


# ---------- --polish ----------

def polish_input(r: dict) -> str:
    """claude -p에 넘길 것: 숫자 요약만(글·경로·피드백 본문 없음)."""
    keep = {
        "version": r["version"]["key"], "previous": r["previous"]["key"] if r["previous"] else None,
        "numbers": {k: {"now": n["now_shown"], "before": n["before_shown"]} for k, n in r["numbers"].items()},
        "nodes": [{"label": n["label"], "share": round(100 * n["share"], 1),
                   "delta_pp": None if n["delta"] is None else round(100 * n["delta"], 1), "hot": n["hot"]}
                  for n in r["nodes"]],
        "criteria": [{"name": c["name"], "met": c["met"]} for c in r["criteria"]["rows"]],
        "candidates": [{"title": c["title"], "evidence": f"{c['evidence']['label']} {c['evidence']['shown']}"}
                       for c in r["candidates"]],
    }
    return json.dumps(keep, ensure_ascii=False)


POLISH_PROMPT = ("아래 JSON은 일하는 방식(방법론 버전) 하나의 토큰 숫자 요약이다. 이것만 보고 한국어 쉬운 말로 "
                 "세 문단(무엇이 병목이었나·숫자가 말하는 것·다음 버전에 바꿀 것)을 써라. 숫자는 그대로 쓰고 "
                 "새 숫자를 지어내지 마라.")


def polish(r: dict, runner=None) -> str | None:
    """`claude -p`로 문장 다듬기. claude가 없거나 실패하면 None."""
    payload = polish_input(r)
    if runner is None:
        exe = shutil.which("claude")
        if not exe:
            return None

        def runner(prompt: str, stdin: str) -> str:
            p = subprocess.run([exe, "-p", prompt], input=stdin, capture_output=True, text=True,
                               encoding="utf-8", timeout=300)
            if p.returncode != 0:
                raise RuntimeError(p.stderr.strip()[:200])
            return p.stdout
    try:
        return runner(POLISH_PROMPT, payload)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return None


# ---------- --adopt ----------

RULE_LINE = re.compile(r"^방법론 \*\*v\d+[^\n]*$", re.M)


def adopt_plan(r: dict, n: int, versions: list, next_md: str | None, today: date) -> dict:
    """후보 n을 고르면 바뀌는 것: 새 버전(version add), 지금 버전의 끝날, NEXT.md 규칙 줄(전·후)."""
    cand = next((c for c in r["candidates"] if c["n"] == n), None)
    if cand is None:
        raise ValueError(f"no candidate {n} (there are {len(r['candidates'])})")
    cur = r["version"]
    name = next_version_name(cur["name"], cand["title"])
    key = version_key(name)
    taken = next((v.name for v in versions if version_key(v.name) == key), None)
    if taken:
        raise ValueError(f"{key} is already recorded ({taken}). adopt from the latest version: "
                         f"ccusage-lens retro {key} --adopt N")
    since = today.isoformat()
    if cur["since"] and since <= cur["since"][:10]:  # 같은 날 시작한 버전이면 다음 날부터
        since = (date.fromisoformat(cur["since"][:10]) + timedelta(days=1)).isoformat()
    close = None
    if not cur["until"] or cur["until"] >= since:
        close = (date.fromisoformat(since) - timedelta(days=1)).isoformat()
    plan = {
        "candidate": cand,
        "new_version": {"name": name, "since": since, "until": None, "project": cur["project"],
                        "note": cand["do"]},
        "close_current": {"name": cur["name"], "until": close} if close else None,
        "next_md": None,
    }
    if next_md is not None:
        m = RULE_LINE.search(next_md)
        before = m.group(0) if m else None
        rest = ""
        if before and "): " in before:
            rest = before.split("): ", 1)[1]
        after = (f"방법론 **{name}**({since[5:]}부터, [docs/methods/{key}.md](docs/methods/{key}.md), "
                 f"`ccusage-lens retro {cur['key']}`의 후보 {n}): {cand['do']}"
                 + (f" 나머지는 {cur['key']}와 같다 — {rest}" if rest else ""))
        plan["next_md"] = {"before": before, "after": after,
                           "text": next_md[:m.start()] + after + next_md[m.end():] if m else after + "\n\n" + next_md}
    return plan


# ---------- 모으기 (명령줄·웹이 같이 씀) ----------

def for_version(v, versions: list, result_of, commits_of, feedback: list, docs: Path | None,
                actions_of=None) -> dict:
    """버전 v와 그 앞 버전의 기록을 읽어 회고 한 벌을 만든다.

    result_of(version) → ScanResult, commits_of(result, version) → 커밋 목록 또는 None,
    actions_of(result, version) → sha: 첫 Actions 결과 또는 None(없으면 첫 push 초록은 '못 잼').
    """
    from .structure import breakdown, load_structure
    from .versions import summarize

    prev = previous_of(v, versions)
    st = load_structure()

    def one(x):
        res = result_of(x)
        acts = actions_of(res, x) if actions_of else None
        return summarize(x, res, commits_of(res, x), acts), breakdown(x.name, res, st)

    row, bd = one(v)
    prow, pbd = one(prev) if prev else (None, None)
    return build(v, prev, row, bd, prow, pbd, feedback, docs)
