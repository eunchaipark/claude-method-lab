"""--demo: 코드 안에서 만든 가짜 기록과 가짜 커밋. 진짜 기록이 없어도 표·보고서를 볼 수 있게.

숫자는 고정된 씨앗(seed)의 난수라 돌릴 때마다 같다. 이름·시각·숫자 모두 지어낸 것이다.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from .gitlog import Commit
from .reader import MAIN_AGENT, Record, ScanResult, Stats

FIRST_DAY = date(2026, 11, 16)
DAYS = 7
PROJECTS = ("C--work-demo-shop", "C--work-demo-blog")
# (이름, 응답 수 비중, 응답 하나의 크기 배수)
AGENTS = (
    (MAIN_AGENT, 0.55, 1.0),
    ("general-purpose", 0.18, 0.8),
    ("Explore", 0.12, 0.5),
    ("code-reviewer", 0.10, 0.9),
    ("Plan", 0.05, 0.7),
)
# 날짜마다 일의 양(응답 수)과 커밋 종류 수 (build, cleanup, docs, design, other)
DAY_PLAN = (
    (140, (4, 1, 1, 1, 0)),
    (210, (6, 2, 1, 0, 1)),
    (90, (1, 3, 2, 0, 0)),
    (260, (7, 2, 2, 1, 1)),
    (180, (3, 4, 1, 0, 0)),
    (60, (0, 1, 2, 0, 1)),
    (120, (3, 1, 0, 1, 0)),
)
KIND_ORDER = ("build", "cleanup", "docs", "design", "other")


def _in(day: date, since: date | None, until: date | None) -> bool:
    return not ((since and day < since) or (until and day > until))


def demo_result(
    since: date | None = None, until: date | None = None, project: str | None = None
) -> ScanResult:
    rng = random.Random(1128)
    result = ScanResult()
    names = [a[0] for a in AGENTS]
    weights = [a[1] for a in AGENTS]
    scale = {a[0]: a[2] for a in AGENTS}
    lines = 0
    for i, (responses, _) in enumerate(DAY_PLAN):
        day = FIRST_DAY + timedelta(days=i)
        start = datetime(day.year, day.month, day.day, 9).astimezone()
        for n in range(responses):
            proj = PROJECTS[0] if n % 4 else PROJECTS[1]
            session = f"demo-{i + 1:02d}{'a' if n < responses // 2 else 'b'}"
            agent = rng.choices(names, weights)[0]
            k = scale[agent]
            tokens = (
                int(rng.randint(3, 60) * k),
                int(rng.randint(150, 2500) * k),
                int(rng.randint(800, 16000) * k),
                int(rng.randint(15000, 120000) * k),
            )
            ts = start + timedelta(minutes=n * 600 / responses)
            lines += 2
            if project and project.lower() not in proj.lower():
                continue
            if not _in(day, since, until):
                continue
            result.records.append(
                Record(project=proj, session=session, day=day.isoformat(), agent=agent, tokens=tokens, ts=ts)
            )
    dup = len(result.records) // 9  # 실제 기록처럼 같은 message.id가 두 줄에 적힌 셈
    result.stats = Stats(
        files=len(PROJECTS) * DAYS * 2,
        lines=lines + dup,
        broken_lines=1,
        assistant_lines=len(result.records) + dup,
        duplicate_lines=dup,
    )
    return result


def demo_commits() -> list[Commit]:
    rng = random.Random(2811)
    out = []
    for i, (_, kinds) in enumerate(DAY_PLAN):
        day = FIRST_DAY + timedelta(days=i)
        slots = [kind for kind, n in zip(KIND_ORDER, kinds) for _ in range(n)]
        for j, kind in enumerate(slots):
            when = datetime(day.year, day.month, day.day, 10).astimezone() + timedelta(
                minutes=(j + 1) * 480 / (len(slots) + 1)
            )
            big = 6 if kind == "build" else 1
            out.append(
                Commit(when=when, kind=kind, added=rng.randint(20, 120) * big, deleted=rng.randint(5, 60) * big)
            )
    return out
