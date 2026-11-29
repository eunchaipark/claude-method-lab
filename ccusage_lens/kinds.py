"""커밋 종류: 제목 앞부분을 보고 나눈다. 기본 종류에 사용자가 종류를 더하거나 바꿀 수 있다.

사용자 종류는 저장소 밖 ~/.ccusage-lens/kinds.json에 둔다(CCUSAGE_LENS_HOME으로 바꿈).
'build'는 '만들기 커밋 1개당 토큰'에 쓰는 이름이라 지우지 않는다. 'other'는 늘 맨 끝의 나머지다.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

BUILD = "build"
OTHER = "other"


@dataclass
class Kind:
    name: str  # 표·JSON에 쓰는 영문 이름
    label: str  # 보고서에 쓰는 이름
    match: str  # 커밋 제목 앞에서부터 맞춰 보는 정규식 (re.match)


FIX = "fix"
REVERT = "revert"

DEFAULT_KINDS = (
    # 되돌림은 접두어와 상관없이 먼저 본다 — 제목이 Revert로 시작하거나, [되돌림]이거나, 접두어 바로 뒤
    # 첫 낱말이 되돌림. 제목 가운데 낱말로 든 '되돌림'(기능 설명)은 세지 않는다.
    Kind(REVERT, "되돌림", r"(?:Revert|\[되돌림|\[[^\]]*\]\s*되돌림)"),
    Kind(BUILD, "만들기", r"\[(T\d|만들기|구현)"),
    Kind("cleanup", "정리", r"\[(총괄|정리)"),
    Kind("docs", "문서", r"\[(문서|기록)"),
    Kind("design", "설계", r"\[설계"),
    Kind(FIX, "고침", r"\[고침"),  # 앞서 넣은 것을 바로잡는 커밋 (정확성 축 '다시 손댄 비율')
)
OTHER_KIND = Kind(OTHER, "그 밖", "")


def lens_home() -> Path:
    base = os.environ.get("CCUSAGE_LENS_HOME")
    return Path(base) if base else Path.home() / ".ccusage-lens"


def kinds_path() -> Path:
    return lens_home() / "kinds.json"


def load_user_kinds() -> list[Kind]:
    p = kinds_path()
    if not p.is_file():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    return [Kind(d["name"], d.get("label") or d["name"], d["match"]) for d in data.get("kinds", [])]


def save_user_kinds(kinds: list[Kind]) -> Path:
    p = kinds_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"kinds": [asdict(k) for k in kinds]}, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def merge(user: list[Kind]) -> list[Kind]:
    """기본 종류에 사용자 종류를 얹는다: 같은 이름은 바꾸고, 새 이름은 뒤에 더한다. 'other'는 맨 끝."""
    by_name = {k.name: k for k in user if k.name != OTHER}
    out = [by_name.pop(k.name, k) for k in DEFAULT_KINDS]
    return out + list(by_name.values()) + [OTHER_KIND]


def load_kinds() -> list[Kind]:
    return merge(load_user_kinds())


def classify(subject: str, kinds: list[Kind]) -> str:
    s = subject.lstrip()
    for k in kinds:
        if k.match and re.match(k.match, s):
            return k.name
    return OTHER


def names_for(kinds: list[Kind], seen: list[str] = ()) -> list[str]:
    """표에 낼 종류 이름 순서. 규칙이 바뀌어 목록에 없는 종류가 커밋에 있어도 'other' 앞에 넣는다."""
    names = [k.name for k in kinds if k.name != OTHER]
    for n in seen:
        if n not in names and n != OTHER:
            names.append(n)
    return names + [OTHER]
