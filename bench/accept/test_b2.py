"""숨긴 받아들임 시험 B2 — 시간대별 묶기 (`--by hour`). docs/methods/bench.md 'B2' 목록 그대로.

과제를 하는 세션은 이 파일을 보지 못한다. `ccusage-lens bench run`이 과제가 끝난 복제 폴더에
넣어 돌린다. 본 저장소의 `uv run pytest`는 tests/만 줍기 때문에 이 파일을 돌리지 않는다.
"""

import json
import re

import pytest

from ccusage_lens.cli import main


@pytest.fixture(autouse=True)
def empty_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CCUSAGE_LENS_HOME", str(tmp_path / "lens-home"))


@pytest.fixture
def root(request):
    return str(request.config.rootpath / "tests" / "fixtures" / "projects")


def call(capsys, *argv):
    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:
        code = e.code
    return code or 0, capsys.readouterr().out


def table(capsys, root, by):
    code, out = call(capsys, "--root", root, "--by", by, "--json", "--top", "0")
    assert code == 0
    return json.loads(out)


def test_hour_names(capsys, root):
    rows = table(capsys, root, "hour")["rows"]
    assert rows
    for r in rows:
        assert re.fullmatch(r"\d\d", r["key"])
        assert 0 <= int(r["key"]) <= 23


def test_hour_total_matches_day(capsys, root):
    hour = table(capsys, root, "hour")
    day = table(capsys, root, "day")
    assert sum(r["total"] for r in hour["rows"]) == sum(r["total"] for r in day["rows"])
    assert hour["total"]["total"] == day["total"]["total"]


def test_hour_order(capsys, root):
    keys = [r["key"] for r in table(capsys, root, "hour")["rows"]]
    assert keys == sorted(keys)


def test_help_shows_hour(capsys):
    code, out = call(capsys, "--help")
    assert code == 0
    assert "hour" in out
