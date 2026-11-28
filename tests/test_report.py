"""HTML 보고서: 가짜 기록으로 숫자·본문 미포함·이스케이프를 본다."""

import json
import re
from pathlib import Path

from ccusage_lens.cli import main
from ccusage_lens.reader import scan
from ccusage_lens.report import render

FIX = Path(__file__).parent / "fixtures" / "projects"


def make_report(tmp_path, *args, root=FIX):
    out = tmp_path / "r.html"
    assert main(["report", "--root", str(root), "--out", str(out), *args]) == 0
    return out.read_text(encoding="utf-8")


def test_numbers_in_report(tmp_path):
    html = make_report(tmp_path)
    assert "26,677" in html  # 총 토큰(1단계 JSON 합과 같음)
    assert "7,780 tokens outside main" in html  # 26,677 - main(11,120 + 7,777)
    # 에이전트 표의 한 줄: reviewer 5,555
    assert re.search(r"<td>reviewer</td>.*?<td>5,555</td>", html)
    # 날짜 표의 한 줄
    assert re.search(r"<td>2026-11-27</td>.*?<td>7,777</td>", html)
    assert "Cache read share" in html


def test_tile_shares_match_numbers(tmp_path):
    res = scan(FIX)
    html = render(res)
    total = 26677
    sub = total - (11120 + 7777)
    assert f"{100 * sub / total:.1f}%" in html
    cache_read = 10000 + 4 + 5000 + 2000 + 0 + 7000
    assert f"{100 * cache_read / total:.1f}%" in html


def test_no_body_text_and_no_scripts(tmp_path):
    html = make_report(tmp_path)
    assert "SECRET-BODY" not in html
    assert "<script" not in html.lower()
    assert "http://" not in html and "https://" not in html  # 외부 자원 없음


def test_escapes_names(tmp_path):
    proj = tmp_path / "projects" / "C--x"
    proj.mkdir(parents=True)
    lines = [
        {"type": "assistant", "sessionId": "s", "timestamp": "2026-11-24T12:00:00Z",
         "message": {"id": "m1", "content": [{"type": "tool_use", "id": "t1", "name": "Agent",
                     "input": {"subagent_type": "<script>alert(1)</script>"}}],
                     "usage": {"input_tokens": 1, "output_tokens": 1}}},
        {"type": "user", "sessionId": "s", "toolUseResult": {"agentId": "z"},
         "message": {"content": [{"type": "tool_result", "tool_use_id": "t1"}]}},
    ]
    (proj / "s.jsonl").write_text("\n".join(json.dumps(x) for x in lines), encoding="utf-8")
    sub = proj / "s" / "subagents"
    sub.mkdir(parents=True)
    (sub / "agent-z.jsonl").write_text(json.dumps(
        {"type": "assistant", "sessionId": "s", "isSidechain": True, "timestamp": "2026-11-24T12:00:00Z",
         "message": {"id": "m2", "usage": {"output_tokens": 5}}}), encoding="utf-8")
    html = make_report(tmp_path, "--project", "<b>", root=tmp_path / "projects")
    assert "<script>" not in html and "<b>" not in html
    html = make_report(tmp_path, root=tmp_path / "projects")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>" not in html


def test_empty_folder_report(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    html = make_report(tmp_path, root=empty)
    assert "No usage found" in html


def test_report_missing_folder(tmp_path):
    assert main(["report", "--root", str(tmp_path / "nope"), "--out", str(tmp_path / "r.html")]) == 2


def test_default_out_is_outside_repo():
    from ccusage_lens.cli import default_report_path

    repo = Path(__file__).resolve().parents[1]
    assert repo not in default_report_path().resolve().parents
