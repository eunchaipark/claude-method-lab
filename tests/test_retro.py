"""버전 회고: 성공 기준 읽기, 처방 규칙, 초안, --adopt, --polish, 명령줄과 웹."""

import json
from datetime import date
from pathlib import Path

import pytest

from ccusage_lens import retro
from ccusage_lens.cli import main
from ccusage_lens.feedback import Feedback
from ccusage_lens.reader import Record, ScanResult
from ccusage_lens.structure import breakdown
from ccusage_lens.versions import Version, load_versions, save_versions, summarize

DOCS = Path(__file__).resolve().parents[1] / "docs" / "methods"


def rec(agent, total, session="s1", day="2026-11-20", cache_read=None):
    cr = total if cache_read is None else cache_read
    return Record(project="p", session=session, day=day, agent=agent, tokens=(0, 0, total - cr, cr))


def one(v, records, spawns=None):
    res = ScanResult(records=records, spawns=spawns or {})
    return summarize(v, res, None), breakdown(v.name, res)


V2 = Version("v2 경량화", "2026-11-19", "2026-11-19", note="검토 하나")
V3 = Version("v3 세션 하나", "2026-11-20", "2026-11-20", note="세션 하나가 직접")


def v3_retro(docs=None, feedback=(), remedies=None):
    # v2: 레인·검토가 큼. v3: 오래 쓴 총괄 세션(s1)이 70%, 단계 세션 둘(s2·s3) 15%씩.
    prow, pbd = one(V2, [rec("main", 300, "a", "2026-11-19"), rec("lane-x", 500, "a", "2026-11-19"),
                         rec("task-reviewer", 200, "a", "2026-11-19")])
    row, bd = one(V3, [rec("main", 700, "s1"), rec("main", 150, "s2"), rec("main", 150, "s3")])
    return retro.build(V3, V2, row, bd, prow, pbd, list(feedback), docs, remedies)


def test_parse_target():
    assert retro.parse_target("v3 92.5% → **30% 이하**") == ("<=", pytest.approx(0.30))
    assert retro.parse_target("v3 0.79억보다 낮게") == ("<", pytest.approx(0.79e8))
    assert retro.parse_target("v3 1,760만보다 낮게") == ("<", pytest.approx(1760e4))
    assert retro.parse_target("v3보다 낮게") == ("<", None)  # 앞 버전 값과 견줌
    assert retro.parse_target("50% 이상") == (">=", pytest.approx(0.5))
    assert retro.parse_target("좋아질 것") is None


def test_read_criteria_from_v4_doc():
    rows = retro.read_criteria(DOCS / "v4.md")
    assert [r["name"] for r in rows] == [
        "정확성: 다시 손댄 비율", "정확성: 첫 push 초록 비율", "속도: 요청 하나 걸린 시간",
        "토큰: 만들기 커밋 1개당 토큰", "토큰: 총괄 세션 몫", "토큰: 하루 토큰",
    ]
    # 세 축 이름 앞붙이를 달아도 줄마다 제 지표로 (속도·정확성은 세 축 재기, 총괄은 다른 세션을 띄운 세션 몫)
    metrics = [retro._criterion_metric(r["name"], list(retro.DEFAULT_CRITERIA)) for r in rows]
    assert metrics == ["rework_ratio", "first_push_green", "request_minutes_median", "tokens_per_build_commit",
                       "lead_share", "tokens_per_day"]
    # 목표 칸도 모두 규칙으로 읽힌다
    assert [retro.parse_target(r["target"]) for r in rows][:3] == [
        ("<=", pytest.approx(0.10)), (">=", pytest.approx(0.90)), ("<=", pytest.approx(14))]
    assert retro.read_criteria(DOCS / "v3.md") == []  # v3에는 표가 없다
    assert retro.read_criteria(DOCS / "nope.md") == []


