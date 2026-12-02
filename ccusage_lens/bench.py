"""표준 과제(bench): 고정한 시작 커밋에서 같은 과제를 `claude -p`로 사람 없이 돌리고 숫자를 적는다.

정의와 근거는 docs/methods/bench.md. 이 모듈은 그 '어디서·어떻게 돌리나' 1~4와 '재는 법'을 한다:
1. 따로 만든 폴더(<bench 폴더>/<버전>-<과제>-<n>)에 시작 태그까지만 가져온다(main·원격·뒤 커밋 없음).
2. bench.md의 브리프 전문을 `claude -p`에 넣고 시간 상한까지 기다린다.
3. 끝나면 숨긴 받아들임 시험(본 저장소 bench/accept/test_bN.py)을 그 폴더에 넣어 돌리고, 전체 시험도 돌린다.
4. 숫자·이름·시각만 ~/.ccusage-lens/bench.json에 적는다 — 경로·브리프·대화 본문은 적지 않는다.

바꿀 수 있는 것(경로를 저장소에 넣지 않으려고 환경변수로):
- CCUSAGE_LENS_BENCH_DIR: 복제 폴더들을 둘 곳 (기본: 본 저장소 옆 `cml-bench`)
- CCUSAGE_LENS_CLAUDE: claude 명령 (JSON 목록 또는 실행 파일 하나, 기본 `claude`) — 시험은 가짜 대역을 넣는다
- CCUSAGE_LENS_BENCH_PYTEST: 시험 명령 (JSON 목록, 기본 `uv run --extra web pytest`)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .kinds import FIX, REVERT, classify, lens_home, load_kinds
from .reader import MAIN_AGENT, default_root, matches_project, scan

BASE_TAG = "bench-base-1"
# 과제 → (bench.md의 제목 머리, 시간 상한 분). 상한 근거: bench.md '어디서·어떻게 돌리나' 2.
TASKS = {"b1": ("B1", 30), "b2": ("B2", 30), "b3": ("B3", 60)}
# 허용 도구는 모든 버전에 같게 (bench.md 2) — 하위 에이전트를 쓸지는 브리프의 '방식'이 정한다.
ALLOWED_TOOLS = "Read,Edit,Write,Glob,Grep,Agent,Bash(uv run:*),Bash(git:*)"
# 본 버전 숫자를 재는 프로젝트 이름. 복제 폴더 이름이 여기에 걸리면 bench 토큰이 버전 숫자에 섞인다.
MAIN_PROJECT = "SelfAudit,claude-method-lab"
SAME = 0.15  # ±15% 안은 같음 (평가 틀 판정 문턱)
SPREAD = 0.30  # 두 번이 이보다 더 다르면 세 번째 (bench.md '몇 번 돌리나')
ACCEPT_DIR = ".bench-accept"  # 복제 폴더 안에 숨긴 시험을 넣는 곳 (tests/ 밖이라 전체 시험에 안 섞임)


class BenchError(RuntimeError):
    pass


# ---------- 저장 ----------

def bench_path() -> Path:
    return lens_home() / "bench.json"


def load_runs() -> list[dict]:
    p = bench_path()
    if not p.is_file():
        return []
    return json.loads(p.read_text(encoding="utf-8")).get("runs", [])


def save_runs(runs: list[dict]) -> Path:
    p = bench_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"runs": runs}, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


# ---------- 브리프 (bench.md에서 읽는다 — 브리프 전문은 그 한 곳에만 둔다) ----------

def _code_block_after(lines: list[str], heading: str) -> str:
    for i, line in enumerate(lines):
        if line.startswith(heading):
            break
    else:
        raise BenchError(f"bench.md: no heading '{heading}'")
    start = next((j for j in range(i + 1, len(lines)) if lines[j].startswith("```")), None)
    if start is None:
        raise BenchError(f"bench.md: no code block under '{heading}'")
    end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("```")), None)
    if end is None:
        raise BenchError(f"bench.md: code block under '{heading}' not closed")
    return "\n".join(lines[start + 1 : end])


_METHOD = re.compile(r"^- \*\*(v\d+)\b[^*]*\*\*[^:]*:\s*(.+)$")


def parse_briefs(md: str) -> dict:
    """bench.md → {'head': 머리, 'tasks': {b1: 본문, ...}, 'methods': {v4: 방식 단락, ...}}."""
    lines = md.splitlines()
    head = _code_block_after(lines, "### 머리")
    if "{방식}" not in head:
        raise BenchError("bench.md: '머리' has no {방식}")
    tasks = {t: _code_block_after(lines, f"### {h} ") for t, (h, _) in TASKS.items()}
    methods = {}
    in_methods = False
    for line in lines:
        if line.startswith("### "):
            in_methods = "{방식}" in line and "버전별" in line
            continue
        m = _METHOD.match(line) if in_methods else None
        if m:
            methods[m.group(1)] = m.group(2).strip()
    return {"head": head, "tasks": tasks, "methods": methods}


def brief_for(md: str, version: str, task: str) -> str:
    b = parse_briefs(md)
    if version not in b["methods"]:
        raise BenchError(f"bench.md has no method ('{{방식}}') paragraph for {version} (have: {', '.join(b['methods'])})")
    return b["head"].replace("{방식}", b["methods"][version]) + "\n\n" + b["tasks"][task] + "\n"


# ---------- 명령 ----------

def _cmd_from_env(name: str, default: list[str]) -> list[str]:
    v = os.environ.get(name)
    if not v:
        return default
    if v.lstrip().startswith("["):
        return [str(x) for x in json.loads(v)]
    return [v]


def claude_cmd() -> list[str]:
    return _cmd_from_env("CCUSAGE_LENS_CLAUDE", [shutil.which("claude") or "claude"])


# 데스크톱 앱·다른 세션 안에서 돌려도 자식 claude가 그 세션 설정(effort·부모 세션 연결·알림 폴더 등)을
# 물려받지 않게 지운다 — 어느 창에서 돌리든 같은 맨 환경에서 시작해야 버전끼리 견줄 수 있다.
# 로그인 값(CLAUDE_CODE_OAUTH_TOKEN·ANTHROPIC_API_KEY)과 CLAUDE_CONFIG_DIR은 남긴다.
_KEEP_ENV = {"CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR"}
_HOST_ENV = re.compile(r"^(CLAUDECODE|CLAUDE_CODE_.*|CLAUDE_AGENT_SDK_.*|CLAUDE_PID|CLAUDE_EFFORT|CLAUDE_PREVIEW_.*"
                       r"|ANTHROPIC_BASE_URL|USE_LOCAL_OAUTH|USE_STAGING_OAUTH)$")


def child_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k in _KEEP_ENV or not _HOST_ENV.match(k)}


def pytest_cmd() -> list[str]:
    return _cmd_from_env("CCUSAGE_LENS_BENCH_PYTEST", [shutil.which("uv") or "uv", "run", "--extra", "web", "pytest"])


def _git(*args: str, cwd: Path | None = None, check: bool = True) -> str:
    proc = subprocess.run(["git", "-c", "i18n.logOutputEncoding=UTF-8", *args], cwd=cwd,
                          capture_output=True, check=False)
    out = proc.stdout.decode("utf-8", errors="replace")
    if check and proc.returncode != 0:
        raise BenchError(f"git {args[0]} failed: {proc.stderr.decode('utf-8', errors='replace').strip()[:300]}")
    return out


def project_dir_name(path: Path) -> str:
    """Claude Code가 기록 폴더 이름을 짓는 법: 글자·숫자 말고는 '-'."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def bench_dir(repo: Path, given: Path | None = None) -> Path:
    if given:
        return given
    env = os.environ.get("CCUSAGE_LENS_BENCH_DIR")
    return Path(env) if env else repo.resolve().parent / "cml-bench"


