"""API: 가짜 기록으로 응답 숫자를 본다. httpx 없이 ASGI로 직접 부른다(새 의존성을 늘리지 않으려고)."""

import asyncio
import json
from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

from ccusage_lens.db import ingest  # noqa: E402
from ccusage_lens.demo import demo_commits, demo_result  # noqa: E402
from ccusage_lens.feedback import feedback_path, load_feedback  # noqa: E402
from ccusage_lens.outcome import join  # noqa: E402
from ccusage_lens.reader import group, scan  # noqa: E402
from ccusage_lens.web import create_app  # noqa: E402

FIX = Path(__file__).parent / "fixtures" / "projects"


def call(app, method: str, path: str, query: str = "", body: dict | None = None) -> tuple[int, dict | str]:
    data = json.dumps(body).encode() if body is not None else b""
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
        "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": query.encode(),
        "root_path": "", "client": ("127.0.0.1", 1), "server": ("test", 80),
        "headers": [(b"host", b"test"), (b"content-type", b"application/json"),
                    (b"content-length", str(len(data)).encode())],
    }
    out = {"status": 0, "body": b""}
    sent = False

    async def receive():
        nonlocal sent
        if sent:  # 응답이 끝날 때까지 연결이 끊기지 않은 셈 (파일 응답은 끊김을 기다린다)
            await asyncio.Event().wait()
        sent = True
        return {"type": "http.request", "body": data, "more_body": False}

    async def send(msg):
        if msg["type"] == "http.response.start":
            out["status"] = msg["status"]
        elif msg["type"] == "http.response.body":
            out["body"] += msg.get("body", b"")

    asyncio.run(app(scope, receive, send))
    try:
        return out["status"], json.loads(out["body"])
    except ValueError:
        return out["status"], out["body"].decode()


@pytest.fixture
def db_app(tmp_path):
    db = tmp_path / "u.db"
    ingest(FIX, db)
    return create_app(db=db)


def test_summary_numbers_from_db(db_app):
    status, body = call(db_app, "GET", "/api/summary")
    assert status == 200
    assert body["source"] == "db"
    assert body["total"]["total"] == 18900 + 7777
    projects = {r["key"]: r["total"] for r in body["projects"]}
    assert projects == {"C--demo-alpha": 18900, "C--demo-beta": 7777}
    assert body["agents"] == group(scan(FIX).records, "agent")
    assert body["last_ingest"]


def test_summary_filters(db_app):
    _, body = call(db_app, "GET", "/api/summary", "project=beta")
    assert body["total"]["total"] == 7777
    _, body = call(db_app, "GET", "/api/summary", "since=2026-11-25&until=2026-11-25")
    day = date(2026, 11, 25)
    assert body["days"] == group(scan(FIX, since=day, until=day).records, "day")


def test_condition_args_reach_every_number(db_app):
    """화면 고르는 줄의 조건(since·until·project, 쉼표로 여럿)이 summary·results·analyze에 같게 든다."""
    _, body = call(db_app, "GET", "/api/summary", "project=alpha,beta")
    assert body["total"]["total"] == 18900 + 7777
    _, body = call(db_app, "GET", "/api/summary", "project=beta&since=2026-11-25&until=2026-11-25")
    day = date(2026, 11, 25)
    want = scan(FIX, since=day, until=day, project="beta").records
    assert body["total"]["total"] == sum(sum(r.tokens) for r in want)
    assert body["since"] == "2026-11-25" and body["project"] == "beta"
    _, body = call(db_app, "GET", "/api/analyze", "project=nothing-like-this")
    assert body["analyses"][0]["metrics"]["tokens"] == 0


def test_condition_args_demo():
    app = create_app(demo=True)
    _, both = call(app, "GET", "/api/summary")
    _, one = call(app, "GET", "/api/summary", "project=shop")
    _, two = call(app, "GET", "/api/summary", "project=shop,blog")
    assert 0 < one["total"]["total"] < both["total"]["total"] == two["total"]["total"]
    _, res = call(app, "GET", "/api/results", "since=2026-11-18&until=2026-11-19")
    assert [r["key"] for r in res["rows"]] == ["2026-11-18", "2026-11-19"]


