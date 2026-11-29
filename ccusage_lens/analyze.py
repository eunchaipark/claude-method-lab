"""자동 분석: 숫자(지표)를 규칙에 대 보고 '발견'을 낸다. 발견마다 근거 숫자를 붙인다.

규칙은 기본 규칙에 ~/.ccusage-lens/rules.json을 얹는다(같은 이름은 바꾸고, 새 이름은 더함).
지표 이름은 METRICS에 적힌 것만 쓸 수 있다.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from .gitlog import Commit
from .kinds import BUILD, lens_home
from .outcome import join
from .reader import MAIN_AGENT, ScanResult

# 지표 이름 → 뜻. 비율은 0~1.
METRICS = {
    "tokens": "토큰 합계",
    "cache_read_share": "토큰 중 캐시 읽기 몫(같은 문맥을 다시 읽음)",
    "main_share": "토큰 중 메인 대화 몫",
    "subagent_share": "토큰 중 하위 에이전트 몫",
    "output_share": "토큰 중 출력 몫(새로 쓴 글·코드)",
    "subagent_runs": "하위 에이전트를 띄운 횟수",
    "start_cost_per_run": "하위 에이전트 1회당 캐시 쓰기 토큰(띄울 때 읽어 들이는 문맥)",
    "commits": "커밋 수",
    "cleanup_to_build": "정리 커밋 ÷ 만들기 커밋",
    "tokens_per_build_commit": "만들기 커밋 1개당 토큰",
}


@dataclass
class Rule:
    name: str
    metric: str
    op: str  # ">" 또는 "<"
    value: float
    tag: str
    message: str  # {value}·{pct}·{num}·{x}를 넣을 수 있다
    enabled: bool = True


DEFAULT_RULES = (
    Rule("read_heavy", "cache_read_share", ">", 0.90, "읽기",
         "토큰의 {pct}가 캐시 읽기 — 같은 문맥을 다시 읽는 데 많이 쓴다. 세션을 짧게 끊거나 읽어 들이는 파일을 줄일 것."),
    Rule("main_heavy", "main_share", ">", 0.70, "총괄",
         "메인 대화가 토큰의 {pct} — 총괄 문맥이 계속 쌓인다. 긴 세션을 나누거나 요약해 넘길 것."),
    Rule("subagent_heavy", "subagent_share", ">", 0.50, "에이전트",
         "하위 에이전트가 토큰의 {pct} — 검토·탐색 에이전트를 줄일 수 있는지 볼 것."),
    Rule("agent_start", "start_cost_per_run", ">", 40000, "에이전트",
         "하위 에이전트 1회당 캐시 쓰기 {num} — 띄울 때마다 시작 읽기 비용이 크다. 띄우는 횟수를 줄이거나 넘기는 문맥을 줄일 것."),
    Rule("handoff_heavy", "cleanup_to_build", ">", 1.0, "넘김",
         "정리 커밋이 만들기 커밋의 {x}배 — 넘김·정리 비용이 만들기보다 크다."),
)


def rules_path():
    return lens_home() / "rules.json"


def load_user_rules() -> list[Rule]:
    p = rules_path()
    if not p.is_file():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    fields = Rule.__dataclass_fields__
    return [Rule(**{k: v for k, v in d.items() if k in fields}) for d in data.get("rules", [])]


def save_user_rules(rules: list[Rule]):
    p = rules_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"rules": [asdict(r) for r in rules]}, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def load_rules() -> list[Rule]:
    by_name = {r.name: r for r in load_user_rules()}
    out = [by_name.pop(r.name, r) for r in DEFAULT_RULES]
    return [r for r in out + list(by_name.values()) if r.enabled]


def metrics(result: ScanResult, commits: list[Commit] | None, since=None, until=None) -> dict:
    total = cache_read = main = output = sub_cache_write = 0
    runs: set[tuple[str, str]] = set()
    for r in result.records:
        t = sum(r.tokens)
        total += t
        cache_read += r.tokens[3]
        output += r.tokens[1]
        if r.agent == MAIN_AGENT:
            main += t
        else:
            sub_cache_write += r.tokens[2]
            if r.run:
                runs.add((r.session, r.run))

    def share(x: int) -> float | None:
        return x / total if total else None

    m = {
        "tokens": total,
        "cache_read_share": share(cache_read),
        "main_share": share(main),
        "subagent_share": share(total - main),
        "output_share": share(output),
        "subagent_runs": len(runs),
        "start_cost_per_run": round(sub_cache_write / len(runs)) if runs else None,
        "commits": None,
        "cleanup_to_build": None,
        "tokens_per_build_commit": None,
    }
    if commits is not None:
        _, c = join(result.records, commits, "day", since, until)
        build, cleanup = c.get(BUILD, 0), c.get("cleanup", 0)
        m["commits"] = c["commits"]
        # 만들기가 0이면 1로 보고 나눈다(정리만 있었던 기간도 걸리게)
        m["cleanup_to_build"] = cleanup / max(build, 1) if c["commits"] else None
        m["tokens_per_build_commit"] = c["tokens_per_build_commit"]
    return m


def _fmt_num(v: float) -> str:
    for size, unit in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if abs(v) >= size:
            return f"{v / size:.1f}{unit}"
    return f"{v:,.0f}"


def run_rules(m: dict, rules: list[Rule] | None = None) -> list[dict]:
    """맞은 규칙마다 발견 하나: 태그, 글, 근거(지표 값과 기준)."""
    out = []
    for rule in rules if rules is not None else load_rules():
        v = m.get(rule.metric)
        if v is None:
            continue
        hit = v > rule.value if rule.op == ">" else v < rule.value if rule.op == "<" else False
        if not hit:
            continue
        values = {"value": v, "pct": f"{100 * v:.0f}%", "num": _fmt_num(v), "x": f"{v:.1f}"}
        try:
            text = rule.message.format_map(values)
        except (KeyError, ValueError, IndexError):
            text = rule.message
        out.append({
            "rule": rule.name,
            "tag": rule.tag,
            "text": text,
            "evidence": {"metric": rule.metric, "value": v, "op": rule.op, "threshold": rule.value,
                         "tokens": m.get("tokens")},
        })
    return out


def save_findings(items: list, analyses: list[dict]) -> int:
    """발견을 Claude 피드백으로 items에 더한다. 같은 규칙·버전·기간은 한 번만. 더한 수를 돌려준다."""
    from . import feedback as fb

    seen = {(f.evidence or {}).get("rule", "") + "|" + str(f.version) + "|" + str(f.since) + "|" + str(f.until)
            for f in items if f.by == "claude"}
    added = 0
    for t in analyses:
        for f in t["findings"]:
            key = f"{f['rule']}|{t['version']}|{t['since']}|{t['until']}"
            if key in seen:
                continue
            fb.add(items, text=f["text"], by="claude", tags=[f["tag"]], version=t["version"],
                   since=t["since"], until=t["until"], evidence={"rule": f["rule"], **f["evidence"]})
            seen.add(key)
            added += 1
    return added