def test_v3_lead_share_gives_lead_rotate_first():
    r = v3_retro()
    assert r["hot"][0]["id"] == "lead" and r["hot"][0]["share"] == pytest.approx(0.7)
    first = r["candidates"][0]
    assert first["n"] == 1 and first["rule"] == "lead_rotate" and first["title"] == "총괄도 교대"
    assert first["evidence"]["value"] == pytest.approx(0.7)
    assert r["next_name"] == "v4 총괄도 교대"
    assert len(r["candidates"]) <= 3
    lead = next(n for n in r["nodes"] if n["id"] == "lead")
    assert lead["before"] == pytest.approx(0.3) and lead["delta"] == pytest.approx(0.4)
    review = next(n for n in r["nodes"] if n["id"] == "review")
    assert review["share"] == 0 and review["delta"] == pytest.approx(-0.2)
    assert r["numbers"]["tokens"]["change"] == pytest.approx(0.0)
    assert "총괄도 교대" in r["headline"]
    assert r["criteria"]["rows"] == [] and r["criteria"]["source"] is None


def test_criteria_judged_against_numbers(tmp_path):
    (tmp_path / "v3.md").write_text(
        "# v3\n\n## 성공 기준과 근거\n| 기준 | 목표 | 근거 |\n|---|---|---|\n"
        "| 총괄 세션 몫 | v2 30% → **50% 이하** | 이유 |\n| 하루 토큰 | v2보다 낮게 | 이유 |\n"
        "| 기분 | 좋게 | 이유 |\n\n## 다음\n| 기준 | x |\n|---|---|\n| 총괄 | 1% 이하 |\n",
        encoding="utf-8")
    r = v3_retro(docs=tmp_path)
    rows = {c["name"]: c for c in r["criteria"]["rows"]}
    assert list(rows) == ["총괄 세션 몫", "하루 토큰", "기분"]  # 다른 절의 표는 읽지 않는다
    assert rows["총괄 세션 몫"]["met"] is False and rows["총괄 세션 몫"]["value_shown"] == "70.0%"
    assert rows["하루 토큰"]["met"] is False  # 1000 == 1000, 낮지 않음
    assert rows["하루 토큰"]["note"] == "앞 버전 값과 견줌"
    assert rows["기분"]["met"] is None and "지표를 모른다" in rows["기분"]["note"]
    assert r["criteria"]["judged"] == 2 and r["criteria"]["met"] == 0
    assert r["criteria"]["source"] == "docs/methods/v3.md"


def test_remedies_file_overrides(lens_home):
    lens_home.mkdir(parents=True)
    (lens_home / "remedies.json").write_text(json.dumps({"remedies": [
        {"name": "lead_rotate", "metric": "node.lead.share", "op": ">", "value": 0.5, "title": "x", "do": "x",
         "why": "x", "enabled": False},
        {"name": "step_big", "metric": "node.step.share", "op": ">", "value": 0.2, "title": "단계 나누기",
         "do": "단계를 둘로", "why": "단계 세션 {pct}"},
    ]}), encoding="utf-8")
    r = v3_retro()
    rules = [c["rule"] for c in r["candidates"]]
    assert "lead_rotate" not in rules and "step_big" in rules
    assert next(c for c in r["candidates"] if c["rule"] == "step_big")["why"] == "단계 세션 30.0%"


def test_markdown_draft_shape():
    fb = [Feedback("f1", "총괄이 너무 오래 살았다", "user", ["총괄"], "v3 세션 하나", created="2026-11-20 21:00"),
          Feedback("f2", "다른 버전 글", "user", [], "v2 경량화", created="2026-11-19 21:00"),
          Feedback("f3", "버전 없이 그날 적은 글", "claude", [], None, created="2026-11-20 22:00")]
    r = v3_retro(feedback=fb)
    md = retro.markdown(r)
    for part in ("# v3 세션 하나 — 회고 초안", "## 무엇이었나", "## 구조 그림", "```mermaid", "flowchart TD",
                 ":::hot", "classDef hot fill:#fee2e2", "## 숫자 (v2 대비)", "## 성공 기준", "기준 없음",
                 "## 개선 후보", "1. **총괄도 교대**", "--adopt 1", "## 피드백", "총괄이 너무 오래 살았다",
                 "버전 없이 그날 적은 글"):
        assert part in md, part
    assert "다른 버전 글" not in md
    assert 'lead["총괄 세션 · 오래 씀<br/>문맥 50만까지 쌓임<br/>70.0% · 700"]:::hot' in md
    assert "_diagram" not in retro.public(r)