def test_projects_list(db_app):
    status, body = call(db_app, "GET", "/api/projects")
    assert status == 200
    want = group(scan(FIX).records, "project")
    assert body["projects"] == sorted(({"name": r["key"], "messages": r["messages"]} for r in want),
                                      key=lambda p: (-p["messages"], p["name"]))
    assert {p["name"] for p in body["projects"]} == {"C--demo-alpha", "C--demo-beta"}
    assert all(set(p) == {"name", "messages"} for p in body["projects"])


def test_bad_date_is_422(db_app):
    status, _ = call(db_app, "GET", "/api/summary", "since=yesterday")
    assert status == 422


def test_results_and_versions_demo():
    app = create_app(demo=True)
    _, body = call(app, "GET", "/api/results")
    rows, total = join(demo_result().records, demo_commits(), "day")
    assert body["available"] is True
    assert body["total"] == total and body["rows"] == rows
    _, body = call(app, "GET", "/api/versions")
    assert [v["name"] for v in body["versions"]] == ["v1 검토 많이", "v2 직접 작게"]
    assert all(v["tokens"] > 0 and v["commits"]["commits"] > 0 for v in body["versions"])


def test_results_unavailable_without_repo(db_app):
    _, body = call(db_app, "GET", "/api/results")
    assert body == {"available": False, "rows": [], "total": None}


def test_feedback_add_writes_file(db_app):
    status, f = call(db_app, "POST", "/api/feedback", body={"text": "  읽기가 많다  ", "tags": ["읽기", " "]})
    assert status == 201 and f["id"] == "f1" and f["text"] == "읽기가 많다" and f["tags"] == ["읽기"]
    assert [x.text for x in load_feedback()] == ["읽기가 많다"]
    _, body = call(db_app, "GET", "/api/feedback")
    assert [x["id"] for x in body["feedback"]] == ["f1"]


def test_feedback_rejects_bad_input(db_app):
    assert call(db_app, "POST", "/api/feedback", body={"text": ""})[0] == 422
    assert call(db_app, "POST", "/api/feedback", body={"text": "x", "by": "someone"})[0] == 422


def test_demo_feedback_not_written():
    app = create_app(demo=True)
    status, f = call(app, "POST", "/api/feedback", body={"text": "데모 글"})
    assert status == 201 and f["id"] == "f3"
    assert not feedback_path().exists()
    _, body = call(app, "GET", "/api/feedback")
    assert len(body["feedback"]) == 3


def test_analyze_and_save_once():
    app = create_app(demo=True)
    _, body = call(app, "GET", "/api/analyze", "each_version=true")
    assert [a["version"] for a in body["analyses"]] == ["v1 검토 많이", "v2 직접 작게"]
    _, first = call(app, "POST", "/api/analyze/save", "each_version=true")
    _, again = call(app, "POST", "/api/analyze/save", "each_version=true")
    found = sum(len(a["findings"]) for a in body["analyses"])
    assert first["added"] == found > 0 and again["added"] == 0


def test_index_without_build_says_how(db_app, monkeypatch):
    status, body = call(db_app, "GET", "/")
    assert status == 200 and ("npm run build" in body or "<div id=\"root\">" in body)


def test_version_breakdown_matches_versions():
    app = create_app(demo=True)
    _, vs = call(app, "GET", "/api/versions")
    v1 = vs["versions"][0]
    status, body = call(app, "GET", f"/api/versions/{v1['name']}/breakdown")
    assert status == 200
    assert body["tokens"] == v1["tokens"]
    assert body["diagram"]["version"] == "v1"
    assert body["nodes"]["lead"]["total"] == v1["agents"]["main"]
    assert body["nodes"]["review"]["agents"] == [
        {"key": "code-reviewer", "total": v1["agents"]["code-reviewer"],
         "share": v1["agents"]["code-reviewer"] / v1["tokens"]}]
    assert body["hot"][0] == "lead"
    status, _ = call(app, "GET", "/api/versions/none/breakdown")
    assert status == 404
