"""명령줄: 사용량을 묶어 표나 JSON으로 낸다."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .reader import TOKEN_FIELDS, ScanResult, default_root, fmt_bound, group, parse_bound, scan, totals

GROUPS = ("project", "session", "day", "agent")
SHORT = ("input", "output", "cache_write", "cache_read")


def to_json(result: ScanResult, by: str, rows: list[dict], top: int) -> str:
    s = result.stats
    return json.dumps(
        {
            "by": by,
            "rows": rows[:top] if top else rows,
            "other_rows": max(0, len(rows) - top) if top else 0,
            "total": totals(rows),
            "stats": {
                "files": s.files,
                "lines": s.lines,
                "broken_lines": s.broken_lines,
                "assistant_lines": s.assistant_lines,
                "duplicate_lines": s.duplicate_lines,
            },
        },
        ensure_ascii=False,
        indent=2,
    )


def to_table(result: ScanResult, by: str, rows: list[dict], top: int) -> str:
    shown = rows[:top] if top else rows
    rest = rows[len(shown) :]
    total = totals(rows)
    head = [by, "msgs", *SHORT, "total", "%"]
    body: list[list[str]] = []

    def line(key: str, r: dict) -> list[str]:
        pct = f"{100 * r['total'] / total['total']:.1f}" if total["total"] else "-"
        return [key, f"{r['messages']:,}", *(f"{r[k]:,}" for k in TOKEN_FIELDS), f"{r['total']:,}", pct]

    for r in shown:
        body.append(line(r["key"], r))
    if rest:
        body.append(line(f"(other {len(rest)})", totals(rest)))
    foot = line("TOTAL", total)
    widths = [max(len(c[i]) for c in [head, *body, foot]) for i in range(len(head))]

    def fmt(cells: list[str]) -> str:
        return "  ".join(
            c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(cells, widths))
        )

    sep = "  ".join("-" * w for w in widths)
    out = [fmt(head), sep, *(fmt(b) for b in body), sep, fmt(foot)]
    s = result.stats
    out.append(
        f"\nfiles {s.files}, lines {s.lines:,}, broken lines skipped {s.broken_lines}, "
        f"duplicate message.id skipped {s.duplicate_lines:,}"
    )
    if not rows:
        out.append("no usage found")
    return "\n".join(out)


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--root", type=Path, default=None, help="folder with *.jsonl (default ~/.claude/projects)")
    p.add_argument("--since", type=parse_bound, help="start: YYYY-MM-DD (whole day) or 'YYYY-MM-DD HH:MM' (local time)")
    p.add_argument("--until", type=parse_bound, help="end: YYYY-MM-DD (whole day) or 'YYYY-MM-DD HH:MM' (through that minute)")
    p.add_argument("--project", help="only project folders whose name contains this")
    p.add_argument("--demo", action="store_true", help="use built-in fake records and commits (no files read)")


def load(args: argparse.Namespace) -> ScanResult | None:
    """--demo면 가짜 기록, 아니면 기록 폴더를 읽는다. 폴더가 없으면 None."""
    if args.demo:
        from .demo import demo_result

        return demo_result(since=args.since, until=args.until, project=args.project)
    root = args.root or default_root()
    if not root.is_dir():
        print(f"not a folder: {root} (try --demo)", file=sys.stderr)
        return None
    return scan(root, since=args.since, until=args.until, project=args.project)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="ccusage-lens",
        description="Claude Code usage by project / session / day / agent (numbers only). "
        "Use 'ccusage-lens report' for an HTML report.",
    )
    _common(p)
    p.add_argument("--by", choices=GROUPS, default="project")
    p.add_argument("--top", type=int, default=20, help="rows to show, 0 = all (default 20)")
    p.add_argument("--json", action="store_true", help="print numbers-only JSON")
    return p.parse_args(argv)


def default_report_path() -> Path:
    # 진짜 숫자가 든 보고서는 저장소 밖(홈 폴더)에 둔다
    return Path.home() / "ccusage-lens-report.html"


def parse_report_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="ccusage-lens report",
        description="Write a single-file HTML report (charts + tables, no scripts, no server).",
    )
    _common(p)
    p.add_argument("--out", type=Path, default=None, help="output file (default ~/ccusage-lens-report.html)")
    p.add_argument("--repo", type=Path, default=None,
                   help="git folder for the results section (default: guessed from the records)")
    p.add_argument("--no-commits", action="store_true", help="leave out the git results section")
    p.add_argument("--no-versions", action="store_true", help="leave out the method-version comparison")
    return p.parse_args(argv)


def report_main(argv: list[str]) -> int:
    from .report import render

    args = parse_report_args(argv)
    result = load(args)
    if result is None:
        return 2
    commits = None
    if args.demo and not args.no_commits:
        from .demo import demo_commits

        commits = demo_commits()
    elif not args.no_commits:
        from .outcome import guess_repo

        repo = args.repo or guess_repo(result)
        if repo is None:
            print("no results section: cannot tell which git folder (pass --repo)", file=sys.stderr)
        else:
            commits = load_commits(repo)
            if commits is None and args.repo:
                return 2
    versions = None if args.no_versions else version_rows(args)
    from .analyze import metrics, run_rules
    from .feedback import demo_feedback, load_feedback

    fb_items = demo_feedback() if args.demo else load_feedback()
    period_findings = run_rules(metrics(result, commits, args.since, args.until))
    out = args.out or default_report_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        render(result, since=args.since, until=args.until, project=args.project, commits=commits,
               versions=versions or None, feedback=fb_items, period_findings=period_findings),
        encoding="utf-8",
    )
    print(f"wrote {out}")
    return 0


def resolve_repo(arg: Path | None, result: ScanResult) -> Path | None:
    from .outcome import guess_repo

    repo = arg or guess_repo(result)
    if repo is None:
        print("cannot tell which git folder: pass --repo <folder>", file=sys.stderr)
    return repo


def load_commits(repo: Path):
    from .gitlog import GitError, read_commits

    try:
        return read_commits(repo)
    except GitError as e:
        print(str(e), file=sys.stderr)
        return None


def _fmt(v: int | None) -> str:
    if v is None:
        return "-"
    for size, unit in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if v >= size:
            return f"{v / size:.1f}{unit}"
    return f"{v:,}"


def commits_table(rows: list[dict], total: dict, by: str) -> str:
    from .kinds import load_kinds
    from .outcome import kind_keys

    names = kind_keys(total)
    head = [by, "tokens", "commits", *names, "+lines", "-lines", "tok/build", "tok/1k lines"]

    def line(key: str, r: dict) -> list[str]:
        return [
            key, _fmt(r["tokens"]), str(r["commits"]), *(str(r.get(k, 0)) for k in names),
            f"{r['lines_added']:,}", f"{r['lines_deleted']:,}",
            _fmt(r["tokens_per_build_commit"]), _fmt(r["tokens_per_1k_lines"]),
        ]

    body = [line(r["key"], r) for r in rows]
    foot = line("TOTAL", total)
    widths = [max(len(c[i]) for c in [head, *body, foot]) for i in range(len(head))]

    def fmt(cells: list[str]) -> str:
        return "  ".join(c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(cells, widths)))

    sep = "  ".join("-" * w for w in widths)
    rules = ", ".join(f"{k.name} = {k.label} /{k.match}/" for k in load_kinds() if k.match)
    note = (
        f"\nkinds by subject start (ccusage-lens kind list): {rules}, else other."
        "\ntok/build = tokens per build commit; tok/1k lines = tokens per 1,000 changed lines (added+deleted)."
    )
    if by == "session":
        note += "\nsession = the session with a response within 60 min before the commit (approximate)."
    return "\n".join([fmt(head), sep, *(fmt(b) for b in body), sep, fmt(foot)]) + note


def parse_commits_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="ccusage-lens commits",
        description="Tokens next to git commits (count, changed lines, kind by subject prefix).",
    )
    _common(p)
    p.add_argument("--repo", type=Path, default=None, help="git folder (default: guessed from the records)")
    p.add_argument("--by", choices=("day", "session"), default="day")
    p.add_argument("--json", action="store_true", help="print numbers-only JSON")
    return p.parse_args(argv)


def commits_main(argv: list[str]) -> int:
    from .outcome import join

    args = parse_commits_args(argv)
    result = load(args)
    if result is None:
        return 2
    if args.demo:
        from .demo import demo_commits

        commits = demo_commits()
    else:
        repo = resolve_repo(args.repo, result)
        commits = load_commits(repo) if repo else None
    if commits is None:
        return 2
    rows, total = join(result.records, commits, args.by, args.since, args.until)
    if args.json:
        print(json.dumps({"by": args.by, "rows": rows, "total": total}, ensure_ascii=False, indent=2))
    else:
        print(commits_table(rows, total, args.by))
    return 0


def version_main(argv: list[str]) -> int:
    from .versions import Version, load_versions, save_versions, store_path, upsert

    p = argparse.ArgumentParser(
        prog="ccusage-lens version",
        description="방법론 버전을 적어 둔다(이름·기간·설명). 저장 위치: ~/.ccusage-lens/versions.json",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="버전 더하기(같은 이름이면 바꿈)")
    a.add_argument("name")
    a.add_argument("--since", type=parse_bound, help="시작: YYYY-MM-DD(그날 0시부터) 또는 'YYYY-MM-DD HH:MM'(로컬 시각)")
    a.add_argument("--until", type=parse_bound, help="끝: YYYY-MM-DD(그날 끝까지) 또는 'YYYY-MM-DD HH:MM'(그 분까지), 비우면 지금까지")
    a.add_argument("--project", help="프로젝트 폴더 이름 일부")
    a.add_argument("--repo", type=Path, help="git 폴더(커밋 비교용)")
    a.add_argument("--note", default="", help="이 버전의 방법론 한 줄 설명")
    sub.add_parser("list", help="적어 둔 버전 보기")
    r = sub.add_parser("remove", help="버전 지우기")
    r.add_argument("name")
    args = p.parse_args(argv)

    versions = load_versions()
    if args.cmd == "add":
        v = Version(
            name=args.name,
            since=fmt_bound(args.since),
            until=fmt_bound(args.until),
            project=args.project,
            repo=str(args.repo.resolve()) if args.repo else None,
            note=args.note,
        )
        print(f"saved {args.name} -> {save_versions(upsert(versions, v))}")
    elif args.cmd == "remove":
        left = [v for v in versions if v.name != args.name]
        if len(left) == len(versions):
            print(f"no version named {args.name}", file=sys.stderr)
            return 2
        save_versions(left)
        print(f"removed {args.name}")
    else:
        if not versions:
            print(f"no versions yet ({store_path()}). add one: ccusage-lens version add v1 --since YYYY-MM-DD")
        for v in versions:
            print(f"{v.name}\t{v.since or '…'} ~ {v.until or '…'}\t{v.project or '(all)'}\t{v.note}")
    return 0


def version_rows(args: argparse.Namespace) -> list[dict] | None:
    """버전마다 기록을 걸러 읽고 숫자를 낸다. --demo면 데모 버전·데모 기록."""
    from .versions import demo_versions, load_versions, summarize

    if args.demo:
        from .demo import demo_commits, demo_result

        from .axes import attach

        return attach([
            summarize(v, demo_result(v.since_bound(), v.until_bound(), v.project), demo_commits())
            for v in demo_versions()
        ])
    root = args.root or default_root()
    if not root.is_dir():
        print(f"not a folder: {root} (try --demo)", file=sys.stderr)
        return None
    rows = []
    for v in load_versions():
        result = scan(root, since=v.since_bound(), until=v.until_bound(), project=v.project)
        from .outcome import guess_repo

        repo = Path(v.repo) if v.repo else guess_repo(result)
        commits = load_commits(repo) if repo else None
        from .actions import load as load_actions

        acts = load_actions(repo, network=not getattr(args, "no_network", False)) if repo else None
        rows.append(summarize(v, result, commits, acts))
    from .axes import attach

    return attach(rows)


def _days(r: dict) -> str:
    """일수 칸: 시각 경계로 잘린 날이 있으면 시간/24로 센 값(예: 0.25), 아니면 기록 있는 날 수."""
    n = r.get("counted_days")
    if n is None or n == r["active_days"]:
        return str(r["active_days"])
    return f"{n:g}"


def compare_table(rows: list[dict]) -> str:
    from .outcome import kind_keys

    # 어느 버전에서든 한 번이라도 나온 종류만 칸으로 (종류가 늘어도 표가 따라 늘어난다)
    names: list[str] = []
    for r in rows:
        c = r["commits"] or {}
        names += [k for k in kind_keys(c) if k not in ("lines_added", "lines_deleted") and c[k] and k not in names]
    head = ["version", "days", "tokens", "tok/day", "subagent%", "commits", *(f"{k}%" for k in names), "tok/build",
            "req_min", "rework%", "green%", "verdict"]

    def share(part, whole) -> str:
        return f"{100 * part / whole:.0f}%" if whole else "-"

    def pct(x) -> str:
        return "-" if x is None else f"{100 * x:.0f}%"

    body = []
    for r in rows:
        c = r["commits"] or {}
        body.append([
            r["name"], _days(r), _fmt(r["tokens"]), _fmt(r["tokens_per_day"]),
            share(r["subagent_tokens"], r["tokens"]), str(c.get("commits", "-")),
            *(share(c.get(k, 0), c.get("commits", 0)) for k in names),
            _fmt(r.get("tokens_per_build_commit")),
            "-" if r.get("request_minutes_median") is None else f"{r['request_minutes_median']:.0f}",
            pct(r.get("rework_ratio")), pct(r.get("first_push_green")),
            (r.get("verdict") or {}).get("verdict", "-"),
        ])
    widths = [max(_w(x[i]) for x in [head, *body]) for i in range(len(head))]

    def fmt(cells: list[str]) -> str:
        return "  ".join(
            c + " " * (w - _w(c)) if i == 0 else " " * (w - _w(c)) + c
            for i, (c, w) in enumerate(zip(cells, widths))
        )

    lines = [fmt(head), "  ".join("-" * w for w in widths), *(fmt(b) for b in body)]
    for r in rows:
        if r["note"]:
            lines.append(f"\n{r['name']}: {r['note']}")
    return "\n".join(lines)


def _w(s: str) -> int:
    """터미널 칸 수: 한글은 두 칸."""
    return sum(2 if "가" <= ch <= "힣" or "ㄱ" <= ch <= "ㆎ" else 1 for ch in s)


def compare_main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="ccusage-lens compare",
        description="적어 둔 방법론 버전을 나란히: 토큰·하루 평균·하위 에이전트 몫·커밋 종류·만들기 커밋 1개당 토큰.",
    )
    p.add_argument("--root", type=Path, default=None, help="기록 폴더 (기본 ~/.claude/projects)")
    p.add_argument("--demo", action="store_true", help="데모 버전 둘과 가짜 기록으로")
    p.add_argument("--json", action="store_true", help="숫자만 든 JSON")
    p.add_argument("--no-network", action="store_true", help="GitHub Actions 결과를 부르지 않음 (green%%는 캐시만)")
    args = p.parse_args(argv)
    rows = version_rows(args)
    if rows is None:
        return 2
    if not rows:
        print("no versions yet. add one: ccusage-lens version add v1 --since YYYY-MM-DD --note '...'")
        return 0
    print(json.dumps({"versions": rows}, ensure_ascii=False, indent=2) if args.json else compare_table(rows))
    return 0


def feedback_main(argv: list[str]) -> int:
    from . import feedback as fb

    p = argparse.ArgumentParser(
        prog="ccusage-lens feedback",
        description="방법론·기간에 대한 피드백(사용자나 Claude가 쓴 글). 저장 위치: ~/.ccusage-lens/feedback.json",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="피드백 더하기")
    a.add_argument("text")
    a.add_argument("--by", default="user", help="사용자(user) | claude")
    a.add_argument("--tag", action="append", default=[], help="꼬리표, 여러 번 줄 수 있음. 예: 읽기, 검토, 넘김")
    a.add_argument("--version", help="방법론 버전 이름")
    a.add_argument("--since", type=parse_bound)
    a.add_argument("--until", type=parse_bound)
    ls = sub.add_parser("list", help="피드백 보기")
    ls.add_argument("--version")
    ls.add_argument("--json", action="store_true")
    r = sub.add_parser("remove", help="피드백 지우기 (id, 예: f3)")
    r.add_argument("id")
    args = p.parse_args(argv)

    items = fb.load_feedback()
    if args.cmd == "add":
        by = fb.normalize_by(args.by)
        if by is None:
            print("--by must be 사용자/user or claude", file=sys.stderr)
            return 2
        f = fb.add(
            items, text=args.text, by=by, tags=args.tag, version=args.version,
            since=fmt_bound(args.since),
            until=fmt_bound(args.until),
        )
        fb.save_feedback(items)
        print(f"saved {f.id}")
    elif args.cmd == "remove":
        left = [f for f in items if f.id != args.id]
        if len(left) == len(items):
            print(f"no feedback {args.id}", file=sys.stderr)
            return 2
        fb.save_feedback(left)
        print(f"removed {args.id}")
    else:
        shown = [f for f in items if not args.version or f.version == args.version]
        if args.json:
            from dataclasses import asdict

            print(json.dumps({"feedback": [asdict(f) for f in shown]}, ensure_ascii=False, indent=2))
            return 0
        for f in shown:
            tags = " ".join(f"#{t}" for t in f.tags)
            where = f.version or f"{f.since or '…'}~{f.until or '…'}"
            print(f"{f.id}  {f.created}  {fb.BY.get(f.by, f.by)}  [{where}] {tags}\n    {f.text}")
        if not shown:
            print(f"no feedback yet ({fb.feedback_path()})")
    return 0


def analyze_main(argv: list[str]) -> int:
    from . import feedback as fb
    from .analyze import metrics, run_rules
    from .versions import Version, demo_versions, load_versions

    p = argparse.ArgumentParser(
        prog="ccusage-lens analyze",
        description="숫자를 규칙에 대 보고 발견(읽기 과다·총괄 문맥·에이전트 시작 비용·넘김 비용 …)을 근거 숫자와 함께 낸다. "
        "규칙: ccusage-lens rule list",
    )
    _common(p)
    p.add_argument("--repo", type=Path, default=None, help="git 폴더 (기본: 기록으로 짐작)")
    p.add_argument("--version", help="이 방법론 버전의 기간·프로젝트로")
    p.add_argument("--each-version", action="store_true", help="적어 둔 버전마다")
    p.add_argument("--save", action="store_true", help="발견을 Claude 피드백으로 저장 (같은 것은 한 번만)")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    all_versions = demo_versions() if args.demo else load_versions()
    if args.version:
        targets = [v for v in all_versions if v.name == args.version]
        if not targets:
            print(f"no version named {args.version}", file=sys.stderr)
            return 2
    elif args.each_version:
        targets = all_versions
    else:
        targets = [Version(
            name="(기간)", since=fmt_bound(args.since),
            until=fmt_bound(args.until), project=args.project,
            repo=str(args.repo) if args.repo else None,
        )]

    out = []
    for v in targets:
        if args.demo:
            from .demo import demo_commits, demo_result

            result, commits = demo_result(v.since_bound(), v.until_bound(), v.project), demo_commits()
        else:
            root = args.root or default_root()
            if not root.is_dir():
                print(f"not a folder: {root} (try --demo)", file=sys.stderr)
                return 2
            result = scan(root, since=v.since_bound(), until=v.until_bound(), project=v.project)
            from .outcome import guess_repo

            repo = Path(v.repo) if v.repo else guess_repo(result)
            commits = load_commits(repo) if repo else None
        m = metrics(result, commits, v.since_bound(), v.until_bound())
        out.append({"version": None if v.name == "(기간)" else v.name, "since": v.since, "until": v.until,
                    "metrics": m, "findings": run_rules(m)})

    if args.save:
        from .analyze import save_findings

        items = fb.load_feedback()
        added = save_findings(items, out)
        if not args.demo:
            fb.save_feedback(items)
        print(f"saved {added} finding(s) as Claude feedback" + (" (demo: not written)" if args.demo else ""),
              file=sys.stderr)

    if args.json:
        print(json.dumps({"analyses": out}, ensure_ascii=False, indent=2))
        return 0
    for t in out:
        m = t["metrics"]
        head = t["version"] or "selected period"
        print(f"== {head} ({t['since'] or '…'} ~ {t['until'] or '…'}) · tokens {_fmt(m['tokens'])}")
        for f in t["findings"]:
            e = f["evidence"]
            val = e["value"]
            shown = f"{val:.2f}" if isinstance(val, float) else f"{val:,}"
            print(f"  [{f['tag']}] {f['text']}\n      근거: {e['metric']} = {shown} ({e['op']} {e['threshold']})")
        if not t["findings"]:
            print("  no rule matched")
    return 0


def retro_main(argv: list[str]) -> int:
    from . import feedback as fb
    from . import retro
    from .versions import Version, demo_versions, load_versions, save_versions, upsert

    p = argparse.ArgumentParser(
        prog="ccusage-lens retro",
        description="버전 회고(모델을 부르지 않음): 앞 버전 대비 칸별 몫·병목·하루 토큰·만들기 커밋 1개당 토큰, "
        "docs/methods/<vN>.md 성공 기준 달성 여부, 처방 규칙(~/.ccusage-lens/remedies.json)이 고른 개선 후보 3개, "
        "피드백. 기본은 docs/methods 꼴 초안을 표준출력으로.",
    )
    p.add_argument("version", help="버전 이름이나 앞부분(v3)")
    p.add_argument("--root", type=Path, default=None, help="기록 폴더 (기본 ~/.claude/projects)")
    p.add_argument("--demo", action="store_true", help="데모 버전 둘과 가짜 기록으로")
    p.add_argument("--json", action="store_true", help="숫자만 든 JSON")
    p.add_argument("--out", type=Path, help="초안을 이 파일에 (이미 있으면 --force 없이는 쓰지 않음)")
    p.add_argument("--force", action="store_true", help="--out 파일이 있어도 덮어씀")
    p.add_argument("--docs", type=Path, help="성공 기준을 읽을 docs/methods 폴더 (기본: 지금 폴더에서 찾음)")
    p.add_argument("--polish", action="store_true", help="숫자 요약만 claude -p에 넘겨 문장을 다듬어 붙임 (토큰을 씀)")
    p.add_argument("--adopt", type=int, metavar="N", help="개선 후보 N을 다음 버전으로: version add + NEXT.md 규칙 줄")
    p.add_argument("--next", type=Path, default=Path("NEXT.md"), help="--adopt가 고칠 NEXT.md (기본 ./NEXT.md)")
    p.add_argument("--yes", action="store_true", help="--adopt를 실제로 적용 (없으면 바뀔 것만 보여 줌)")
    p.add_argument("--no-network", action="store_true",
                   help="GitHub Actions 결과를 부르지 않음 (캐시 ~/.ccusage-lens/actions.json만 봄)")
    args = p.parse_args(argv)

    versions = demo_versions() if args.demo else load_versions()
    v = retro.pick_version(args.version, versions)
    if v is None:
        names = ", ".join(x.name for x in versions) or "(none)"
        print(f"no version matches {args.version!r}. versions: {names}", file=sys.stderr)
        return 2
    if args.demo:
        from .demo import demo_commits, demo_result

        def result_of(x):
            return demo_result(x.since_bound(), x.until_bound(), x.project)

        def commits_of(res, x):
            return demo_commits()

        actions_of = None
        feedback, docs = fb.demo_feedback(), args.docs
    else:
        root = args.root or default_root()
        if not root.is_dir():
            print(f"not a folder: {root} (try --demo)", file=sys.stderr)
            return 2
        from .outcome import guess_repo

        def result_of(x):
            return scan(root, since=x.since_bound(), until=x.until_bound(), project=x.project)

        def commits_of(res, x):
            repo = Path(x.repo) if x.repo else guess_repo(res)
            return load_commits(repo) if repo else None

        def actions_of(res, x):
            from .actions import load as load_actions

            return load_actions(Path(x.repo) if x.repo else guess_repo(res), network=not args.no_network)

        feedback, docs = fb.load_feedback(), args.docs or retro.docs_dir_default()
    r = retro.for_version(v, versions, result_of, commits_of, feedback, docs, actions_of)

    if args.adopt is not None:
        next_md = args.next.read_text(encoding="utf-8") if args.next.is_file() else None
        try:
            plan = retro.adopt_plan(r, args.adopt, versions, next_md, date.today())
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 2
        nv = plan["new_version"]
        print(f"후보 {args.adopt}: {plan['candidate']['title']} — {plan['candidate']['why']}")
        print(f"\n버전 더하기: {nv['name']}  {nv['since']} ~ …  project={nv['project'] or '(all)'}\n  note: {nv['note']}")
        if plan["close_current"]:
            print(f"지금 버전 끝날: {plan['close_current']['name']} until {plan['close_current']['until']}")
        nm = plan["next_md"]
        if nm is None:
            print(f"\nNEXT.md 없음({args.next}) — 규칙 줄은 바꾸지 않는다.")
        else:
            print(f"\n{args.next} 규칙 줄\n- 전: {nm['before'] or '(규칙 줄이 없다 — 맨 위에 더함)'}\n+ 후: {nm['after']}")
        if not args.yes:
            print("\n(아직 바꾸지 않았다. 적용하려면 --yes를 붙여 다시)")
            return 0
        if args.demo:
            print("\n(demo: 파일에 쓰지 않음)")
            return 0
        vs = versions
        if plan["close_current"]:
            vs = [Version(**{**x.__dict__, "until": plan["close_current"]["until"]}) if x.name == v.name else x
                  for x in vs]
        save_versions(upsert(vs, Version(name=nv["name"], since=nv["since"], project=nv["project"],
                                         repo=v.repo, note=nv["note"])))
        if nm is not None:
            args.next.write_text(nm["text"], encoding="utf-8")
        print(f"\n적용했다: version add {nv['name']}" + (f", {args.next} 규칙 줄" if nm is not None else ""))
        return 0

    polished = None
    if args.polish:
        polished = retro.polish(r)
        if polished is None:
            print("--polish: claude -p를 부르지 못했다 (claude가 PATH에 있는지). 다듬지 않은 초안을 낸다.",
                  file=sys.stderr)
    if args.json:
        body = retro.public(r)
        if polished:
            body["polished"] = polished
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return 0
    text = retro.markdown(r, polished)
    if args.out:
        if args.out.exists() and not args.force:
            print(f"{args.out} already exists (pass --force to overwrite, or pick another --out)", file=sys.stderr)
            return 2
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}", file=sys.stderr)
    else:
        print(text, end="")
    return 0


def rule_main(argv: list[str]) -> int:
    from .analyze import METRICS, load_rules, rules_path

    p = argparse.ArgumentParser(
        prog="ccusage-lens rule",
        description="자동 분석 규칙 보기. 더하거나 바꾸려면 rules.json에 같은 꼴로 적는다(같은 이름이면 바꿈, "
        "\"enabled\": false면 끔).",
    )
    p.add_argument("cmd", choices=("list",))
    p.parse_args(argv)
    for r in load_rules():
        print(f"{r.name}\t{r.metric} {r.op} {r.value}\t#{r.tag}\t{r.message}")
    print("\nmetrics:")
    for k, v in METRICS.items():
        print(f"  {k}\t{v}")
    print(f"\nrules file: {rules_path()}")
    print('  form: {"rules": [{"name": "...", "metric": "...", "op": ">", "value": 0.5, "tag": "...", '
          '"message": "... {pct} / {num} / {x} ..."}]}')
    return 0


def kind_main(argv: list[str]) -> int:
    import re

    from .kinds import BUILD, DEFAULT_KINDS, OTHER, Kind, kinds_path, load_kinds, load_user_kinds, save_user_kinds

    p = argparse.ArgumentParser(
        prog="ccusage-lens kind",
        description="커밋 종류 규칙: 제목 앞부분을 정규식으로 맞춰 나눈다. 기본 종류에 더하거나 바꾼다. "
        "저장 위치: ~/.ccusage-lens/kinds.json",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="지금 쓰는 종류와 규칙 (위에서부터 먼저 맞는 것)")
    a = sub.add_parser("add", help="종류 더하기 (기본 종류와 같은 이름이면 그 규칙을 바꿈)")
    a.add_argument("name", help="영문 이름, 예: review")
    a.add_argument("--match", required=True, help=r"제목 앞에서부터 맞출 정규식, 예: '\[(검토|리뷰)'")
    a.add_argument("--label", help="보고서에 쓸 이름, 예: 검토")
    r = sub.add_parser("remove", help="더한 종류 지우기 (기본 종류를 바꾼 것이면 기본으로 돌아감)")
    r.add_argument("name")
    args = p.parse_args(argv)

    user = load_user_kinds()
    if args.cmd == "add":
        if args.name == OTHER:
            print("'other' is the leftover kind; it has no rule", file=sys.stderr)
            return 2
        try:
            re.compile(args.match)
        except re.error as e:
            print(f"bad --match: {e}", file=sys.stderr)
            return 2
        new = Kind(args.name, args.label or args.name, args.match)
        print(f"saved {args.name} -> {save_user_kinds([k for k in user if k.name != args.name] + [new])}")
    elif args.cmd == "remove":
        left = [k for k in user if k.name != args.name]
        if len(left) == len(user):
            default = args.name in {k.name for k in DEFAULT_KINDS}
            why = "a built-in kind (change it with 'kind add')" if default else "no such kind"
            print(f"{args.name}: {why}", file=sys.stderr)
            return 2
        save_user_kinds(left)
        print(f"removed {args.name}")
    else:
        mine = {k.name for k in user}
        for k in load_kinds():
            tag = "user" if k.name in mine else "built-in"
            extra = "  (tok/build uses this)" if k.name == BUILD else ""
            print(f"{k.name}\t{k.label}\t{k.match or '(the rest)'}\t{tag}{extra}")
        print(f"\nrules file: {kinds_path()}")
    return 0


def ingest_main(argv: list[str]) -> int:
    from .db import db_path, ingest

    p = argparse.ArgumentParser(
        prog="ccusage-lens ingest",
        description="기록의 사용량 숫자만 SQLite에 쌓는다(본문은 넣지 않음). 다시 돌려도 같은 message.id는 한 번. "
        "기본 위치: ~/.ccusage-lens/usage.db",
    )
    p.add_argument("--root", type=Path, default=None, help="기록 폴더 (기본 ~/.claude/projects)")
    p.add_argument("--project", help="프로젝트 폴더 이름 일부")
    p.add_argument("--db", type=Path, default=None, help="DB 파일 (기본 ~/.ccusage-lens/usage.db)")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    root = args.root or default_root()
    if not root.is_dir():
        print(f"not a folder: {root}", file=sys.stderr)
        return 2
    out = ingest(root, args.db, args.project)
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"files {out['files']}, responses read {out['read']:,}, new {out['added']:,}, "
              f"in db {out['in_db']:,}, days fixed {out['days_fixed']:,} -> {args.db or db_path()}")
    return 0


def serve_main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="ccusage-lens serve",
        description="웹 화면과 API를 띄운다(로컬 전용, 인증 없음). 필요: uv sync --extra web",
    )
    p.add_argument("--host", default="127.0.0.1", help="기본 127.0.0.1 (이 PC에서만)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--db", type=Path, default=None, help="DB 파일 (기본 ~/.ccusage-lens/usage.db)")
    p.add_argument("--root", type=Path, default=None, help="띄울 때 먼저 ingest할 기록 폴더 (기본 ~/.claude/projects)")
    p.add_argument("--no-ingest", action="store_true", help="띄울 때 기록을 읽어 넣지 않음")
    p.add_argument("--repo", type=Path, default=None, help="결과(커밋) 칸의 git 폴더 (기본: 기록으로 짐작)")
    p.add_argument("--demo", action="store_true", help="가짜 기록으로 (DB·기록을 읽지 않음)")
    p.add_argument("--no-network", action="store_true", help="GitHub Actions 결과를 부르지 않음 (캐시만)")
    args = p.parse_args(argv)
    try:
        import uvicorn

        from .web import create_app
    except ImportError:
        print("web extra not installed: uv sync --extra web  (or uvx --from 'ccusage-lens[web]' ...)",
              file=sys.stderr)
        return 2
    if not args.demo and not args.no_ingest:
        from .db import ingest

        root = args.root or default_root()
        if root.is_dir():
            out = ingest(root, args.db)
            print(f"ingest: new {out['added']:,}, in db {out['in_db']:,}, days fixed {out['days_fixed']:,}", file=sys.stderr)
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print(f"warning: listening on {args.host} with no login — anyone who can reach it sees your numbers",
              file=sys.stderr)
    app = create_app(db=args.db, demo=args.demo, repo=args.repo, network=not args.no_network)
    print(f"http://{args.host}:{args.port}", file=sys.stderr)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["ingest"]:
        return ingest_main(argv[1:])
    if argv[:1] == ["serve"]:
        return serve_main(argv[1:])
    if argv[:1] == ["bench"]:
        from .bench import main as bench_main

        return bench_main(argv[1:])
    if argv[:1] == ["kind"]:
        return kind_main(argv[1:])
    if argv[:1] == ["feedback"]:
        return feedback_main(argv[1:])
    if argv[:1] == ["analyze"]:
        return analyze_main(argv[1:])
    if argv[:1] == ["retro"]:
        return retro_main(argv[1:])
    if argv[:1] == ["rule"]:
        return rule_main(argv[1:])
    if argv[:1] == ["report"]:
        return report_main(argv[1:])
    if argv[:1] == ["commits"]:
        return commits_main(argv[1:])
    if argv[:1] == ["version"]:
        return version_main(argv[1:])
    if argv[:1] == ["compare"]:
        return compare_main(argv[1:])
    args = parse_args(argv)
    result = load(args)
    if result is None:
        return 2
    rows = group(result.records, args.by)
    top = max(0, args.top)
    print(to_json(result, args.by, rows, top) if args.json else to_table(result, args.by, rows, top))
    return 0


def run() -> None:
    """설치한 명령(ccusage-lens)의 진입점."""
    # 파이프로 넘길 때도 한글(커밋 종류 설명·이름)이 깨지지 않게
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
