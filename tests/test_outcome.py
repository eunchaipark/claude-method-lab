"""3단계: 가짜 git 저장소(tmp에 git init)와 가짜 기록으로 커밋 잇기를 시험한다."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from ccusage_lens.cli import main
from ccusage_lens.gitlog import kind_of, parse_log, read_commits
from ccusage_lens.outcome import NO_SESSION, join
from ccusage_lens.reader import scan

FIX = Path(__file__).parent / "fixtures" / "projects"
pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")

# (제목, UTC 시각, 파일, 내용, 가지)
COMMITS = [
    ("[T1] build a\n\nSECRET-BODY commit body", "2026-11-24T12:10:00Z", "a.txt", "x\n" * 10, None),
    ("[총괄] board SECRET-SUBJECT", "2026-11-24T12:20:00Z", "b.txt", "y\n" * 2, None),
    ("[문서] readme", "2026-11-25T12:30:00Z", "a.txt", "x\n" * 7 + "z\n", None),
    ("[설계] spec", "2026-11-26T06:00:00Z", "c.txt", "c\n", None),
    ("plain message", "2026-11-27T12:05:00Z", "d.txt", "d\n" * 4, None),
    ("[T1.2] more", "2026-11-27T12:06:00Z", "e.bin", b"\x00\x01", "side"),
]


def git(repo, *args, date=None):
    env = dict(os.environ)
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        check=True, capture_output=True, env=env,
    )


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    r = tmp_path_factory.mktemp("repo")
    git(r, "init", "-q")
    git(r, "checkout", "-q", "-b", "main")
    for subject, when, name, content, branch in COMMITS:
        if branch:
            git(r, "checkout", "-q", "-b", branch)
        p = r / name
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
        git(r, "add", name)
        git(r, "commit", "-q", "-m", subject, date=when)
        if branch:
            git(r, "checkout", "-q", "main")
    return r


def test_kind_of():
    assert kind_of("[T25] x") == "build"
    assert kind_of("[T32 반려1] x") == "build"
    assert kind_of("[총괄] x") == "cleanup"
    assert kind_of("[문서] x") == kind_of("[기록] x") == "docs"
    assert kind_of("[설계] x") == "design"
    assert kind_of("[Tx] x") == kind_of("plain") == kind_of("1단계: x") == "other"
    assert kind_of("[만들기] x") == "build" and kind_of("[정리] x") == "cleanup"


def test_parse_log_binary_and_garbage():
    text = "\x1e2026-11-24T12:00:00+00:00\x1f[T1] a\n\n3\t1\ta.txt\n-\t-\tb.bin\n\x1enot-a-date\x1fx\n"
    (c,) = parse_log(text)
    assert (c.kind, c.added, c.deleted) == ("build", 3, 1)


def test_read_commits_all_branches(repo):
    commits = read_commits(repo)
    assert len(commits) == 6  # side 가지의 커밋도
    assert sum(c.added for c in commits) == 10 + 2 + 1 + 1 + 4  # 바이너리는 0
    assert sum(c.deleted for c in commits) == 3


def test_join_by_day(repo):
    rows, total = join(scan(FIX).records, read_commits(repo), "day")
    by = {r["key"]: r for r in rows}
    assert by["2026-11-24"]["commits"] == 2 and by["2026-11-24"]["build"] == 1
    assert by["2026-11-24"]["cleanup"] == 1 and by["2026-11-24"]["tokens"] == 16665
    assert by["2026-11-25"]["docs"] == 1
    assert by["2026-11-26"]["design"] == 1
    assert by["2026-11-27"]["other"] == 1 and by["2026-11-27"]["build"] == 1
    assert total["commits"] == 6 and total["build"] == 2
    assert total["tokens"] == 26677
    assert total["tokens_per_build_commit"] == round(26677 / 2)
    assert total["tokens_per_1k_lines"] == round(1000 * 26677 / 21)


def test_join_by_session(repo):
    rows, _ = join(scan(FIX).records, read_commits(repo), "session")
    by = {r["key"]: r for r in rows}
    assert by["sess-a"]["commits"] == 3  # 11-24 두 개 + 11-25 문서
    assert by["sess-b"]["commits"] == 2  # 11-27 두 개
    assert by[NO_SESSION]["commits"] == 1  # 11-26 06:00Z, 앞 응답(11-25 12:00Z)에서 한참 뒤
    assert by[NO_SESSION]["tokens"] == 0


def test_date_filter(repo):
    from datetime import date

    rows, total = join(scan(FIX, since=date(2026, 11, 27)).records, read_commits(repo), "day",
                       since=date(2026, 11, 27))
    assert [r["key"] for r in rows] == ["2026-11-27"] and total["commits"] == 2


def test_cli_json_numbers_only(repo, capsys):
    assert main(["commits", "--root", str(FIX), "--repo", str(repo), "--json"]) == 0
    out = capsys.readouterr().out
    assert "SECRET" not in out and "board" not in out and "a.txt" not in out
    data = json.loads(out)
    assert data["total"]["commits"] == 6


def test_cli_table(repo, capsys):
    assert main(["commits", "--root", str(FIX), "--repo", str(repo), "--by", "session"]) == 0
    out = capsys.readouterr().out
    assert "sess-a" in out and "TOTAL" in out and "SECRET" not in out


def test_cli_needs_repo_when_unknown(capsys):
    assert main(["commits", "--root", str(FIX)]) == 2  # 가짜 기록엔 cwd가 없다
    assert "--repo" in capsys.readouterr().err


def test_cli_bad_repo(tmp_path, monkeypatch):
    # tmp가 다른 git 저장소(예: 홈 폴더) 안에 있어도 위로 찾아 올라가지 않게
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    assert main(["commits", "--root", str(FIX), "--repo", str(tmp_path)]) == 2


def test_repo_guessed_from_cwd(repo, tmp_path, capsys):
    proj = tmp_path / "projects" / "C--x"
    proj.mkdir(parents=True)
    line = {"type": "assistant", "sessionId": "s", "cwd": str(repo), "timestamp": "2026-11-24T12:00:00Z",
            "message": {"id": "m1", "usage": {"output_tokens": 5}}}
    (proj / "s.jsonl").write_text(json.dumps(line), encoding="utf-8")
    assert main(["commits", "--root", str(tmp_path / "projects"), "--json"]) == 0
    out = capsys.readouterr().out
    assert str(repo) not in out.replace("\\\\", "\\")  # 경로는 출력하지 않는다
    assert json.loads(out)["total"]["commits"] == 6


def test_report_results_section(repo, tmp_path):
    out = tmp_path / "r.html"
    assert main(["report", "--root", str(FIX), "--repo", str(repo), "--out", str(out)]) == 0
    html = out.read_text(encoding="utf-8")
    assert "Results — git commits" in html
    assert "<td>만들기</td><td>2</td>" in html
    assert "SECRET" not in html and "board" not in html and "a.txt" not in html


def test_report_without_repo_skips_section(tmp_path):
    out = tmp_path / "r.html"
    assert main(["report", "--root", str(FIX), "--out", str(out)]) == 0
    assert "Results — git commits" not in out.read_text(encoding="utf-8")
