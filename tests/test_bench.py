"""표준 과제 bench: 가짜 claude 대역으로 run → bench.json 한 줄·결과 표 한 줄. 진짜 claude는 부르지 않는다."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from ccusage_lens import bench
from ccusage_lens.cli import main

REPO = Path(__file__).resolve().parents[1]

# 가짜 claude: 브리프를 표준 입력으로 받고, 답 파일을 만들어 [만들기]·[고침] 두 번 커밋하고,
# 기록 폴더에 응답 한 줄을 남기고, claude -p --output-format json 꼴로 끝낸다.
FAKE = r'''
import json, os, re, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path
if "--version" in sys.argv:
    print("9.9.9 (Claude Code)"); sys.exit(0)
brief = sys.stdin.buffer.read().decode("utf-8")
Path("seen-args.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
mode = os.environ.get("FAKE_MODE", "answer")
if mode == "nologin":
    print(json.dumps({"type": "result", "is_error": True, "num_turns": 1, "result": "Not logged in",
        "usage": {"input_tokens": 0, "output_tokens": 0}, "modelUsage": {}}))
    sys.exit(1)
Path("seen-env.json").write_text(json.dumps(sorted(os.environ)), encoding="utf-8")
if mode == "sleep":
    time.sleep(30)
if mode == "answer":
    assert "kind test" in brief and "일하는 방식" in brief and "{방식}" not in brief
    Path("answer.txt").write_text("ok", encoding="utf-8")
    subprocess.run(["git", "add", "answer.txt"], check=True)
    subprocess.run(["git", "commit", "-q", "-m", "[만들기] answer"], check=True)
    Path("answer.txt").write_text("ok!", encoding="utf-8")
    subprocess.run(["git", "commit", "-q", "-am", "[고침] answer"], check=True)
proj = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / re.sub(r"[^A-Za-z0-9]", "-", os.getcwd())
proj.mkdir(parents=True, exist_ok=True)
now = datetime.now(timezone.utc).isoformat()
u = {"input_tokens": 5, "output_tokens": 50, "cache_creation_input_tokens": 500, "cache_read_input_tokens": 5000}
(proj / "s.jsonl").write_text(json.dumps({"type": "assistant", "sessionId": "s", "timestamp": now,
    "message": {"id": "m1", "role": "assistant", "content": [], "usage": u}}) + "\n", encoding="utf-8")
print(json.dumps({"type": "result", "num_turns": 3, "usage": u, "total_cost_usd": 0.01,
    "modelUsage": {"claude-fake": {"inputTokens": 5, "outputTokens": 50, "cacheReadInputTokens": 5000,
                                   "cacheCreationInputTokens": 600}}}))
'''

ACCEPT = '''
from pathlib import Path
def test_answer():
    assert Path("answer.txt").is_file()
'''


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """작은 본 저장소(진짜 bench.md + 가짜 숨긴 시험, 태그 bench-base-1 뒤에 커밋 하나 더)와 가짜 claude."""
    src = tmp_path / "src"
    (src / "docs" / "methods").mkdir(parents=True)
    (src / "docs" / "methods" / "bench.md").write_text(
        (REPO / "docs" / "methods" / "bench.md").read_text(encoding="utf-8"), encoding="utf-8")
    (src / "tests").mkdir()
    (src / "tests" / "test_ok.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    for k, v in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                 "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}.items():
        monkeypatch.setenv(k, v)
    git("init", "-q", "-b", "main", cwd=src)
    git("add", ".", cwd=src)
    git("commit", "-q", "-m", "start", cwd=src)
    git("tag", "bench-base-1", cwd=src)
    (src / "bench" / "accept").mkdir(parents=True)
    for t in ("b1", "b2", "b3"):
        (src / "bench" / "accept" / f"test_{t}.py").write_text(ACCEPT, encoding="utf-8")
    git("add", ".", cwd=src)
    git("commit", "-q", "-m", "after base (has hidden tests)", cwd=src)
    fake = tmp_path / "fake_claude.py"
    fake.write_text(FAKE, encoding="utf-8")
    monkeypatch.setenv("CCUSAGE_LENS_CLAUDE", json.dumps([sys.executable, str(fake)]))
    monkeypatch.setenv("CCUSAGE_LENS_BENCH_PYTEST", json.dumps([sys.executable, "-m", "pytest"]))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config"))
    monkeypatch.delenv("FAKE_MODE", raising=False)
    where = tmp_path / "cml-bench"
    return src, where


def test_run_with_fake_claude(setup, capsys):
    src, where = setup
    assert main(["bench", "run", "--version", "v4", "--task", "b1", "--repo", str(src), "--dir", str(where),
                 "--model", "claude-fake"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert out[-1].startswith("| ") and "| v4 | B1 | 1 |" in out[-1] and "통과 1/1" in out[-1]
    assert str(where) not in "\n".join(out)  # 경로는 찍지 않는다

    runs = json.loads(bench.bench_path().read_text(encoding="utf-8"))["runs"]
    assert len(runs) == 1
    r = runs[0]
    assert (r["version"], r["task"], r["n"], r["name"]) == ("v4", "b1", 1, "v4-b1-1")
    assert r["accepted"] and r["full_green"] and not r["timed_out"]
    assert (r["accept_passed"], r["accept_total"]) == (1, 1)
    assert (r["commits"], r["fix_commits"]) == (2, 1)
    assert r["tokens_from"] == "records" and r["tokens"] == 5555 and r["first_context"] == 5505
    assert r["tokens_json"] == 5655 and r["turns"] == 3 and r["subagent_share"] == 0.0
    assert r["model"] == "claude-fake" and r["cc_version"] == "9.9.9"
    assert r["added_lines"] == 1 and r["minutes"] >= 0
    assert not any(str(where) in str(v) or str(src) in str(v) for v in r.values())  # 경로를 적지 않음

    dest = where / "v4-b1-1"
    seen = json.loads((dest / "seen-args.json").read_text(encoding="utf-8"))
    assert seen[:1] == ["-p"] and bench.ALLOWED_TOOLS in seen and "acceptEdits" in seen
    assert seen[seen.index("--model") + 1] == "claude-fake"
    # 복제 폴더엔 bench 브랜치 하나, 원격 없음, 시작 태그 뒤 커밋(숨긴 시험이 든 것)은 아예 없음
    assert git("branch", "--format=%(refname:short)", cwd=dest) == "bench/v4/b1"
    assert git("remote", cwd=dest) == ""
    after = git("rev-parse", "main", cwd=src)
    assert subprocess.run(["git", "cat-file", "-e", after], cwd=dest, capture_output=True).returncode != 0

    capsys.readouterr()
    assert main(["bench", "show", "--md"]) == 0
    rows = capsys.readouterr().out.strip().splitlines()
    assert len(rows) == 1 and "| v4 | B1 | 1 |" in rows[0]
    assert main(["bench", "show"]) == 0
    assert "v4-b1-1" in capsys.readouterr().out


def test_noop_session_fails_acceptance_and_numbers_next(setup, monkeypatch):
    src, where = setup
    monkeypatch.setenv("FAKE_MODE", "noop")
    assert main(["bench", "run", "--version", "v4", "--task", "b1", "--repo", str(src), "--dir", str(where),
                 "--clean"]) == 0
    r = bench.load_runs()[0]
    assert not r["accepted"] and r["commits"] == 0 and r["full_green"]
    assert not (where / "v4-b1-1").exists()  # --clean
    assert main(["bench", "run", "--version", "v4", "--task", "b1", "--repo", str(src), "--dir", str(where)]) == 0
    assert [x["n"] for x in bench.load_runs()] == [1, 2]


def test_timeout_counts_as_cap_and_failure(setup, monkeypatch):
    src, where = setup
    monkeypatch.setenv("FAKE_MODE", "sleep")
    assert main(["bench", "run", "--version", "v4", "--task", "b2", "--repo", str(src), "--dir", str(where),
                 "--cap", "0.1"]) == 0
    r = bench.load_runs()[0]
    assert r["timed_out"] and r["minutes"] == 0.1 and not r["accepted"]


def test_refuses_unknown_version_and_mixing_folder(setup, tmp_path, capsys):
    src, where = setup
    assert main(["bench", "run", "--version", "v9", "--task", "b1", "--repo", str(src), "--dir", str(where)]) == 2
    bad = tmp_path / "claude-method-lab-bench"
    assert main(["bench", "run", "--version", "v4", "--task", "b1", "--repo", str(src), "--dir", str(bad)]) == 2
    assert not bad.exists() and bench.load_runs() == []


def test_briefs_from_real_bench_md():
    md = (REPO / "docs" / "methods" / "bench.md").read_text(encoding="utf-8")
    b = bench.parse_briefs(md)
    assert {"v4", "v1"} <= set(b["methods"])
    assert "kind test" in b["tasks"]["b1"] and "--by hour" in b["tasks"]["b2"]
    assert "feedback export" in b["tasks"]["b3"] and "/api/feedback.csv" in b["tasks"]["b3"]
    full = bench.brief_for(md, "v4", "b3")
    assert "{방식}" not in full and b["methods"]["v4"] in full and full.startswith("이 폴더는")
    assert "하위 에이전트(`Agent`)에게" in bench.brief_for(md, "v1", "b1")


def test_hidden_tests_exist_and_are_not_collected():
    for t in bench.TASKS:
        p = REPO / "bench" / "accept" / f"test_{t}.py"
        compile(p.read_text(encoding="utf-8"), str(p), "exec")
    # 본 저장소의 pytest는 tests/만 줍는다 — 숨긴 시험은 main에서 빨강이라 줍히면 안 된다
    assert 'testpaths = ["tests"]' in (REPO / "pyproject.toml").read_text(encoding="utf-8")


def _run(v, t, n, minutes, tokens, ok=True):
    return {"version": v, "task": t, "n": n, "minutes": minutes, "tokens": tokens, "accepted": ok, "fix_commits": 0}


def test_summary_geomean_third_run_and_median():
    runs = [
        _run("v1", "b1", 1, 10, 100), _run("v1", "b2", 1, 10, 100), _run("v1", "b3", 1, 20, 400),
        _run("v4", "b1", 1, 5, 100), _run("v4", "b1", 2, 5, 100),
        _run("v4", "b2", 1, 10, 50), _run("v4", "b2", 2, 10, 100, ok=False),  # 토큰 두 배 차이 → 세 번째
        _run("v4", "b3", 1, 40, 400), _run("v4", "b3", 2, 10, 400), _run("v4", "b3", 3, 20, 400),  # 가운데 20
    ]
    s = bench.summarize(runs)
    v1, v4 = s["versions"]
    assert v1["vs"] is None and v4["vs"]["version"] == "v1"
    assert v4["tasks"]["b2"]["needs_third"] and not v4["tasks"]["b1"]["needs_third"]
    assert v4["tasks"]["b3"]["minutes"] == 20 and v4["tasks"]["b2"]["tokens"] == 75
    # 걸린 분: (0.5 · 1 · 1)^(1/3)
    assert abs(v4["vs"]["minutes"] - 0.5 ** (1 / 3)) < 1e-9
    assert abs(v4["vs"]["tokens"] - 0.75 ** (1 / 3)) < 1e-9
    assert v4["accepted"] == 6 and v4["vs"]["accepted"] == 3
    assert "같음" in bench._word(1.1) and "줄어듦" in bench._word(0.5)


def test_not_logged_in_records_nothing(setup, monkeypatch, capsys):
    src, where = setup
    monkeypatch.setenv("FAKE_MODE", "nologin")
    assert main(["bench", "run", "--version", "v4", "--task", "b1", "--repo", str(src), "--dir", str(where)]) == 2
    assert "Not logged in" in capsys.readouterr().err
    assert bench.load_runs() == [] and not (where / "v4-b1-1").exists()  # 다음 돌림도 1번부터


def test_child_does_not_inherit_host_session_env(setup, monkeypatch):
    src, where = setup
    monkeypatch.setenv("CLAUDE_EFFORT", "xhigh")
    monkeypatch.setenv("CLAUDE_CODE_CHILD_SESSION", "1")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "test-token")
    assert main(["bench", "run", "--version", "v4", "--task", "b1", "--repo", str(src), "--dir", str(where)]) == 0
    seen = json.loads((where / "v4-b1-1" / "seen-env.json").read_text(encoding="utf-8"))
    assert "CLAUDE_EFFORT" not in seen and "CLAUDE_CODE_CHILD_SESSION" not in seen
    assert "CLAUDE_CODE_OAUTH_TOKEN" in seen and "CLAUDE_CONFIG_DIR" in seen