def test_pick_version_and_previous():
    vs = [Version("v1 a", "2026-11-01"), Version("v10 b", "2026-11-10"), Version("v2 c", "2026-11-05")]
    assert retro.pick_version("v1", vs).name == "v1 a"
    assert retro.pick_version("v10", vs).name == "v10 b"
    assert retro.pick_version("v3", vs) is None
    assert retro.previous_of(vs[1], vs).name == "v2 c"
    assert retro.previous_of(vs[0], vs) is None


NEXT_MD = "# NEXT\n\n방법론 **v3 세션 하나**(11-28부터, [x](x)): 세션 하나가 직접 한다.\n\n## 지금\n- a\n"


def test_adopt_plan_changes_rule_line():
    r = v3_retro()
    plan = retro.adopt_plan(r, 1, [V2, V3], NEXT_MD, date(2026, 11, 21))
    assert plan["new_version"]["name"] == "v4 총괄도 교대" and plan["new_version"]["since"] == "2026-11-21"
    assert plan["close_current"] is None  # v3는 이미 11-20에 끝남
    nm = plan["next_md"]
    assert nm["before"].startswith("방법론 **v3 세션 하나**")
    assert nm["after"].startswith("방법론 **v4 총괄도 교대**(11-21부터, [docs/methods/v4.md]")
    assert "나머지는 v3와 같다 — 세션 하나가 직접 한다." in nm["after"]
    assert nm["text"].count("방법론 **") == 1 and nm["text"].endswith("## 지금\n- a\n")
    with pytest.raises(ValueError):
        retro.adopt_plan(r, 9, [V2, V3], NEXT_MD, date(2026, 11, 21))
    with pytest.raises(ValueError, match="already recorded"):
        retro.adopt_plan(r, 1, [V2, V3, Version("v4 다른 것", "2026-11-25")], NEXT_MD, date(2026, 11, 26))


def test_adopt_closes_open_version_same_day():
    open_v3 = Version("v3 세션 하나", "2026-11-20", None)
    r = v3_retro()
    r["version"]["until"] = None
    plan = retro.adopt_plan(r, 1, [V2, open_v3], None, date(2026, 11, 20))
    assert plan["new_version"]["since"] == "2026-11-21"
    assert plan["close_current"] == {"name": "v3 세션 하나", "until": "2026-11-20"}
    assert plan["next_md"] is None


def test_polish_sends_numbers_only():
    fb = [Feedback("f1", "비밀 글 C:\\Users\\me", "user", [], "v3 세션 하나", created="2026-11-20 21:00")]
    r = v3_retro(feedback=fb)
    seen = {}

    def fake(prompt, stdin):
        seen["prompt"], seen["stdin"] = prompt, stdin
        return "다듬은 글"

    assert retro.polish(r, runner=fake) == "다듬은 글"
    assert "비밀 글" not in seen["stdin"] and "Users" not in seen["stdin"]
    assert json.loads(seen["stdin"])["candidates"][0]["title"] == "총괄도 교대"
    assert "## 다듬은 글" in retro.markdown(r, "다듬은 글")

    def broken(prompt, stdin):
        raise RuntimeError("no")

    assert retro.polish(r, runner=broken) is None


def test_cli_retro_demo(capsys, tmp_path):
    assert main(["retro", "v2", "--demo", "--json"]) == 0
    body = json.loads(capsys.readouterr().out)
    assert body["version"]["name"] == "v2 직접 작게" and body["previous"]["name"] == "v1 검토 많이"
    assert body["feedback"][0]["id"] == "f2"
    assert main(["retro", "v2", "--demo"]) == 0
    assert "```mermaid" in capsys.readouterr().out
    out = tmp_path / "v2.md"
    out.write_text("손으로 쓴 문서", encoding="utf-8")
    assert main(["retro", "v2", "--demo", "--out", str(out)]) == 2  # 있는 문서는 덮어쓰지 않는다
    assert out.read_text(encoding="utf-8") == "손으로 쓴 문서"
    assert main(["retro", "v9", "--demo"]) == 2


