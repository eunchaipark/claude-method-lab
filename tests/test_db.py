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


def test_fix_days_moves_utc_rows_to_set_timezone(tmp_path):
    """UTC 자정 직후(한국 9시) 응답: UTC로 돈 ingest가 23일로 적었어도 +09:00이면 24일로 고친다. 행은 그대로."""
    from datetime import timedelta, timezone

    from ccusage_lens.db import connect, fix_days, load_result

    db = tmp_path / "tz.db"
    con = connect(db)
    with con:
        con.executemany(
            "INSERT INTO usage VALUES (?, 'p', 's', ?, ?, 'main', NULL, 1, 1, 1, 1)",
            [("m1", "2026-11-23", "2026-11-23T15:30:00+00:00"),  # 한국 11-24 00:30
             ("m2", "2026-11-23", "2026-11-23T14:59:00+00:00"),  # 한국 11-23 23:59
             ("m3", "2026-11-23", None)],
        )
    kst = timezone(timedelta(hours=9))
    with con:
        assert fix_days(con, kst) == 1
        assert fix_days(con, kst) == 0  # 다시 돌려도 그대로
    con.close()
    days = {r.mid: r.day for r in load_result(db).records}
    assert days == {"m1": "2026-11-24", "m2": "2026-11-23", "m3": "2026-11-23"}
    con = connect(db)
    with con:
        assert fix_days(con, timezone.utc) == 1  # UTC로 맞추면 되돌아간다
    con.close()


def test_ingest_reports_days_fixed(tmp_path):
    from datetime import timezone

    out = ingest(FIX, tmp_path / "u.db", tz=timezone.utc)
    assert "days_fixed" in out
    again = ingest(FIX, tmp_path / "u.db", tz=timezone.utc)
    assert again["added"] == 0 and again["days_fixed"] == 0
