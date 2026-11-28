"""--demo: 파일을 읽지 않고 코드 안의 가짜 기록·커밋으로 표·보고서를 만든다."""

import json

from ccusage_lens.cli import main


def test_demo_table_by_agent(capsys):
    assert main(["--demo", "--by", "agent", "--root", "no-such-folder"]) == 0
    out = capsys.readouterr().out
    for name in ("main", "general-purpose", "Explore", "TOTAL"):
        assert name in out


def test_demo_json_is_stable(capsys):
    main(["--demo", "--by", "day", "--json"])
    first = json.loads(capsys.readouterr().out)
    main(["--demo", "--by", "day", "--json"])
    assert json.loads(capsys.readouterr().out) == first
    assert len(first["rows"]) == 7 and first["total"]["total"] > 0


def test_demo_since_until_filters(capsys):
    main(["--demo", "--by", "day", "--json", "--since", "2026-11-18", "--until", "2026-11-19"])
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert [r["key"] for r in rows] == ["2026-11-18", "2026-11-19"]


def test_demo_commits(capsys):
    assert main(["commits", "--demo", "--json"]) == 0
    total = json.loads(capsys.readouterr().out)["total"]
    assert total["commits"] == 55 and total["build"] == 25


def test_demo_report(tmp_path):
    out = tmp_path / "r.html"
    assert main(["report", "--demo", "--out", str(out)]) == 0
    html = out.read_text(encoding="utf-8")
    assert "Results — git commits" in html and "general-purpose" in html