def test_cli_adopt_dry_run_then_yes(capsys, tmp_path, monkeypatch):
    import ccusage_lens.cli as cli
    from ccusage_lens import demo

    # 기록 폴더를 읽지 않게: scan 대신 데모 기록
    monkeypatch.setattr(cli, "scan", lambda root, since=None, until=None, project=None:
                        demo.demo_result(since, until, project))
    save_versions([Version("v1 검토 많이", "2026-11-16", "2026-11-19"),
                   Version("v2 직접 작게", "2026-11-20", None, note="세션 하나")])
    # 데모 숫자에 늘 걸리는 규칙 하나 (데모 기록에는 세션을 띄운 총괄이 없어 기본 규칙이 안 걸릴 수 있다)
    retro.remedies_path().parent.mkdir(parents=True, exist_ok=True)
    retro.remedies_path().write_text(json.dumps({"remedies": [
        {"name": "always", "metric": "tokens", "op": ">", "value": 0, "title": "시험 규칙", "do": "시험", "why": "x"}]}),
        encoding="utf-8")
    nxt = tmp_path / "NEXT.md"
    nxt.write_text("방법론 **v2 직접 작게**(11-20부터): 세션 하나.\n", encoding="utf-8")
    assert main(["retro", "v2", "--root", str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["candidates"], "demo numbers should match a remedy"
    assert main(["retro", "v2", "--root", str(tmp_path), "--adopt", "1", "--next", str(nxt)]) == 0
    shown = capsys.readouterr().out
    assert "- 전: 방법론 **v2 직접 작게**" in shown and "--yes" in shown
    assert len(load_versions()) == 2 and nxt.read_text(encoding="utf-8").startswith("방법론 **v2")
    assert main(["retro", "v2", "--root", str(tmp_path), "--adopt", "1", "--next", str(nxt), "--yes"]) == 0
    names = [v.name for v in load_versions()]
    assert names[-1].startswith("v3 ") and len(names) == 3
    assert next(v for v in load_versions() if v.name == "v2 직접 작게").until is not None
    assert nxt.read_text(encoding="utf-8").startswith("방법론 **v3 ")


def test_web_retro_demo():
    pytest.importorskip("fastapi")
    from ccusage_lens.web import create_app
    from tests.test_web import call

    app = create_app(demo=True)
    status, body = call(app, "GET", "/api/versions/v2 직접 작게/retro")
    assert status == 200
    assert body["version"]["key"] == "v2" and body["criteria"]["rows"] == []  # 데모는 문서를 읽지 않는다
    assert body["markdown"].startswith("# v2 직접 작게 — 회고 초안")
    assert "_diagram" not in body
    assert call(app, "GET", "/api/versions/nope/retro")[0] == 404


def test_long_sessions_count_every_lead():
    # v3처럼 총괄이 둘(45%·25%, 둘 다 다른 세션을 띄움)이면 가장 큰 칸(45%)만이 아니라 둘을 합쳐(70%) 본다
    row, bd = one(V3, [rec("main", 450, "s1"), rec("main", 250, "s2"), rec("main", 150, "s3"),
                       rec("main", 150, "s4")], spawns={"s1": 3, "s2": 1})
    assert retro.long_sessions(bd) == (pytest.approx(0.7), 2)
    r = retro.build(V3, None, row, bd, None, None, [], None)
    assert r["candidates"][0]["rule"] == "lead_rotate"
    assert r["candidates"][0]["evidence"]["value"] == pytest.approx(0.7)
    # 그림이 세션을 나누지 않는 버전(v2)은 총괄 칸 하나를 한 세션으로
    _, bd2 = one(V2, [rec("main", 300, "a", "2026-11-19"), rec("lane-x", 700, "a", "2026-11-19")])
    assert retro.long_sessions(bd2) == (pytest.approx(0.3), 1)
