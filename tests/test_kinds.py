"""커밋 종류 규칙: 기본 종류에 더하고 바꾸고, 표·버전 비교가 종류 수에 맞춰 늘어나는지."""

import json

from ccusage_lens.cli import main
from ccusage_lens.gitlog import Commit, kind_of
from ccusage_lens.kinds import load_kinds
from ccusage_lens.outcome import join, kind_keys


def test_add_new_kind_goes_before_other(capsys):
    assert main(["kind", "add", "review", "--match", r"\[(검토|리뷰)", "--label", "검토"]) == 0
    assert [k.name for k in load_kinds()][-2:] == ["review", "other"]
    assert kind_of("[검토] x") == kind_of("[리뷰] y") == "review"
    assert kind_of("[T3] x") == "build"  # 기본 종류는 그대로


def test_override_and_remove_builtin(capsys):
    main(["kind", "add", "build", "--match", r"\d+단계", "--label", "단계"])
    assert kind_of("1단계: x") == "build" and kind_of("[T3] x") == "other"
    assert main(["kind", "remove", "build"]) == 0  # 기본 규칙으로 돌아감
    assert kind_of("[T3] x") == "build"
    assert main(["kind", "remove", "cleanup"]) == 2  # 기본 종류는 지우지 않음


def test_bad_regex_and_other_rejected():
    assert main(["kind", "add", "x", "--match", "["]) == 2
    assert main(["kind", "add", "other", "--match", "x"]) == 2


def test_join_has_column_for_each_kind():
    main(["kind", "add", "review", "--match", r"\[검토"])
    main(["kind", "add", "ops", "--match", r"\[배포"])
    from datetime import datetime

    when = datetime(2026, 11, 24, 12).astimezone()
    commits = [Commit(when, "review", 1, 0), Commit(when, "ops", 2, 0), Commit(when, "gone", 1, 1)]
    rows, total = join([], commits, "day")
    # 규칙에 없는 종류(규칙을 지운 뒤 남은 것)도 칸이 생기고, other는 맨 끝
    assert kind_keys(total) == ["revert", "build", "cleanup", "docs", "design", "fix", "review", "ops", "gone",
                                "other"]
    assert total["review"] == total["ops"] == total["gone"] == 1


def test_commits_table_and_report_follow_new_kind(tmp_path, capsys):
    main(["kind", "add", "review", "--match", r"\[검토", "--label", "검토"])
    capsys.readouterr()
    main(["kind", "list"])
    assert "review\t검토" in capsys.readouterr().out
    assert main(["commits", "--demo", "--json"]) == 0
    assert "review" in json.loads(capsys.readouterr().out)["total"]
    out = tmp_path / "r.html"
    assert main(["report", "--demo", "--out", str(out)]) == 0
    assert "검토" in out.read_text(encoding="utf-8")