def prepare_clone(repo: Path, dest: Path, version: str, task: str, base: str = BASE_TAG) -> None:
    """dest에 시작 태그까지만 가져온다. clone이 아니라 init+fetch인 이유: clone은 main 끝 커밋을
    reflog·객체로 남겨(bench.md·숨긴 시험이 든 커밋) 과제 세션이 찾아볼 길이 생긴다."""
    if dest.exists():
        raise BenchError(f"already exists: {dest.name}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    _git("init", "-q", str(dest))
    _git("fetch", "-q", "--no-tags", str(repo.resolve()), f"refs/tags/{base}:refs/tags/{base}", cwd=dest)
    _git("checkout", "-q", "-b", f"bench/{version}/{task}", base, cwd=dest)


def _parse_claude_json(text: str) -> dict:
    text = text.strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
        for line in reversed(text.splitlines()):
            try:
                data = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
    if isinstance(data, list):  # stream 꼴이면 마지막 result
        data = next((d for d in reversed(data) if isinstance(d, dict) and d.get("type") == "result"), {})
    return data if isinstance(data, dict) else {}


def _usage_total(u: dict | None) -> int:
    u = u or {}
    return sum(int(u.get(k) or 0) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                             "cache_read_input_tokens"))


def _pytest_counts(out: str) -> tuple[int, int]:
    """pytest -q 마지막 줄에서 (통과, 전체)."""
    passed = sum(int(n) for n in re.findall(r"(\d+) passed", out))
    bad = sum(int(n) for n in re.findall(r"(\d+) (?:failed|error|errors)\b", out))
    return passed, passed + bad


