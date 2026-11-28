"""방법론 버전: 적어 두기·나란히 보기. 저장 위치는 시험용 임시 폴더."""

import json
from pathlib import Path

import pytest

from ccusage_lens.cli import main

FIX = Path(__file__).parent / "fixtures" / "projects"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CCUSAGE_LENS_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


def test_add_list_replace_remove(home, capsys):
    assert main(["version", "add", "v1", "--since", "2026-11-24", "--until", "2026-11-25", "--note", "검토 많이"]) == 0
    assert main(["version", "add", "v2", "--since", "2026-11-26"]) == 0
    assert main(["version", "add", "v1", "--since", "2026-11-24", "--until", "2026-11-26"]) == 0  # 같은 이름은 바꿈
    data = json.loads((home / "versions.json").read_text(encoding="utf-8"))["versions"]
    assert [v["name"] for v in data] == ["v1", "v2"] and data[0]["until"] == "2026-11-26"
    capsys.readouterr()
    main(["version", "list"])
    assert "v1" in capsys.readouterr().out
    assert main(["version", "remove", "v1"]) == 0
    assert main(["version", "remove", "v1"]) == 2


def test_compare_splits_tokens_by_version(capsys):
    main(["version", "add", "early", "--until", "2026-11-26"])
    main(["version", "add", "late", "--since", "2026-11-27"])
    capsys.readouterr()
    assert main(["compare", "--root", str(FIX), "--json"]) == 0
    rows = {r["name"]: r for r in json.loads(capsys.readouterr().out)["versions"]}
    assert rows["early"]["tokens"] + rows["late"]["tokens"] == 26677  # 날짜가 있는 전부
    assert rows["late"]["tokens"] == 7777


def test_compare_demo_shows_method_change(capsys):
    assert main(["compare", "--demo", "--json"]) == 0
    v1, v2 = json.loads(capsys.readouterr().out)["versions"]
    assert v1["subagent_tokens"] / v1["tokens"] > v2["subagent_tokens"] / v2["tokens"]
    assert v1["tokens_per_build_commit"] > v2["tokens_per_build_commit"]


def test_report_has_version_section(tmp_path):
    out = tmp_path / "r.html"
    assert main(["report", "--demo", "--out", str(out)]) == 0
    html = out.read_text(encoding="utf-8")
    assert "방법론 버전 비교" in html and "v2 직접 작게" in html
    assert main(["report", "--demo", "--no-versions", "--out", str(out)]) == 0
    assert "방법론 버전 비교" not in out.read_text(encoding="utf-8")
