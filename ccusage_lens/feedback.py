"""피드백: 사용자나 Claude가 방법론·기간에 대해 적은 글과 근거 숫자.

저장 위치는 버전·종류 규칙과 같은 저장소 밖 ~/.ccusage-lens/feedback.json (CCUSAGE_LENS_HOME으로 바꿈).
글에는 코드나 경로가 들어갈 수 있으니 저장소에는 넣지 않는다.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime

from .kinds import lens_home

BY = {"user": "사용자", "claude": "Claude"}
_BY_ALIASES = {"user": "user", "사용자": "user", "나": "user", "claude": "claude", "클로드": "claude"}


@dataclass
class Feedback:
    id: str
    text: str
    by: str = "user"  # user | claude
    tags: list[str] = field(default_factory=list)
    version: str | None = None
    since: str | None = None
    until: str | None = None
    created: str = ""  # 이 PC 시각 YYYY-MM-DD HH:MM
    evidence: dict | None = None  # 자동 분석이 붙인 근거 숫자


def normalize_by(v: str) -> str | None:
    return _BY_ALIASES.get(v.strip().lower())


def feedback_path():
    return lens_home() / "feedback.json"


def load_feedback() -> list[Feedback]:
    p = feedback_path()
    if not p.is_file():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    fields = Feedback.__dataclass_fields__
    return [Feedback(**{k: v for k, v in d.items() if k in fields}) for d in data.get("feedback", [])]


def save_feedback(items: list[Feedback]):
    p = feedback_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"feedback": [asdict(f) for f in items]}, ensure_ascii=False, indent=2),
                 encoding="utf-8")
    return p


def next_id(items: list[Feedback]) -> str:
    nums = [int(f.id[1:]) for f in items if f.id[:1] == "f" and f.id[1:].isdigit()]
    return f"f{max(nums, default=0) + 1}"


def add(items: list[Feedback], **kw) -> Feedback:
    f = Feedback(id=next_id(items), created=datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"), **kw)
    items.append(f)
    return f


def demo_feedback() -> list[Feedback]:
    """--demo용: 데모 버전 둘에 붙은 사용자 피드백."""
    return [
        Feedback("f1", "단계마다 검토 에이전트를 새로 띄우니 같은 파일을 여러 번 읽었다.", "user", ["읽기", "검토"],
                 "v1 검토 많이", "2026-11-16", "2026-11-19", "2026-11-19 21:10"),
        Feedback("f2", "세션 하나가 직접 하니 정리 커밋이 줄었다. 검토는 끝에 한 번이면 충분했다.", "user", ["넘김"],
                 "v2 직접 작게", "2026-11-20", "2026-11-22", "2026-11-22 20:30"),
    ]
