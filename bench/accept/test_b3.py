"""숨긴 받아들임 시험 B3 — 피드백 CSV 내보내기. docs/methods/bench.md 'B3' 목록 그대로.

과제를 하는 세션은 이 파일을 보지 못한다. `ccusage-lens bench run`이 과제가 끝난 복제 폴더에
넣어 돌린다. 본 저장소의 `uv run pytest`는 tests/만 줍기 때문에 이 파일을 돌리지 않는다.
"""

import csv
import io

import pytest

from ccusage_lens.cli import main

HEAD = ["id", "created", "by", "version", "tags", "text"]
TRICKY = 'has, comma "quote"\nand a new line'


@pytest.fixture(autouse=True)
def three_items(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CCUSAGE_LENS_HOME", str(tmp_path / "lens-home"))
    assert main(["feedback", "add", "first", "--tag", "a", "--tag", "b", "--version", "v1"]) == 0
    assert main(["feedback", "add", TRICKY, "--by", "claude", "--version", "v2"]) == 0
    assert main(["feedback", "add", "third", "--version", "v1"]) == 0
    capsys.readouterr()


def call(capsys, *argv):
    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:
        code = e.code
    return code or 0, capsys.readouterr().out


def rows_of(text):
    return list(csv.reader(io.StringIO(text, newline="")))


def test_export_all(capsys):
    code, out = call(capsys, "feedback", "export")
    assert code == 0
    rows = rows_of(out)
    assert rows[0] == HEAD
    body = rows[1:]
    assert len(body) == 3
    assert [r[0] for r in body] == ["f1", "f2", "f3"]
    assert body[0][4] == "a;b"
    assert body[1][5] == TRICKY
    assert body[1][2] == "claude"
    assert body[2][4] == ""


def test_export_version(capsys):
    code, out = call(capsys, "feedback", "export", "--version", "v1")
    assert code == 0
    rows = rows_of(out)
    assert rows[0] == HEAD
    assert [r[0] for r in rows[1:]] == ["f1", "f3"]
    assert {r[3] for r in rows[1:]} == {"v1"}


def test_export_out_same_bytes(capsys, tmp_path):
    _, out = call(capsys, "feedback", "export")
    f = tmp_path / "fb.csv"
    code, _ = call(capsys, "feedback", "export", "--out", str(f))
    assert code == 0
    data = f.read_bytes()
    assert data == out.encode("utf-8")
    assert not data.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in data


def get(path, query=""):
    """웹 앱을 ASGI로 바로 부른다 — TestClient는 httpx가 있어야 해서(이 저장소 의존성에 없음) 쓰지 않는다."""
    import asyncio

    from ccusage_lens.web import create_app

    app = create_app(network=False)
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
        "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": query.encode(),
        "root_path": "", "client": ("127.0.0.1", 1), "server": ("test", 80), "headers": [(b"host", b"test")],
    }
    out = {"status": 0, "headers": {}, "body": b""}
    sent = False

    async def receive():
        nonlocal sent
        if sent:
            await asyncio.Event().wait()
        sent = True
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(msg):
        if msg["type"] == "http.response.start":
            out["status"] = msg["status"]
            out["headers"] = {k.decode().lower(): v.decode() for k, v in msg.get("headers", [])}
        elif msg["type"] == "http.response.body":
            out["body"] += msg.get("body", b"")

    async def go():
        await asyncio.wait_for(app(scope, receive, send), timeout=30)

    asyncio.run(go())
    return out


def test_web_csv_same_bytes(capsys, tmp_path):
    f = tmp_path / "fb.csv"
    call(capsys, "feedback", "export", "--out", str(f))
    r = get("/api/feedback.csv")
    assert r["status"] == 200
    assert r["body"] == f.read_bytes()
    assert r["headers"]["content-type"] == "text/csv; charset=utf-8"


def test_web_csv_version(capsys):
    _, out = call(capsys, "feedback", "export", "--version", "v1")
    r = get("/api/feedback.csv", "version=v1")
    assert r["status"] == 200
    assert rows_of(r["body"].decode("utf-8")) == rows_of(out)
