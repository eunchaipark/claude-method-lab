"""같은 숫자를 그래프가 든 HTML 한 파일로 만든다. 외부 스크립트·글꼴 없음, 서버 없음.

넣는 것은 숫자·에이전트 이름·날짜·프로젝트 폴더 이름뿐이다. 글은 모두 이스케이프한다.
"""

from __future__ import annotations

from datetime import date, datetime
from html import escape

from .reader import MAIN_AGENT, ScanResult, group, totals

# 쌓는 순서 = 범례 순서. 가장 큰 캐시 읽기를 바닥(왼쪽)에 둔다.
SERIES = (
    ("cache_read_input_tokens", "Cache read", "--s1"),
    ("cache_creation_input_tokens", "Cache write", "--s2"),
    ("output_tokens", "Output", "--s3"),
    ("input_tokens", "Input", "--s4"),
)
MAX_AGENT_ROWS = 12

CSS = """
:root {
  color-scheme: light;
  --bg: #fcfcfb; --card: #ffffff; --ink: #0b0b0b; --ink2: #52514e; --muted: #6f6d68;
  --grid: #e1e0d9; --ring: rgba(11,11,11,0.10); --track: #f0efec;
  --s1: #2a78d6; --s2: #eb6834; --s3: #1baf7a; --s4: #eda100;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --bg: #1a1a19; --card: #222220; --ink: #f0efec; --ink2: #c3c2b7; --muted: #a09f98;
    --grid: #2c2c2a; --ring: rgba(255,255,255,0.10); --track: #2c2c2a;
    --s1: #3987e5; --s2: #d95926; --s3: #199e70; --s4: #c98500;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --bg: #1a1a19; --card: #222220; --ink: #f0efec; --ink2: #c3c2b7; --muted: #a09f98;
  --grid: #2c2c2a; --ring: rgba(255,255,255,0.10); --track: #2c2c2a;
  --s1: #3987e5; --s2: #d95926; --s3: #199e70; --s4: #c98500;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", "Malgun Gothic", sans-serif; }
main { max-width: 960px; margin: 0 auto; padding: 24px 16px 48px; }
h1 { font-size: 22px; margin: 0 0 4px; }
h2 { font-size: 17px; margin: 0 0 4px; }
.sub { color: var(--ink2); margin: 0 0 20px; font-size: 13px; }
.card { background: var(--card); border: 1px solid var(--ring); border-radius: 10px;
  padding: 16px; margin: 0 0 16px; min-width: 0; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px;
  margin: 0 0 16px; }
.tile { background: var(--card); border: 1px solid var(--ring); border-radius: 10px; padding: 14px 16px; }
.tile .label { color: var(--ink2); font-size: 13px; }
.tile .value { font-size: 28px; font-weight: 600; font-variant-numeric: tabular-nums; }
.tile .note { color: var(--muted); font-size: 12px; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 8px 0 12px; font-size: 13px;
  color: var(--ink2); padding: 0; list-style: none; }
.legend li { display: flex; align-items: center; gap: 6px; }
.sw { width: 12px; height: 12px; border-radius: 3px; display: inline-block; }
.rows { display: grid; gap: 10px; }
.row .head { display: flex; justify-content: space-between; gap: 8px; font-size: 13px; }
.row .name { overflow-wrap: anywhere; }
.row .num { color: var(--ink2); font-variant-numeric: tabular-nums; white-space: nowrap; }
.row svg { display: block; width: 100%; height: 14px; overflow: visible; }
.row rect.seg:hover { opacity: 0.8; }
.rows:hover .row:not(:hover) { opacity: 0.55; }
.table-wrap { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-size: 13px; font-variant-numeric: tabular-nums; }
th, td { padding: 6px 8px; border-bottom: 1px solid var(--grid); white-space: nowrap; }
th { text-align: right; color: var(--ink2); font-weight: 600; }
th:first-child, td:first-child { text-align: left; }
td { text-align: right; }
tfoot td { font-weight: 600; border-bottom: 0; }
.foot { color: var(--muted); font-size: 12px; }
@media (max-width: 560px) {
  .hide-narrow { display: none; } .tile .value { font-size: 24px; }
  table { font-size: 12px; } th, td { padding: 5px 3px; } .card { padding: 14px 12px; }
}
"""


def compact(n: int) -> str:
    for size, unit in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if abs(n) >= size:
            return f"{n / size:.1f}{unit}"
    return f"{n:,}"


def pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "-"


def _bar(row: dict, scale: int, clip_id: str) -> str:
    """한 줄 막대: 네 토큰을 쌓은 SVG. x·폭은 %로 써서 화면 폭에 맞게 늘고 준다."""
    total = row["total"]
    if not total or not scale:
        return '<svg aria-hidden="true"></svg>'
    full = 100 * total / scale
    parts, gaps, x = [], [], 0.0
    for key, label, var in SERIES:
        v = row[key]
        if not v:
            continue
        w = 100 * v / scale
        tip = f"{escape(row['key'])} · {label}: {v:,} ({pct(v, total)})"
        parts.append(
            f'<rect class="seg" x="{x:.4f}%" y="0" width="{w:.4f}%" height="14" '
            f'fill="var({var})"><title>{tip}</title></rect>'
        )
        x += w
        if x < full - 0.01:
            gaps.append(f'<rect x="{x:.4f}%" y="0" width="2" height="14" fill="var(--card)" '
                        'transform="translate(-1 0)"/>')
    return (
        f'<svg role="img" aria-label="{escape(row["key"])}: {total:,} tokens">'
        f'<defs><clipPath id="{clip_id}"><rect x="0" y="0" width="{full:.4f}%" height="14" rx="4"/>'
        f"</clipPath></defs>"
        f'<rect x="0" y="0" width="100%" height="14" rx="4" fill="var(--track)"/>'
        f'<g clip-path="url(#{clip_id})">{"".join(parts)}{"".join(gaps)}</g></svg>'
    )


