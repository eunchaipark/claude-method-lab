"""피드백 기록과 자동 분석(규칙). 저장은 conftest의 빈 임시 폴더."""

import json

from ccusage_lens.analyze import Rule, metrics, run_rules, save_user_rules
from ccusage_lens.cli import main
from ccusage_lens.demo import demo_commits, demo_result


def test_feedback_add_list_remove(capsys):
    assert main(["feedback", "add", "읽기가 너무 많다", "--by", "사용자", "--tag", "읽기", "--version", "v1"]) == 0
    assert main(["feedback", "add", "에이전트 시작 비용", "--by", "claude", "--since", "2026-11-20"]) == 0
    assert main(["feedback", "add", "x", "--by", "someone"]) == 2
    capsys.readouterr()
    main(["feedback", "list", "--json"])
    items = json.loads(capsys.readouterr().out)["feedback"]
    assert [(f["id"], f["by"], f["tags"]) for f in items] == [("f1", "user", ["읽기"]), ("f2", "claude", [])]
    main(["feedback", "list", "--version", "v1"])
    out = capsys.readouterr().out
    assert "읽기가 너무 많다" in out and "에이전트 시작" not in out
    assert main(["feedback", "remove", "f1"]) == 0 and main(["feedback", "remove", "f1"]) == 2
    main(["feedback", "add", "다음"])
    assert "saved f3" in capsys.readouterr().out  # 지운 번호를 다시 쓰지 않음


def test_metrics_and_default_rules_on_demo():
    v1 = metrics(demo_result(until=__import__("datetime").date(2026, 11, 19)), demo_commits(),
                 until=__import__("datetime").date(2026, 11, 19))
    assert v1["subagent_runs"] > 0 and v1["start_cost_per_run"] > 0
    assert abs(v1["main_share"] + v1["subagent_share"] - 1) < 1e-9
    rules = {f["rule"] for f in run_rules(v1)}
    assert {"subagent_heavy", "handoff_heavy"} <= rules and "main_heavy" not in rules


def test_user_rule_adds_and_overrides():
    save_user_rules([
        Rule("main_heavy", "main_share", ">", 0.99, "총괄", "x"),  # 기준을 바꿔 꺼지게
        Rule("output_low", "output_share", "<", 0.5, "출력", "출력은 {pct}뿐"),
        Rule("off", "tokens", ">", 0, "t", "y", enabled=False),
    ])
    found = {f["rule"]: f for f in run_rules({"main_share": 0.8, "output_share": 0.02, "tokens": 10})}
    assert set(found) == {"output_low"} and found["output_low"]["text"] == "출력은 2%뿐"
    assert found["output_low"]["evidence"]["threshold"] == 0.5


def test_bad_message_template_does_not_crash():
    out = run_rules({"tokens": 5}, [Rule("r", "tokens", ">", 1, "t", "값 {missing} {")])
    assert out[0]["text"] == "값 {missing} {"


def test_analyze_save_once_and_report_shows(tmp_path, capsys):
    main(["version", "add", "early", "--until", "2026-11-26"])
    save_user_rules([Rule("always", "tokens", ">", 0, "읽기", "토큰 {num}")])
    from pathlib import Path

    fix = str(Path(__file__).parent / "fixtures" / "projects")
    assert main(["analyze", "--root", fix, "--each-version", "--save", "--json"]) == 0
    assert main(["analyze", "--root", fix, "--each-version", "--save"]) == 0  # 두 번째는 더하지 않음
    capsys.readouterr()
    main(["feedback", "list", "--json"])
    items = json.loads(capsys.readouterr().out)["feedback"]
    assert len(items) == 1 and items[0]["by"] == "claude" and items[0]["version"] == "early"
    assert items[0]["evidence"]["rule"] == "always"
    main(["feedback", "add", "<b>사람 글</b>", "--version", "early"])
    out = tmp_path / "r.html"
    assert main(["report", "--root", fix, "--out", str(out)]) == 0
    html = out.read_text(encoding="utf-8")
    assert 'id="feedback"' in html and "&lt;b&gt;사람 글&lt;/b&gt;" in html and "<b>사람" not in html
    assert html.count("토큰 18.9K") == 1  # 저장한 발견과 같은 자동 발견은 한 번만


def test_demo_report_feedback_section(tmp_path):
    out = tmp_path / "r.html"
    main(["report", "--demo", "--out", str(out)])
    html = out.read_text(encoding="utf-8")
    assert "Claude · 자동" in html and "같은 파일을 여러 번 읽었다" in html and 'href="#feedback"' in html
