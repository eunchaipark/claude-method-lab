"""방법론 버전: 이름·기간·설명을 적어 두고, 버전마다 토큰·에이전트 몫·커밋을 나란히 본다.

버전 목록은 저장소 밖 ~/.ccusage-lens/versions.json에 둔다(CCUSAGE_LENS_HOME으로 바꿈).
적는 것은 이름·날짜·프로젝트 이름 일부·git 폴더·한 줄 설명뿐이다.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .gitlog import Commit
from .kinds import lens_home
from .outcome import join, kind_keys
from .reader import MAIN_AGENT, Bound, ScanResult, counted_days, group, parse_bound, totals


@dataclass
class Version:
    name: str
    since: str | None = None  # 'YYYY-MM-DD'(그날 0시부터) 또는 'YYYY-MM-DD HH:MM'(그 분부터), 이 PC 시간대
    until: str | None = None  # 'YYYY-MM-DD'(그날 끝까지) 또는 'YYYY-MM-DD HH:MM'(그 분 끝까지)
    project: str | None = None
    repo: str | None = None
    note: str = ""

    def since_bound(self) -> Bound | None:
        return parse_bound(self.since) if self.since else None

    def until_bound(self) -> Bound | None:
        return parse_bound(self.until) if self.until else None


def store_path() -> Path:
    return lens_home() / "versions.json"


def load_versions() -> list[Version]:
    p = store_path()
    if not p.is_file():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    fields = Version.__dataclass_fields__
    return [Version(**{k: v for k, v in d.items() if k in fields}) for d in data.get("versions", [])]


def save_versions(versions: list[Version]) -> Path:
    p = store_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    body = {"versions": [asdict(v) for v in sorted(versions, key=lambda v: (v.since or "", v.name))]}
    p.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def upsert(versions: list[Version], new: Version) -> list[Version]:
    """같은 이름이 있으면 바꾸고, 없으면 더한다."""
    return [v for v in versions if v.name != new.name] + [new]


def summarize(v: Version, result: ScanResult, commits: list[Commit] | None,
              actions: dict[str, str] | None = None) -> dict:
    """버전 하나의 숫자: 토큰, 하루 평균, 에이전트별 몫, 커밋 종류, 만들기 커밋 1개당 토큰,
    그리고 세 축 지표(axes.KEYS — 요청 하나 걸린 시간·다시 손댄 비율·첫 push 초록·총괄 몫 …).

    actions는 sha → 첫 Actions 실행 결과(actions.load). None이면 첫 push 초록은 '못 잼'."""
    agents = group(result.records, "agent")
    days = [d for d in group(result.records, "day") if d["key"] != "unknown"]
    # 하루 토큰의 일수: 시각 경계로 잘린 날은 시간/24로 센다(같은 날을 두 버전이 나눠 가지면 합이 1일)
    n_days = round(counted_days(result.records, v.since_bound(), v.until_bound()), 2)
    t = totals(agents)
    grand = t["total"]
    row = {
        **asdict(v),
        "first_day": days[0]["key"] if days else None,
        "last_day": days[-1]["key"] if days else None,
        "active_days": len(days),
        "counted_days": n_days,
        "responses": t["messages"],
        "tokens": grand,
        "tokens_per_day": round(grand / n_days) if n_days else None,
        "cache_read": t["cache_read_input_tokens"],
        "subagent_tokens": sum(r["total"] for r in agents if r["key"] != MAIN_AGENT),
        "agents": {r["key"]: r["total"] for r in agents},
        "commits": None,
        "tokens_per_build_commit": None,
    }
    if commits is not None:
        _, c = join(result.records, commits, "day", v.since_bound(), v.until_bound())
        row["commits"] = {k: c[k] for k in ("commits", *kind_keys(c), "lines_added", "lines_deleted")}
        row["tokens_per_build_commit"] = c["tokens_per_build_commit"]
    from .analyze import metrics, run_rules

    m = metrics(result, commits, v.since_bound(), v.until_bound())
    row["metrics"] = {k: m[k] for k in ("start_cost_per_run", "cleanup_to_build", "subagent_runs")}
    row["findings"] = run_rules(m)
    from .axes import metrics as axis_metrics

    row.update(axis_metrics(result, commits, actions, v.since_bound(), v.until_bound()))
    return row


def demo_versions() -> list[Version]:
    """--demo용 두 버전. 데모 기록은 앞 4일에 하위 에이전트를 많이 쓰게 짜여 있다."""
    return [
        Version("v1 검토 많이", "2026-11-16", "2026-11-19", note="세션 여럿, 단계마다 검토 에이전트"),
        Version("v2 직접 작게", "2026-11-20", "2026-11-22", note="세션 하나가 직접, 검토는 끝에 한 번"),
    ]
