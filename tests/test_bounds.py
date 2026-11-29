"""기간 경계에 시각까지: 'YYYY-MM-DD HH:MM'은 그 분부터·그 분 끝까지, 날짜만 쓰면 예전처럼 하루 전체.

시험은 이 PC(또는 CI) 시간대와 상관없게, 시각을 로컬 시간대로 만들어 견준다.
"""

import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from ccusage_lens.cli import main
from ccusage_lens.db import ingest, load_result
from ccusage_lens.gitlog import Commit
from ccusage_lens.outcome import in_range
from ccusage_lens.reader import (
    Record, counted_days, day_share, fmt_bound, group, in_bounds, parse_bound, scan,
)
from ccusage_lens.versions import Version, load_versions, summarize

FIX = Path(__file__).parent / "fixtures" / "projects"


def local(y, mo, d, h=0, mi=0, s=0) -> datetime:
    return datetime(y, mo, d, h, mi, s).astimezone()


def test_parse_bound_date_and_time():
    assert parse_bound("2026-11-29") == date(2026, 11, 29)
    assert not isinstance(parse_bound("2026-11-29"), datetime)
    a, b = parse_bound("2026-11-29 18:00"), parse_bound("2026-11-29T18:00")
    assert a == b == local(2026, 11, 29, 18) and a.tzinfo is not None
    assert fmt_bound(a) == "2026-11-29 18:00" and fmt_bound(date(2026, 11, 29)) == "2026-11-29"
    with pytest.raises(ValueError):
        parse_bound("11-29 18:00")


def test_until_minute_is_inclusive_and_tiles_with_next_since():
    until, since = parse_bound("2026-11-29 17:59"), parse_bound("2026-11-29 18:00")
    for t in (local(2026, 11, 29, 17, 59, 59), local(2026, 11, 29, 18, 0, 0), local(2026, 11, 29, 0, 0)):
        # 한 시각은 v3(…~17:59)와 v4(18:00~…) 가운데 꼭 하나에만 든다
        assert in_bounds(t, None, until) != in_bounds(t, since, None)
    assert in_bounds(local(2026, 11, 29, 17, 59, 59), None, until)
    assert not in_bounds(local(2026, 11, 29, 18), None, until)


def test_date_only_is_whole_day_like_before():
    d = date(2026, 11, 29)
    assert in_bounds(local(2026, 11, 29, 0, 0), d, d)
    assert in_bounds(local(2026, 11, 29, 23, 59, 59), d, d)
    assert not in_bounds(local(2026, 11, 30), d, d)
    assert not in_bounds(local(2026, 11, 28, 23, 59), d, d)
    assert not in_bounds(None, d, None) and in_bounds(None, None, None)


def test_day_share_counts_cut_days_by_hours():
    since, until = parse_bound("2026-11-29 18:00"), parse_bound("2026-11-29 17:59")
    assert day_share("2026-11-29", since, None) == pytest.approx(0.25)  # 18시~24시 = 6시간
    assert day_share("2026-11-29", None, until) == pytest.approx(0.75)
    assert day_share("2026-11-30", since, None) == 1.0
    assert day_share("2026-11-29", date(2026, 11, 29), date(2026, 11, 29)) == 1.0
    recs = [Record("p", "s", day, "main", (1, 1, 1, 1)) for day in ("2026-11-28", "2026-11-29", "unknown")]
    assert counted_days(recs, date(2026, 11, 28), until) == pytest.approx(1.75)
    assert counted_days(recs, None, None) == 2  # 날짜만이면 기록 있는 날 수 그대로


def test_commits_use_same_boundary():
    def c(t):
        return Commit(when=t, kind="build", added=1, deleted=0)

    until = parse_bound("2026-11-29 17:59")
    assert in_range(c(local(2026, 11, 29, 17, 59)), None, until)
    assert not in_range(c(local(2026, 11, 29, 18, 1)), None, until)
    assert in_range(c(local(2026, 11, 29, 23)), date(2026, 11, 29), date(2026, 11, 29))


