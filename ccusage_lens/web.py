"""웹 API(FastAPI)와 화면 파일. `ccusage-lens serve`가 띄운다.

로컬 전용이다: 기본으로 127.0.0.1에서만 듣고 로그인이 없다. 숫자는 SQLite(ingest로 쌓은 것)에서,
버전·피드백·종류·규칙은 명령줄과 같은 ~/.ccusage-lens/*.json에서 읽는다. 계산은 명령줄과 같은
엔진 함수(reader.group·outcome.join·versions.summarize·analyze.metrics)로 한다.
"""

from __future__ import annotations

import time
from dataclasses import asdict
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import feedback as fb
from .analyze import metrics, run_rules, save_findings
from .kinds import load_kinds
from .outcome import guess_repo, join
from .reader import Bound, ScanResult, fmt_bound, group, parse_bound, totals
from .structure import breakdown
from .versions import Version, demo_versions, load_versions, summarize

STATIC = Path(__file__).parent / "static"  # web/ 빌드 결과 (npm run build)
COMMITS_TTL = 60.0  # 초: 같은 git 폴더의 커밋 목록을 다시 읽지 않는 시간


class Source:
    """숫자를 어디서 읽나: DB(기본) 또는 --demo의 가짜 기록."""

    def __init__(self, db: Path | None = None, demo: bool = False, repo: Path | None = None, network: bool = True):
        self.db, self.demo, self.repo, self.network = db, demo, repo, network
        self._demo_feedback = fb.demo_feedback() if demo else None
        self._commits: dict[Path, tuple[float, list]] = {}  # git log은 한 번에 10초 넘게 걸려 잠깐 둔다

    def result(self, since=None, until=None, project=None) -> ScanResult:
        if self.demo:
            from .demo import demo_result

            return demo_result(since, until, project)
        from .db import load_result

        return load_result(self.db, since, until, project)

    def commits(self, result: ScanResult, repo: str | None = None):
        if self.demo:
            from .demo import demo_commits

            return demo_commits()
        from .gitlog import GitError, read_commits

        path = Path(repo) if repo else self.repo or guess_repo(result)
        if path is None:
            return None
        hit = self._commits.get(path)
        if hit and time.monotonic() - hit[0] < COMMITS_TTL:
            return hit[1]
        try:
            commits = read_commits(path)
        except GitError:
            return None
        self._commits[path] = (time.monotonic(), commits)
        return commits

    def actions(self, result: ScanResult, repo: str | None = None):
        """sha → 첫 Actions 결과 (actions.load, 1시간 캐시). 저장소를 모르거나 못 부르면 None."""
        if self.demo:
            return None
        from .actions import load

        path = Path(repo) if repo else self.repo or guess_repo(result)
        return load(path, network=self.network) if path else None

    def versions(self) -> list[Version]:
        return demo_versions() if self.demo else load_versions()

    def feedback(self) -> list[fb.Feedback]:
        return self._demo_feedback if self.demo else fb.load_feedback()

    def save_feedback(self, items: list[fb.Feedback]) -> None:
        if self.demo:  # 가짜 기록일 때는 파일에 쓰지 않고 이 서버가 떠 있는 동안만 둔다
            self._demo_feedback = items
        else:
            fb.save_feedback(items)

    def last_ingest(self) -> str | None:
        if self.demo:
            return None
        from .db import last_ingest

        return last_ingest(self.db)


class FeedbackIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    by: str = "user"
    tags: list[str] = Field(default_factory=list, max_length=10)
    version: str | None = None
    since: date | None = None
    until: date | None = None


def _iso(d: date | None) -> str | None:
    return fmt_bound(d)


def _bound(s: str | None) -> Bound | None:
    """주소의 since·until: 'YYYY-MM-DD'(그날 전체) 또는 'YYYY-MM-DD HH:MM'·'YYYY-MM-DDTHH:MM'(로컬 시각)."""
    if not s:
        return None
    try:
        return parse_bound(s)
    except ValueError:
        raise HTTPException(422, f"bad date or time: {s!r} (YYYY-MM-DD or YYYY-MM-DD HH:MM)") from None