def _bars(rows: list[dict], prefix: str, grand: int) -> str:
    scale = max((r["total"] for r in rows), default=0)
    out = []
    for i, r in enumerate(rows):
        out.append(
            '<div class="row"><div class="head">'
            f'<span class="name">{escape(r["key"])}</span>'
            f'<span class="num">{compact(r["total"])} · {pct(r["total"], grand)}</span></div>'
            f"{_bar(r, scale, f'{prefix}{i}')}</div>"
        )
    return f'<div class="rows">{"".join(out)}</div>'


def _legend() -> str:
    items = "".join(
        f'<li><span class="sw" style="background:var({var})"></span>{label}</li>'
        for _, label, var in SERIES
    )
    return f'<ul class="legend">{items}</ul>'


def _fold(rows: list[dict], limit: int) -> list[dict]:
    if len(rows) <= limit:
        return rows
    rest = rows[limit - 1 :]
    return rows[: limit - 1] + [{"key": f"other ({len(rest)})", **totals(rest)}]


def _table(rows: list[dict], first: str) -> str:
    t = totals(rows)
    head = (
        f"<tr><th>{escape(first)}</th><th class=\"hide-narrow\">msgs</th>"
        "<th class=\"hide-narrow\">input</th><th>output</th><th class=\"hide-narrow\">cache write</th>"
        "<th class=\"hide-narrow\">cache read</th><th>total</th><th>%</th></tr>"
    )

    def tr(key: str, r: dict, tag: str = "td") -> str:
        cells = [
            (r["messages"], True), (r["input_tokens"], True), (r["output_tokens"], False),
            (r["cache_creation_input_tokens"], True), (r["cache_read_input_tokens"], True),
            (r["total"], False),
        ]
        tds = "".join(
            f'<{tag}{" class=\"hide-narrow\"" if hide else ""}>{v:,}</{tag}>' for v, hide in cells
        )
        return f"<tr><{tag}>{escape(key)}</{tag}>{tds}<{tag}>{pct(r['total'], t['total'])}</{tag}></tr>"

    body = "".join(tr(r["key"], r) for r in rows)
    return (
        f'<div class="table-wrap"><table><thead>{head}</thead><tbody>{body}</tbody>'
        f"<tfoot>{tr('TOTAL', t)}</tfoot></table></div>"
    )


def render(
    result: ScanResult,
    since: date | None = None,
    until: date | None = None,
    project: str | None = None,
    generated: datetime | None = None,
) -> str:
    agents = group(result.records, "agent")
    days = group(result.records, "day")
    t = totals(agents)
    grand = t["total"]
    sub = sum(r["total"] for r in agents if r["key"] != MAIN_AGENT)
    first_day = days[0]["key"] if days else "-"
    last_day = days[-1]["key"] if days else "-"
    period = f"{since or first_day} – {until or last_day}"
    scope = f"project contains “{escape(project)}”" if project else "all projects"
    s = result.stats
    gen = (generated or datetime.now().astimezone()).strftime("%Y-%m-%d %H:%M")

    if result.records:
        charts = f"""
<section class="card"><h2>By agent</h2>
<p class="sub">Each bar stacks the four token kinds. "main" is work outside subagents. Hover a segment for its number.</p>
{_legend()}{_bars(_fold(agents, MAX_AGENT_ROWS), "a", grand)}</section>
<section class="card"><h2>By day</h2>
<p class="sub">Local dates.</p>
{_legend()}{_bars(days, "d", grand)}</section>
<section class="card"><h2>Table — by agent</h2>{_table(agents, "agent")}</section>
<section class="card"><h2>Table — by day</h2>{_table(days, "day")}</section>"""
    else:
        charts = '<section class="card"><p>No usage found for this filter.</p></section>'

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Claude Code usage</title>
<style>{CSS}</style></head>
<body><main>
<h1>Claude Code usage</h1>
<p class="sub">{escape(period)} · {scope} · generated {gen}</p>
<div class="tiles">
<div class="tile"><div class="label">Total tokens</div><div class="value">{compact(grand)}</div>
<div class="note">{grand:,} · {t["messages"]:,} responses</div></div>
<div class="tile"><div class="label">Subagent share</div><div class="value">{pct(sub, grand)}</div>
<div class="note">{sub:,} tokens outside main</div></div>
<div class="tile"><div class="label">Cache read share</div><div class="value">{pct(t["cache_read_input_tokens"], grand)}</div>
<div class="note">{t["cache_read_input_tokens"]:,} tokens</div></div>
</div>
{charts}
<p class="foot">files {s.files} · lines {s.lines:,} · broken lines skipped {s.broken_lines} ·
duplicate message.id skipped {s.duplicate_lines:,}. Numbers only — no message text is included.</p>
</main></body></html>
"""
