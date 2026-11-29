"""--demo: 코드 안에서 만든 가짜 기록과 가짜 커밋. 진짜 기록이 없어도 표·보고서를 볼 수 있게.

숫자는 고정된 씨앗(seed)의 난수라 돌릴 때마다 같다. 이름·시각·숫자 모두 지어낸 것이다.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from .gitlog import Commit
from .reader import MAIN_AGENT, Record, ScanResult, Stats, matches_project

FIRST_DAY = date(2026, 11, 16)
DAYS = 7
PROJECTS = ("C--work-demo-shop", "C--work-demo-blog")
# (이름, 앞 4일 응답 수 비중, 뒤 3일 비중, 응답 하나의 크기 배수)
# 앞 4일(데모 버전 v1)은 하위 에이전트를 많이, 뒤 3일(v2)은 메인이 직접 한다.
AGENTS = (
    (MAIN_AGENT, 0.40, 0.78, 1.0),
    ("general-purpose", 0.22, 0.10, 0.8),
    ("Explore", 0.13, 0.06, 0.5),
    ("code-reviewer", 0.18, 0.04, 0.9),
    ("Plan", 0.07, 0.02, 0.7),
)
SWITCH_DAY = 4
# 날짜마다 일의 양(응답 수)과 커밋 종류 수 (build, cleanup, docs, design, other)
DAY_PLAN = (
    (140, (3, 3, 1, 1, 0)),
    (210, (4, 4, 2, 0, 1)),
    (90, (1, 3, 2, 0, 0)),
    (260, (5, 5, 2, 1, 1)),
    (150, (5, 1, 1, 0, 0)),
    (60, (2, 0, 1, 0, 0)),
    (120, (5, 1, 0, 0, 0)),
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
    scale = {a[0]: a[3] for a in AGENTS}
    lines = 0
    for i, (responses, _) in enumerate(DAY_PLAN):
        day = FIRST_DAY + timedelta(days=i)
        start = datetime(day.year, day.month, day.day, 9).astimezone()
        weights = [a[1] if i < SWITCH_DAY else a[2] for a in AGENTS]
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
            if not matches_project(proj, project):
                continue
            if not _in(day, since, until):
                continue
            # 하위 에이전트는 응답 6개쯤마다 새로 띄운 것으로 친다
            run = None if agent == MAIN_AGENT else f"{session}-{agent}-{n // 6}"
            result.records.append(
                Record(project=proj, session=session, day=day.isoformat(), agent=agent, tokens=tokens, ts=ts, run=run)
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
