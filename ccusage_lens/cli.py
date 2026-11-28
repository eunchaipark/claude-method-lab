"""명령줄: 사용량을 묶어 표나 JSON으로 낸다."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .reader import TOKEN_FIELDS, ScanResult, default_root, group, scan, totals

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
    p.add_argument("--since", type=date.fromisoformat, help="first local day, YYYY-MM-DD")
    p.add_argument("--until", type=date.fromisoformat, help="last local day, YYYY-MM-DD")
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
    out = args.out or default_report_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        render(result, since=args.since, until=args.until, project=args.project, commits=commits,
               versions=versions or None),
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
    a.add_argument("--since", type=date.fromisoformat, help="첫날 YYYY-MM-DD")
    a.add_argument("--until", type=date.fromisoformat, help="끝날 YYYY-MM-DD (비우면 오늘까지)")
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
            since=args.since.isoformat() if args.since else None,
            until=args.until.isoformat() if args.until else None,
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

        return [
            summarize(v, demo_result(v.since_date(), v.until_date(), v.project), demo_commits())
            for v in demo_versions()
        ]
    root = args.root or default_root()
    if not root.is_dir():
        print(f"not a folder: {root} (try --demo)", file=sys.stderr)
        return None
    rows = []
    for v in load_versions():
        result = scan(root, since=v.since_date(), until=v.until_date(), project=v.project)
        from .outcome import guess_repo

        repo = Path(v.repo) if v.repo else guess_repo(result)
        commits = load_commits(repo) if repo else None
        rows.append(summarize(v, result, commits))
    return rows


def compare_table(rows: list[dict]) -> str:
    from .outcome import kind_keys

    # 어느 버전에서든 한 번이라도 나온 종류만 칸으로 (종류가 늘어도 표가 따라 늘어난다)
    names: list[str] = []
    for r in rows:
        c = r["commits"] or {}
        names += [k for k in kind_keys(c) if k not in ("lines_added", "lines_deleted") and c[k] and k not in names]
    head = ["version", "days", "tokens", "tok/day", "subagent%", "commits", *(f"{k}%" for k in names), "tok/build"]

    def share(part, whole) -> str:
        return f"{100 * part / whole:.0f}%" if whole else "-"

    body = []
    for r in rows:
        c = r["commits"] or {}
        body.append([
            r["name"], str(r["active_days"]), _fmt(r["tokens"]), _fmt(r["tokens_per_day"]),
            share(r["subagent_tokens"], r["tokens"]), str(c.get("commits", "-")),
            *(share(c.get(k, 0), c.get("commits", 0)) for k in names),
            _fmt(r.get("tokens_per_build_commit")),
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
    args = p.parse_args(argv)
    rows = version_rows(args)
    if rows is None:
        return 2
    if not rows:
        print("no versions yet. add one: ccusage-lens version add v1 --since YYYY-MM-DD --note '...'")
        return 0
    print(json.dumps({"versions": rows}, ensure_ascii=False, indent=2) if args.json else compare_table(rows))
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


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["kind"]:
        return kind_main(argv[1:])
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