def create_app(db: Path | None = None, demo: bool = False, repo: Path | None = None,
               network: bool = True) -> FastAPI:
    src = Source(db, demo, repo, network)
    app = FastAPI(title="ccusage-lens", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

    @app.get("/api/summary")
    def summary(since: str | None = None, until: str | None = None, project: str | None = None):
        """맨 위 숫자와 에이전트별·날짜별·프로젝트별 합 (명령줄 --by와 같은 줄)."""
        since, until = _bound(since), _bound(until)
        result = src.result(since, until, project)
        agents = group(result.records, "agent")
        return {
            "source": "demo" if src.demo else "db",
            "last_ingest": src.last_ingest(),
            "since": _iso(since), "until": _iso(until), "project": project,
            "total": totals(agents),
            "sessions": len({r.session for r in result.records}),
            "agents": agents,
            "days": group(result.records, "day"),
            "projects": group(result.records, "project"),
        }

    @app.get("/api/projects")
    def projects():
        """기록에 있는 프로젝트 이름과 응답 수 (화면의 프로젝트 고르기 목록). 많은 것부터."""
        rows = group(src.result().records, "project")
        rows.sort(key=lambda r: (-r["messages"], r["key"]))
        return {"projects": [{"name": r["key"], "messages": r["messages"]} for r in rows]}

    @app.get("/api/results")
    def results(since: str | None = None, until: str | None = None, project: str | None = None):
        """결과(git 커밋): 날짜별 토큰·커밋 종류·바뀐 줄. 저장소를 모르면 available=false."""
        since, until = _bound(since), _bound(until)
        result = src.result(since, until, project)
        commits = src.commits(result)
        if commits is None:
            return {"available": False, "rows": [], "total": None}
        rows, total = join(result.records, commits, "day", since, until)
        return {"available": True, "rows": rows, "total": total}

    @app.get("/api/versions")
    def versions():
        """방법론 버전 비교 (compare --json의 versions와 같은 꼴, 앞 버전 대비 세 축 axes·verdict 포함)."""
        from .axes import attach

        rows = []
        for v in src.versions():
            result = src.result(v.since_bound(), v.until_bound(), v.project)
            rows.append(summarize(v, result, src.commits(result, v.repo), src.actions(result, v.repo)))
        return {"versions": attach(rows)}

    @app.get("/api/versions/{name}/breakdown")
    def version_breakdown(name: str):
        """방법론 구조 그림: 버전 하나의 칸별 토큰 몫과 그림 (규칙은 structure.json, 없으면 기본값)."""
        v = next((v for v in src.versions() if v.name == name), None)
        if v is None:
            raise HTTPException(404, "no such version")
        return breakdown(v.name, src.result(v.since_bound(), v.until_bound(), v.project))

    @app.get("/api/versions/{name}/retro")
    def version_retro(name: str):
        """버전 회고 (retro --json과 같은 꼴) + docs/methods 꼴 초안(markdown). 모델을 부르지 않는다."""
        from . import retro

        versions = src.versions()
        v = next((v for v in versions if v.name == name), None)
        if v is None:
            raise HTTPException(404, "no such version")
        r = retro.for_version(
            v, versions,
            lambda x: src.result(x.since_bound(), x.until_bound(), x.project),
            lambda res, x: src.commits(res, x.repo),
            src.feedback(), None if src.demo else retro.docs_dir_default(),
            lambda res, x: src.actions(res, x.repo),
        )
        return {**retro.public(r), "markdown": retro.markdown(r)}

    @app.get("/api/kinds")
    def kinds():
        return {"kinds": [{"name": k.name, "label": k.label} for k in load_kinds()]}

    @app.get("/api/feedback")
    def feedback_list(version: str | None = None):
        items = [asdict(f) for f in src.feedback() if not version or f.version == version]
        return {"feedback": items}

    @app.post("/api/feedback", status_code=201)
    def feedback_add(body: FeedbackIn):
        by = fb.normalize_by(body.by)
        if by is None:
            raise HTTPException(422, "by must be user or claude")
        text = body.text.strip()
        if not text:
            raise HTTPException(422, "text is empty")
        items = list(src.feedback())
        f = fb.add(items, text=text, by=by, tags=[t.strip() for t in body.tags if t.strip()],
                   version=body.version or None, since=_iso(body.since), until=_iso(body.until))
        src.save_feedback(items)
        return asdict(f)

    def _analyses(each_version: bool, since, until, project) -> list[dict]:
        targets = src.versions() if each_version else [
            Version(name="(기간)", since=_iso(since), until=_iso(until), project=project)]
        out = []
        for v in targets:
            result = src.result(v.since_bound(), v.until_bound(), v.project)
            m = metrics(result, src.commits(result, v.repo), v.since_bound(), v.until_bound())
            out.append({"version": None if v.name == "(기간)" else v.name, "since": v.since, "until": v.until,
                        "metrics": m, "findings": run_rules(m)})
        return out

    @app.get("/api/analyze")
    def analyze(each_version: bool = False, since: str | None = None, until: str | None = None,
                project: str | None = None):
        """숫자를 규칙에 대 본 발견 (analyze --json의 analyses와 같은 꼴)."""
        since, until = _bound(since), _bound(until)
        return {"analyses": _analyses(each_version, since, until, project)}

    @app.post("/api/analyze/save")
    def analyze_save(each_version: bool = Query(False)):
        """발견을 Claude 피드백으로 저장 (analyze --save와 같게, 같은 것은 한 번만)."""
        items = list(src.feedback())
        added = save_findings(items, _analyses(each_version, None, None, None))
        src.save_feedback(items)
        return {"added": added}

    if (STATIC / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(STATIC / "index.html")
    else:
        @app.get("/", include_in_schema=False)
        def no_build():
            return HTMLResponse(
                "<!doctype html><meta charset=utf-8><title>ccusage-lens</title>"
                "<p>화면이 아직 빌드되지 않았다: <code>cd web && npm ci && npm run build</code> 뒤 다시 띄운다. "
                "API는 <a href=/api/docs>/api/docs</a>.</p>"
            )

    return app
