"""세 축 재기: 사람 메시지·세션 띄우기 셈, 다시 손댄 비율, Actions 초록, 판정 넷, 총괄 = 띄운 세션."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from ccusage_lens import actions, axes, retro
from ccusage_lens.cli import main
from ccusage_lens.gitlog import Commit, kind_of, parse_log
from ccusage_lens.reader import HumanMsg, Record, ScanResult, scan
from ccusage_lens.structure import breakdown
from ccusage_lens.versions import Version, summarize

HUMANS = Path(__file__).parent / "fixtures" / "humans"
T0 = datetime(2026, 11, 20, 9, 0).astimezone()


def test_scan_counts_humans_and_spawns_without_text():
    res = scan(HUMANS)
    # 사람 1 + 꼬리표 1 + (system-reminder 덩이 + 사람 글) 1. tool_result·isMeta·곁가지·빈 글은 빼고
    assert [h.tagged for h in res.humans] == [False, True, False]
    assert {h.session for h in res.humans} == {"sess-h"}
    assert all(not hasattr(h, "text") for h in res.humans)  # 글은 남기지 않는다
    # start_session 1 + hand_off_to_session 1 (같은 응답이 두 줄로 적혀도 한 번), Bash는 세지 않음
    assert res.spawns == {"sess-h": 2}
    assert len(res.records) == 3


def test_scan_humans_follow_time_bounds():
    res = scan(HUMANS, since=datetime.fromisoformat("2026-11-20T00:03:00+00:00").astimezone())
    assert [h.tagged for h in res.humans] == [True, False]
    assert res.spawns == {"sess-h": 2}  # 띄운 횟수는 세션의 성질이라 기간과 상관없이


def test_axis_metrics_from_fixture():
    res = scan(HUMANS)
    m = axes.metrics(res, None, None, None, None)
    assert m["request_minutes_median"] == 40.0  # 첫 사람 메시지 00:00 → 마지막 응답 00:40 (커밋 없음)
    assert m["followups_per_request"] == 1.0  # 꼬리표 없는 사람 메시지 2개 − 1
    assert m["active_hours"] == pytest.approx(39 / 60, abs=0.01)  # 9분 + 30분 (30분 이하 틈만)
    assert m["avg_context_per_turn"] == 1100  # (input 100 + cache_read 1000) ÷ 응답
    assert m["lead_share"] == 1.0  # 세션 하나가 띄웠다
    assert m["rework_ratio"] is None and m["first_push_green"] is None  # 커밋 없음


def test_kinds_fix_and_revert():
    assert kind_of("[고침] 경계 시각") == "fix"
    assert kind_of('Revert "[만들기] x"') == "revert"
    assert kind_of("[정리] 되돌림: 앞 커밋") == kind_of("[되돌림] x") == "revert"
    assert kind_of("[만들기] 커밋 종류 고침·되돌림") == "build"  # 설명 속 낱말은 세지 않음
    assert kind_of("[만들기] x") == "build"


def c(minutes, kind, sha="", merge=False, rejected=False):
    return Commit(when=T0 + timedelta(minutes=minutes), kind=kind, added=1, deleted=0, sha=sha, merge=merge,
                  rejected=rejected)


def test_rework_ratio_and_review_pass_from_commits():
    recs = [Record("p", "s1", "2026-11-20", "main", (1, 1, 1, 1), ts=T0)]
    res = ScanResult(records=recs, humans=[HumanMsg("s1", T0, False)])
    commits = [c(1, "build"), c(2, "build"), c(3, "build"), c(4, "build"), c(5, "fix"), c(6, "revert"),
               c(7, "docs", merge=True), c(8, "build", merge=True, rejected=True)]
    m = axes.metrics(res, commits, None, None, None)
    assert m["rework_ratio"] == pytest.approx(2 / 5)
    assert m["review_first_pass"] == pytest.approx(1 / 2)
    assert m["request_minutes_median"] == 8.0  # 마지막 커밋(8분)까지 — 세션에 붙은 커밋
    assert m["turns_per_build_commit"] == pytest.approx(0.2)


def test_parse_log_reads_sha_and_review_marks():
    text = ("\x1e2026-11-24T12:00:00+00:00\x1fabc123\x1f[T3 반려1] 병합\n\n1\t0\ta\n"
            "\x1e2026-11-24T13:00:00+00:00\x1fdef456\x1f[총괄] T4 병합\n")
    a, b = parse_log(text)
    assert (a.sha, a.merge, a.rejected) == ("abc123", True, True)
    assert (b.sha, b.merge, b.rejected) == ("def456", True, False)


RUNS = {"total_count": 4, "workflow_runs": [
    {"head_sha": "a1", "run_attempt": 1, "conclusion": "success"},
    {"head_sha": "a2", "run_attempt": 1, "conclusion": "failure"},
    {"head_sha": "a2", "run_attempt": 2, "conclusion": "success"},  # 다시 돌린 것은 보지 않는다
    {"head_sha": "a3", "run_attempt": 1, "conclusion": None},  # 아직 도는 중
]}


def test_actions_conclusions_and_first_push_green(monkeypatch, tmp_path):
    assert actions.conclusions(RUNS["workflow_runs"]) == {"a1": "success", "a2": "failure"}
    monkeypatch.setattr(actions, "repo_slug", lambda repo: "o/r")
    calls = []

    def get(url):
        calls.append(url)
        assert "api.github.com/repos/o/r/actions/runs?event=push" in url
        return RUNS

    runs = actions.load(tmp_path, get=get, now=1000.0)
    assert runs == {"a1": "success", "a2": "failure"}
    assert actions.load(tmp_path, get=get, now=2000.0) == runs and len(calls) == 1  # 1시간 캐시
    assert actions.load(tmp_path, network=False, now=99999.0) == runs  # 네트워크 없이 캐시만
    # 커밋 셋 가운데 Actions가 있는 둘: 하나 초록
    res = ScanResult(records=[Record("p", "s1", "2026-11-20", "main", (1, 0, 0, 0), ts=T0)])
    m = axes.metrics(res, [c(1, "build", "a1"), c(2, "build", "a2"), c(3, "build", "zz")], runs, None, None)
    assert m["first_push_green"] == pytest.approx(0.5) and m["actions_runs"] == 2


def test_actions_unreachable_gives_none(monkeypatch, tmp_path):
    monkeypatch.setattr(actions, "repo_slug", lambda repo: "o/r")
    assert actions.load(tmp_path) is None  # 시험에서는 네트워크가 막혀 있다 (conftest)
    assert actions.load(tmp_path, network=False) is None
    assert actions.load(None) is None


def axis_row(rework, minutes, per_build):
    return {"rework_ratio": rework, "request_minutes_median": minutes, "tokens_per_build_commit": per_build}


@pytest.mark.parametrize("now, verdict", [
    (axis_row(0.10, 14, 800), "upgrade"),  # 정확성·속도 같음, 토큰 좋아짐
    (axis_row(0.10, 20, 800), "trade"),  # 속도 나빠짐, 토큰 좋아짐
    (axis_row(0.20, 14, 800), "regress"),  # 정확성 나빠짐이면 다른 축이 좋아도 후퇴
    (axis_row(0.10, 20, 1000), "regress"),  # 좋아진 축 없이 나빠진 축만
])
def test_judge_rules(now, verdict):
    before = axis_row(0.10, 14, 1000)
    rows, v = axes.judge(now, before, build_commits=12, full_days=4)
    assert v["verdict"] == verdict
    assert [r["axis"] for r in rows] == ["accuracy", "speed", "tokens"]


def test_judge_hold_when_sample_small():
    rows, v = axes.judge(axis_row(0.1, 14, 800), axis_row(0.1, 14, 1000), build_commits=5, full_days=0.25)
    assert v["verdict"] == "hold" and "만들기 커밋 5개" in v["why"] and v["lean"] == "upgrade"
    assert axes.judge(axis_row(0.1, 14, 800), None, 20, 5)[1]["verdict"] == "hold"  # 앞 버전 없음
    # ±15% 안은 같음, 앞이 0이면 지금도 0이어야 같음
    assert axes.compare(1.1, 1.0) == "same" and axes.compare(0.0, 0.0) == "same"
    assert axes.compare(0.1, 0.0) == "worse"


def test_lead_is_session_that_spawned_not_biggest():
    v = Version("v4 총괄도 교대", "2026-11-20", "2026-11-20")
    recs = [Record("p", s, "2026-11-20", "main", (0, 0, 0, t), ts=T0) for s, t in
            (("lead", 130), ("step1", 350), ("step2", 250), ("step3", 270))]
    res = ScanResult(records=recs, spawns={"lead": 5, "gone": 3})  # 기간 밖 세션은 세지 않음
    row = summarize(v, res, None)
    assert row["lead_share"] == pytest.approx(0.13)
    bd = breakdown(v.name, res)
    assert [s["key"] for s in bd["nodes"]["lead"]["sessions"]] == ["lead"]
    assert bd["nodes"]["lead"]["share"] == pytest.approx(0.13)
    # 띄운 세션이 없으면 예전처럼 메인 대화가 가장 큰 세션
    assert summarize(v, ScanResult(records=recs), None)["lead_share"] == pytest.approx(0.35)
    m = retro.flat_metrics(row, bd, None, None)
    assert m["lead_share"] == pytest.approx(0.13)


def test_parse_target_minutes_and_shorter():
    assert retro.parse_target("**14분 이하** (기준점)") == ("<=", pytest.approx(14))
    assert retro.parse_target("v3보다 짧게") == ("<", None)
    assert retro.parse_target("20분보다 짧게") == ("<", pytest.approx(20))


def test_db_keeps_humans_and_spawns(tmp_path):
    from ccusage_lens.db import ingest, load_result

    db = tmp_path / "u.db"
    ingest(HUMANS, db)
    again = ingest(HUMANS, db)  # 같은 줄을 두 번 넣지 않는다
    assert again["added"] == 0
    res = load_result(db)
    assert [h.tagged for h in res.humans] == [False, True, False]
    assert res.spawns == {"sess-h": 2}
    assert axes.metrics(res, None, None, None, None)["request_minutes_median"] == 40.0


def test_retro_cli_has_three_axes_section(capsys, tmp_path):
    from ccusage_lens.versions import save_versions

    save_versions([Version("v1 앞", "2026-11-19", "2026-11-19"), Version("v2 뒤", "2026-11-20", None)])
    assert main(["retro", "v2", "--root", str(HUMANS), "--no-network"]) == 0
    out = capsys.readouterr().out
    assert "## 세 축" in out and "**판정: 보류**" in out and "요청 하나 걸린 시간" in out
    assert main(["retro", "v2", "--root", str(HUMANS), "--json", "--no-network"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert [a["axis"] for a in r["axes"]] == ["accuracy", "speed", "tokens"]
    assert r["verdict"]["verdict"] == "hold"
    assert main(["compare", "--root", str(HUMANS), "--no-network"]) == 0
    head = capsys.readouterr().out.splitlines()[0]
    assert "req_min" in head and "rework%" in head and "green%" in head


def test_web_versions_have_axes():
    pytest.importorskip("fastapi")
    from ccusage_lens.web import create_app
    from tests.test_web import call

    status, body = call(create_app(demo=True), "GET", "/api/versions")
    assert status == 200
    first, second = body["versions"]
    assert first["verdict"]["verdict"] == "hold" and "앞 버전" in first["verdict"]["why"]
    assert [a["axis"] for a in second["axes"]] == ["accuracy", "speed", "tokens"]
    assert "request_minutes_median" in second and "lead_share" in second
