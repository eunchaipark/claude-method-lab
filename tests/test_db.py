"""ingest: 가짜 기록으로. 다시 돌려도 중복 없음, 본문은 DB에 안 들어감, 기록이 지워져도 숫자는 남음."""

import json
import shutil
import sqlite3
from pathlib import Path

from ccusage_lens.cli import main
from ccusage_lens.db import ingest, load_result
from ccusage_lens.reader import group, scan

FIX = Path(__file__).parent / "fixtures" / "projects"


def test_ingest_twice_no_duplicates(tmp_path):
    db = tmp_path / "u.db"
    first = ingest(FIX, db)
    second = ingest(FIX, db)
    assert first["added"] == first["read"] == first["in_db"] > 0
    assert second["added"] == 0
    assert second["in_db"] == first["in_db"]


def test_db_numbers_match_scan(tmp_path):
    db = tmp_path / "u.db"
    ingest(FIX, db)
    for by in ("project", "agent", "day", "session"):
        assert group(load_result(db).records, by) == group(scan(FIX).records, by)


def test_no_message_body_in_db(tmp_path):
    db = tmp_path / "u.db"
    ingest(FIX, db)
    texts = {line for p in FIX.rglob("*.jsonl") for line in p.read_text(encoding="utf-8").splitlines()}
    words = set()
    for line in texts:
        # 기록의 본문 글(text 칸)을 뽑아 DB에 그 글이 없는지 본다
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        content = (obj.get("message") or {}).get("content")
        if isinstance(content, list):
            words |= {c.get("text") for c in content if isinstance(c, dict) and c.get("text")}
        elif isinstance(content, str) and content:
            words.add(content)
    assert words, "fixture should have some text"
    dump = "\n".join(sqlite3.connect(db).iterdump())
    for w in words:
        assert w not in dump


def test_numbers_stay_after_records_deleted(tmp_path):
    root = tmp_path / "projects"
    shutil.copytree(FIX, root)
    db = tmp_path / "u.db"
    ingest(root, db)
    before = group(load_result(db).records, "project")
    shutil.rmtree(root / "C--demo-beta")  # Claude Code가 오래된 기록을 지운 셈
    ingest(root, db)
    assert group(load_result(db).records, "project") == before


def test_ingest_command(tmp_path, capsys):
    assert main(["ingest", "--root", str(FIX), "--db", str(tmp_path / "u.db"), "--json"]) == 0
    assert '"added"' in capsys.readouterr().out
