"""GitHub Actions 실행 결과: 커밋(sha)마다 첫 실행이 초록이었나.

공개 저장소라 토큰 없이 부른다. 보내는 것은 저장소 주소(owner/repo)와 고정된 User-Agent뿐 — 사용자 정보는
보내지 않는다. 결과는 ~/.ccusage-lens/actions.json에 1시간 둔다(쌓인 sha는 지우지 않아, API가 최근 것만
줘도 옛 결과가 남는다). 부르지 못하면 None — 표에는 '못 잼'.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.request
from pathlib import Path

from .kinds import lens_home

API = "https://api.github.com/repos/{slug}/actions/runs?event=push&per_page=100&page={page}"
TTL = 3600.0
PAGES = 5  # 100개씩 5쪽까지(이 저장소 하나에 충분)
_SLUG = re.compile(r"github\.com[:/]+([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")


def cache_path() -> Path:
    return lens_home() / "actions.json"


def repo_slug(repo: Path) -> str | None:
    """`git remote get-url origin`에서 'owner/repo'. GitHub이 아니거나 못 읽으면 None."""
    try:
        p = subprocess.run(["git", "-C", str(repo), "remote", "get-url", "origin"],
                           capture_output=True, text=True, check=False, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    m = _SLUG.search(p.stdout.strip()) if p.returncode == 0 else None
    return f"{m.group(1)}/{m.group(2)}" if m else None


def conclusions(runs: list[dict]) -> dict[str, str]:
    """실행 목록 → sha: 결과. 첫 시도(run_attempt 1)만 본다. 한 커밋에 실행이 여럿이면 모두 success여야 success."""
    out: dict[str, str] = {}
    for r in runs:
        if not isinstance(r, dict) or r.get("run_attempt", 1) != 1:
            continue
        sha, c = r.get("head_sha"), r.get("conclusion")
        if not isinstance(sha, str) or not isinstance(c, str):  # 아직 도는 중(conclusion null)은 뺀다
            continue
        if out.get(sha, "success") == "success":
            out[sha] = c
    return out


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "ccusage-lens"})
    with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 — 고정된 https 주소
        return json.loads(resp.read().decode("utf-8"))


def fetch(slug: str, get=None) -> list[dict]:
    get = get or _get
    runs: list[dict] = []
    for page in range(1, PAGES + 1):
        data = get(API.format(slug=slug, page=page))
        got = data.get("workflow_runs") or []
        runs += got
        if len(got) < 100 or len(runs) >= int(data.get("total_count") or 0):
            break
    return runs


def _read_cache() -> dict:
    p = cache_path()
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except (OSError, ValueError):
        return {}


def load(repo: Path | None, network: bool = True, get=None, now: float | None = None) -> dict[str, str] | None:
    """저장소의 sha → 첫 실행 결과. network=False면 캐시만 본다. 못 구하면 None."""
    if repo is None:
        return None
    slug = repo_slug(repo)
    if slug is None:
        return None
    now = time.time() if now is None else now
    cache = _read_cache()
    hit = (cache.get("repos") or {}).get(slug)
    if hit and (not network or now - float(hit.get("fetched", 0)) < TTL):
        return dict(hit.get("runs") or {})
    if not network:
        return None
    try:
        fresh = conclusions(fetch(slug, get))
    except (OSError, ValueError):  # 네트워크·한도(403)·JSON 오류
        return dict(hit["runs"]) if hit else None
    runs = {**((hit or {}).get("runs") or {}), **fresh}
    cache.setdefault("repos", {})[slug] = {"fetched": now, "runs": runs}
    try:
        p = cache_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cache, indent=1), encoding="utf-8")
    except OSError:
        pass
    return runs