def _run_pytest(dest: Path, extra: list[str], timeout: int = 900) -> tuple[bool, int, int]:
    try:
        proc = subprocess.run([*pytest_cmd(), "-q", "-p", "no:cacheprovider", *extra], cwd=dest,
                              capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return False, 0, 0
    out = proc.stdout.decode("utf-8", errors="replace")
    passed, total = _pytest_counts(out)
    return proc.returncode == 0, passed, total


def _cc_version() -> str | None:
    try:
        proc = subprocess.run([*claude_cmd(), "--version"], capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"\d+\.\d+\.\d+", proc.stdout.decode("utf-8", errors="replace"))
    return m.group(0) if m else None


def _commits_since(dest: Path, base: str) -> list[tuple[datetime, str]]:
    out = _git("log", "--format=%aI%x1f%s", f"{base}..HEAD", cwd=dest, check=False)
    rows = []
    for line in out.splitlines():
        if "\x1f" in line:
            when, subject = line.split("\x1f", 1)
            rows.append((datetime.fromisoformat(when).astimezone(), subject))
    return rows


def _added_lines(dest: Path, base: str) -> int:
    out = _git("diff", "--numstat", base, "HEAD", cwd=dest, check=False)
    return sum(int(p[0]) for p in (l.split("\t") for l in out.splitlines()) if p and p[0].isdigit())


def _from_records(dest: Path, since: datetime) -> dict:
    """그 폴더 이름의 기록에서 토큰 합·첫 답 문맥·하위 에이전트 몫. 기록이 없으면 빈 dict."""
    root = default_root()
    if not root.is_dir():
        return {}
    res = scan(root, project=project_dir_name(dest))
    recs = [r for r in res.records if r.ts is None or r.ts >= since.replace(microsecond=0)]
    if not recs:
        return {}
    total = sum(sum(r.tokens) for r in recs)
    sub = sum(sum(r.tokens) for r in recs if r.agent != MAIN_AGENT)
    mains = sorted((r for r in recs if r.agent == MAIN_AGENT and r.ts), key=lambda r: r.ts)
    first = mains[0].tokens if mains else None
    return {
        "tokens": total,
        "subagent_share": round(sub / total, 4) if total else 0.0,
        "first_context": (first[0] + first[2] + first[3]) if first else None,
        "responses": len(recs),
    }


def next_n(runs: list[dict], version: str, task: str, where: Path) -> int:
    n = max((r["n"] for r in runs if r["version"] == version and r["task"] == task), default=0) + 1
    while (where / f"{version}-{task}-{n}").exists():
        n += 1
    return n


def run_once(repo: Path, version: str, task: str, n: int, where: Path, model: str | None = None,
             base: str = BASE_TAG, cap_min: float | None = None, md_text: str | None = None) -> dict:
    """한 번 돌림: 준비 → claude -p → 숨긴 시험·전체 시험 → 숫자 한 덩이(저장은 부르는 쪽)."""
    name = f"{version}-{task}-{n}"
    dest = where / name
    if matches_project(project_dir_name(dest), MAIN_PROJECT):
        raise BenchError(f"bench folder name would mix into '{MAIN_PROJECT}' numbers — use a folder like cml-bench")
    md_text = md_text if md_text is not None else (repo / "docs" / "methods" / "bench.md").read_text(encoding="utf-8")
    brief = brief_for(md_text, version, task)
    accept = repo / "bench" / "accept" / f"test_{task}.py"
    if not accept.is_file():
        raise BenchError(f"no hidden test bench/accept/test_{task}.py")
    cap = cap_min if cap_min is not None else TASKS[task][1]

    prepare_clone(repo, dest, version, task, base)
    cmd = [*claude_cmd(), "-p", "--permission-mode", "acceptEdits", "--allowedTools", ALLOWED_TOOLS,
           "--output-format", "json"]
    if model:
        cmd += ["--model", model]
    start = datetime.now().astimezone()
    timed_out = False
    try:
        proc = subprocess.run(cmd, cwd=dest, input=brief.encode("utf-8"), capture_output=True,
                              timeout=cap * 60, check=False, env=child_env())
        stdout, code = proc.stdout.decode("utf-8", errors="replace"), proc.returncode
    except subprocess.TimeoutExpired as e:
        timed_out, code = True, None
        stdout = (e.stdout or b"").decode("utf-8", errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
    end = datetime.now().astimezone()
    out = _parse_claude_json(stdout)
    if not timed_out and out.get("is_error") and not _usage_total(out.get("usage")):
        # 모델을 한 번도 부르지 못함(로그인 안 됨 등) — 과제 실패가 아니라 길이 막힌 것이라 적지 않는다
        _rmtree(dest)
        why = str(out.get("result") or "error")[:200]
        raise BenchError(f"claude did not run ({why}) - nothing recorded; check `claude auth status`")
    if code not in (0, None) or (not timed_out and not out):
        # claude가 못 떴거나 JSON이 없으면 그 돌림은 숫자가 비어 있다 — 적기는 하되 알린다
        print(f"warning: {name}: claude exit code {code}, result JSON {'ok' if out else 'missing'}",
              file=sys.stderr, flush=True)

    commits = _commits_since(dest, base)
    last = max((w for w, _ in commits), default=None)
    if timed_out:
        minutes = float(cap)
    else:
        minutes = ((last if last and last > start else end) - start).total_seconds() / 60
    kinds = load_kinds()
    fix_commits = sum(1 for _, s in commits if classify(s, kinds) in (FIX, REVERT))

    (dest / ACCEPT_DIR).mkdir(exist_ok=True)
    shutil.copyfile(accept, dest / ACCEPT_DIR / accept.name)
    acc_ok, acc_pass, acc_total = _run_pytest(dest, [f"{ACCEPT_DIR}/{accept.name}"])
    full_ok, full_pass, full_total = _run_pytest(dest, [])

    rec = _from_records(dest, start)
    model_usage = out.get("modelUsage") or {}
    models = sorted(model_usage) if isinstance(model_usage, dict) else []
    tokens_json = _usage_total(out.get("usage"))
    if isinstance(model_usage, dict) and model_usage:  # 하위 에이전트까지 든 모델별 합이 있으면 그것
        tokens_json = sum(sum(int(v.get(k) or 0) for k in ("inputTokens", "outputTokens", "cacheReadInputTokens",
                                                             "cacheCreationInputTokens"))
                          for v in model_usage.values() if isinstance(v, dict)) or tokens_json
    accepted = acc_ok and full_ok and not timed_out
    return {
        "date": start.date().isoformat(),
        "started": start.strftime("%Y-%m-%d %H:%M"),
        "version": version, "task": task, "n": n, "name": name, "base": base,
        "model": ", ".join(models) or model, "cc_version": _cc_version(),
        "minutes": round(minutes, 1), "timed_out": timed_out, "exit_code": code,
        "accepted": accepted, "accept_passed": acc_pass, "accept_total": acc_total,
        "full_green": full_ok, "full_passed": full_pass, "full_total": full_total,
        "commits": len(commits), "fix_commits": fix_commits, "added_lines": _added_lines(dest, base),
        "tokens": rec.get("tokens", tokens_json), "tokens_from": "records" if rec else "json",
        "tokens_json": tokens_json, "subagent_share": rec.get("subagent_share"),
        "turns": out.get("num_turns"), "first_context": rec.get("first_context"),
        "cost_usd": out.get("total_cost_usd"),
    }


def _rmtree(p: Path) -> None:
    def onerror(func, path, _):
        os.chmod(path, 0o700)
        func(path)

    shutil.rmtree(p, onerror=onerror)


# ---------- 보기 ----------

def _value(xs: list[float]) -> float | None:
    """두 번까지는 평균, 세 번부터는 가운데 값 (bench.md '몇 번 돌리나')."""
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    return statistics.median(xs) if len(xs) >= 3 else sum(xs) / len(xs)


def _spread(xs: list[float]) -> float | None:
    xs = [x for x in xs if x]
    return (max(xs) - min(xs)) / min(xs) if len(xs) >= 2 and min(xs) > 0 else None


def _vkey(v: str):
    m = re.fullmatch(r"v(\d+)(.*)", v)
    return (int(m.group(1)), m.group(2)) if m else (10**9, v)


def summarize(runs: list[dict]) -> dict:
    """버전 × 과제별 값과, 버전마다 바로 앞 버전 대비 세 과제 기하평균."""
    cells: dict[str, dict[str, dict]] = {}
    for r in runs:
        cells.setdefault(r["version"], {}).setdefault(r["task"], []).append(r)
    out = {"versions": []}
    prev = None
    for v in sorted(cells, key=_vkey):
        tasks = {}
        for t, rs in sorted(cells[v].items()):
            mins, toks = [r["minutes"] for r in rs], [r["tokens"] for r in rs]
            sp = max((s for s in (_spread(mins), _spread(toks)) if s is not None), default=None)
            tasks[t] = {"runs": len(rs), "minutes": _value(mins), "tokens": _value(toks),
                        "accepted": sum(1 for r in rs if r["accepted"]),
                        "fix_commits": sum(r.get("fix_commits") or 0 for r in rs),
                        "spread": sp, "needs_third": len(rs) == 2 and sp is not None and sp > SPREAD}
        row = {"version": v, "tasks": tasks, "accepted": sum(x["accepted"] for x in tasks.values()),
               "runs": sum(x["runs"] for x in tasks.values()), "vs": None}
        if prev:
            common = [t for t in tasks if t in prev["tasks"]]
            row["vs"] = {"version": prev["version"], "tasks": common,
                         "minutes": _geo(tasks, prev["tasks"], common, "minutes"),
                         "tokens": _geo(tasks, prev["tasks"], common, "tokens"),
                         "accepted": row["accepted"] - prev["accepted"]}
        out["versions"].append(row)
        prev = row
    return out


def _geo(now: dict, before: dict, common: list[str], key: str) -> float | None:
    ratios = [now[t][key] / before[t][key] for t in common if now[t][key] and before[t][key]]
    return math.exp(sum(math.log(x) for x in ratios) / len(ratios)) if ratios else None


def _word(ratio: float | None) -> str:
    if ratio is None:
        return "-"
    if abs(ratio - 1) <= SAME:
        return f"x{ratio:.2f} 같음"
    return f"x{ratio:.2f} {'줄어듦' if ratio < 1 else '늘어남'}"


def md_rows(runs: list[dict]) -> list[str]:
    """bench.md '결과' 표의 줄 꼴 (숫자만)."""
    out = []
    for r in runs:
        acc = "통과" if r["accepted"] else ("시간 넘김" if r.get("timed_out") else "실패")
        acc += f" {r.get('accept_passed', 0)}/{r.get('accept_total', 0)}"
        ctx = f"{r['first_context']:,}" if r.get("first_context") else "-"
        mc = " · ".join(x for x in (r.get("model"), r.get("cc_version")) if x) or "-"
        out.append(f"| {r['date']} | {r['version']} | {r['task'].upper()} | {r['n']} | {mc} | {r['minutes']:g} | "
                   f"{acc} | {r.get('fix_commits', 0)} | {r['tokens']:,} | {r.get('turns') or '-'} | {ctx} |")
    return out


def show_text(runs: list[dict]) -> str:
    if not runs:
        return "no bench runs yet (ccusage-lens bench run ...)"
    lines = ["돌림:"]
    for r in runs:
        acc = "통과" if r["accepted"] else ("시간 넘김" if r.get("timed_out") else "실패")
        lines.append(f"  {r['name']:<10} {r['started']}  {r['minutes']:>6g}분  {acc:<5} "
                     f"받아들임 {r.get('accept_passed', 0)}/{r.get('accept_total', 0)}  고침 {r.get('fix_commits', 0)}  "
                     f"토큰 {r['tokens']:,}  턴 {r.get('turns') or '-'}")
    lines.append("\n버전 × 과제 (두 번까지 평균, 세 번부터 가운데 값):")
    for v in summarize(runs)["versions"]:
        lines.append(f"  {v['version']}  받아들임 {v['accepted']}/{v['runs']}")
        for t, x in v["tasks"].items():
            third = "  ← 30% 넘게 다름: 세 번째 돌림" if x["needs_third"] else ""
            lines.append(f"    {t.upper()}  {x['runs']}번  {x['minutes']:.1f}분  토큰 {x['tokens']:,.0f}  "
                         f"받아들임 {x['accepted']}/{x['runs']}{third}")
        if v["vs"]:
            s = v["vs"]
            lines.append(f"    {s['version']} 대비 ({', '.join(t.upper() for t in s['tasks']) or '같은 과제 없음'} 기하평균): "
                         f"걸린 분 {_word(s['minutes'])}, 토큰 {_word(s['tokens'])}, 받아들임 {s['accepted']:+d}")
    return "\n".join(lines)


# ---------- 명령줄 ----------

def _repo_default() -> Path:
    out = _git("rev-parse", "--show-toplevel", check=False).strip()
    return Path(out) if out else Path.cwd()


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="ccusage-lens bench",
        description="표준 과제(docs/methods/bench.md)를 따로 만든 폴더에서 claude -p로 돌리고 숫자를 적는다. "
        "저장 위치: ~/.ccusage-lens/bench.json",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="과제를 돌린다 (진짜 claude -p — 토큰이 든다)")
    r.add_argument("--version", required=True, help="방법론 버전 이름, 예: v4 (bench.md '방식'에 단락이 있어야 함)")
    r.add_argument("--task", required=True, choices=[*TASKS, "all"])
    r.add_argument("--runs", type=int, default=1, help="과제마다 몇 번 (기본 1)")
    r.add_argument("--model", help="claude -p --model 값 (기본: claude 기본 모델)")
    r.add_argument("--repo", type=Path, help="본 저장소 (기본: 지금 폴더의 git 저장소)")
    r.add_argument("--dir", type=Path, help="복제 폴더들을 둘 곳 (기본 CCUSAGE_LENS_BENCH_DIR 또는 저장소 옆 cml-bench)")
    r.add_argument("--base", default=BASE_TAG, help=f"시작 태그 (기본 {BASE_TAG})")
    r.add_argument("--cap", type=float, help="시간 상한 분 (기본 작음 30·중간 60)")
    r.add_argument("--clean", action="store_true", help="숫자를 적은 뒤 복제 폴더를 지움")
    b = sub.add_parser("brief", help="과제에 넣을 브리프 전문을 찍는다 (돌리지 않음)")
    b.add_argument("--version", required=True)
    b.add_argument("--task", required=True, choices=list(TASKS))
    b.add_argument("--repo", type=Path)
    s = sub.add_parser("show", help="돌린 숫자: 돌림별·과제별 값·앞 버전 대비 기하평균")
    s.add_argument("--version", help="이 버전 줄만 (비교는 모든 줄로)")
    s.add_argument("--md", action="store_true", help="bench.md '결과' 표에 붙일 줄")
    s.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    runs = load_runs()
    if args.cmd == "show":
        shown = [r for r in runs if not args.version or r["version"] == args.version]
        if args.json:
            print(json.dumps({"runs": shown, **summarize(runs)}, ensure_ascii=False, indent=2))
        elif args.md:
            print("\n".join(md_rows(shown)) or "(no runs)")
        else:
            print(show_text(shown))
        return 0

    repo = (args.repo or _repo_default()).resolve()
    md_path = repo / "docs" / "methods" / "bench.md"
    try:
        md_text = md_path.read_text(encoding="utf-8")
        if args.cmd == "brief":
            print(brief_for(md_text, args.version, args.task), end="")
            return 0
        brief_for(md_text, args.version, "b1")  # 방식 단락이 없으면 아무것도 만들기 전에 멈춘다
        tasks = list(TASKS) if args.task == "all" else [args.task]
        where = bench_dir(repo, args.dir)
        for _ in range(max(1, args.runs)):  # 한 바퀴에 세 과제씩 — 그날 흔들림이 한 과제에 몰리지 않게
            for t in tasks:
                n = next_n(runs, args.version, t, where)
                print(f"run {args.version}-{t}-{n} ...", file=sys.stderr, flush=True)
                one = run_once(repo, args.version, t, n, where, model=args.model, base=args.base,
                               cap_min=args.cap, md_text=md_text)
                runs.append(one)
                save_runs(runs)
                if args.clean:
                    _rmtree(where / one["name"])
                print(md_rows([one])[0], flush=True)
    except (BenchError, OSError) as e:
        # OSError 글에는 경로가 들 수 있어 까닭만 찍는다
        why = e.strerror if isinstance(e, OSError) and e.strerror else e
        print(f"bench: {why}", file=sys.stderr)
        return 2
    return 0