# 가짜 기록의 응답은 11-24 12:00:00·12:00:02·12:02 UTC 등. 12:00까지 / 12:01부터로 나눈다(이 PC 시간대 글자로)
CUT = datetime(2026, 11, 24, 12, 1, tzinfo=timezone.utc).astimezone()
BEFORE = fmt_bound(datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc).astimezone())
AFTER = fmt_bound(CUT)


def test_scan_and_db_split_at_minute(tmp_path):
    all_tok = sum(sum(r.tokens) for r in scan(FIX).records if r.ts)
    early = scan(FIX, until=parse_bound(BEFORE))
    late = scan(FIX, since=parse_bound(AFTER))
    assert early.records and late.records
    assert all(r.ts < CUT for r in early.records) and all(r.ts >= CUT for r in late.records)
    assert sum(sum(r.tokens) for r in early.records + late.records) == all_tok
    db = tmp_path / "u.db"
    ingest(FIX, db)
    for since, until in ((None, BEFORE), (AFTER, None), (AFTER, AFTER)):
        s, u = since and parse_bound(since), until and parse_bound(until)
        for by in ("agent", "day", "session"):
            assert group(load_result(db, s, u).records, by) == group(scan(FIX, s, u).records, by)


def test_version_add_keeps_time_and_old_file_still_reads(lens_home, capsys):
    lens_home.mkdir(parents=True)
    # 예전 꼴(날짜만) versions.json도 그대로 읽힌다
    (lens_home / "versions.json").write_text(json.dumps(
        {"versions": [{"name": "old", "since": "2026-11-24", "until": "2026-11-25", "note": "n"}]}), encoding="utf-8")
    assert main(["version", "add", "v3", "--since", "2026-11-28", "--until", "2026-11-29 17:59"]) == 0
    assert main(["version", "add", "v4", "--since", "2026-11-29T18:00"]) == 0
    vs = {v.name: v for v in load_versions()}
    assert vs["old"].since_bound() == date(2026, 11, 24)
    assert vs["v3"].until == "2026-11-29 17:59" and vs["v4"].since == "2026-11-29 18:00"
    capsys.readouterr()
    main(["version", "list"])
    assert "2026-11-28 ~ 2026-11-29 17:59" in capsys.readouterr().out


def test_bad_bound_is_rejected(capsys):
    with pytest.raises(SystemExit):
        main(["version", "add", "bad", "--since", "29일 18시"])


def test_summarize_tokens_per_day_uses_counted_days():
    v = Version("v", since=AFTER)
    res = scan(FIX, since=v.since_bound())
    row = summarize(v, res, None)
    assert row["counted_days"] < row["active_days"]  # 첫날이 잘렸다
    assert row["tokens_per_day"] == round(row["tokens"] / row["counted_days"])
    old = summarize(Version("d", since="2026-11-24"), scan(FIX, since=date(2026, 11, 24)), None)
    assert old["counted_days"] == old["active_days"]  # 날짜만이면 예전 그대로


def test_web_accepts_time_bounds(tmp_path):
    pytest.importorskip("fastapi")
    from urllib.parse import urlencode

    from test_web import call

    from ccusage_lens.web import create_app

    db = tmp_path / "u.db"
    ingest(FIX, db)
    app = create_app(db=db)
    whole = sum(sum(r.tokens) for r in scan(FIX).records if r.ts)  # 시각이 있는 전부
    _, a = call(app, "GET", "/api/summary", urlencode({"until": BEFORE}))
    _, b = call(app, "GET", "/api/summary", urlencode({"since": AFTER.replace(" ", "T")}))
    assert a["until"] == BEFORE and b["since"] == AFTER
    assert a["total"]["total"] > 0 and b["total"]["total"] > 0
    assert a["total"]["total"] + b["total"]["total"] == whole
    assert call(app, "GET", "/api/summary", urlencode({"since": "어제"}))[0] == 422
