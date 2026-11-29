"""같은 숫자를 그래프가 든 HTML 한 파일로 만든다. 외부 스크립트·글꼴 없음, 서버 없음.

넣는 것은 숫자·에이전트 이름·날짜·프로젝트 폴더 이름뿐이다. 글은 모두 이스케이프한다.
"""

from __future__ import annotations

from datetime import date, datetime
from html import escape

from .gitlog import Commit
from .kinds import BUILD, OTHER, load_kinds
from .analyze import METRICS
from .feedback import BY
from .outcome import join, kind_keys
from .reader import MAIN_AGENT, ScanResult, fmt_bound, group, totals

# 쌓는 순서 = 범례 순서. 가장 큰 캐시 읽기를 바닥(왼쪽)에 둔다.
SERIES = (
    ("cache_read_input_tokens", "캐시 읽기", "--s1"),
    ("cache_creation_input_tokens", "캐시 쓰기", "--s2"),
    ("output_tokens", "출력", "--s3"),
    ("input_tokens", "입력", "--s4"),
)
# 커밋 종류 색: 종류가 늘면 차례로 돌려 쓴다. "그 밖"은 늘 회색.
KIND_COLORS = ("--k1", "--k2", "--k3", "--k4", "--k6", "--k7", "--k8")


def kind_series(names: list[str]) -> list[tuple[str, str, str]]:
    """종류 이름 → (칸 이름, 보고서 이름, 색). 이름표는 kinds 규칙에서."""
    labels = {k.name: k.label for k in load_kinds()}
    out, i = [], 0
    for n in names:
        if n == OTHER:
            out.append((n, labels.get(n, n), "--k5"))
        else:
            out.append((n, labels.get(n, n), KIND_COLORS[i % len(KIND_COLORS)]))
            i += 1
    return out


MAX_AGENT_ROWS = 12

CSS = """
:root {
  color-scheme: light;
  --bg: #fcfcfb; --card: #ffffff; --ink: #0b0b0b; --ink2: #52514e; --muted: #6f6d68;
  --grid: #e1e0d9; --ring: rgba(11,11,11,0.10); --track: #f0efec;
  --s1: #2a78d6; --s2: #eb6834; --s3: #1baf7a; --s4: #eda100;
  --k1: #e87ba4; --k2: #008300; --k3: #6250d6; --k4: #e34948; --k5: #898781;
  --k6: #0f8b8d; --k7: #9a6700; --k8: #b5468b;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --bg: #1a1a19; --card: #222220; --ink: #f0efec; --ink2: #c3c2b7; --muted: #a09f98;
    --grid: #2c2c2a; --ring: rgba(255,255,255,0.10); --track: #2c2c2a;
    --s1: #3987e5; --s2: #d95926; --s3: #199e70; --s4: #c98500;
    --k1: #d55181; --k2: #0ca30c; --k3: #9085e9; --k4: #e66767; --k5: #898781;
  --k6: #2aa9ab; --k7: #d29b2a; --k8: #d36fae;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --bg: #1a1a19; --card: #222220; --ink: #f0efec; --ink2: #c3c2b7; --muted: #a09f98;
  --grid: #2c2c2a; --ring: rgba(255,255,255,0.10); --track: #2c2c2a;
  --s1: #3987e5; --s2: #d95926; --s3: #199e70; --s4: #c98500;
  --k1: #d55181; --k2: #0ca30c; --k3: #9085e9; --k4: #e66767; --k5: #898781;
  --k6: #2aa9ab; --k7: #d29b2a; --k8: #d36fae;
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
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 16px; }
.pair .cap, .vnote { color: var(--muted); font-size: 11px; }
.vnote { font-size: 12px; margin: 0 0 2px; }
@media (max-width: 560px) { .pair { grid-template-columns: 1fr; } }
.table-wrap { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-size: 13px; font-variant-numeric: tabular-nums; }
th, td { padding: 6px 8px; border-bottom: 1px solid var(--grid); white-space: nowrap; }
th { text-align: right; color: var(--ink2); font-weight: 600; }
th:first-child, td:first-child { text-align: left; }
td { text-align: right; }
tfoot td { font-weight: 600; border-bottom: 0; }
.foot { color: var(--muted); font-size: 12px; }
nav.menu { position: sticky; top: 0; z-index: 2; background: var(--bg); margin: 0 -16px 16px; padding: 8px 16px;
  border-bottom: 1px solid var(--grid); display: flex; flex-wrap: wrap; gap: 6px; }
nav.menu a { color: var(--ink); text-decoration: none; font-size: 13px; padding: 4px 10px; border-radius: 999px;
  border: 1px solid var(--ring); background: var(--card); }
nav.menu a:hover, nav.menu a:focus-visible { border-color: var(--s1); outline: none; }
section[id], .tiles[id] { scroll-margin-top: 56px; }
code { font-size: 12px; }
.tl { list-style: none; margin: 0; padding: 0; }
.tl > li { position: relative; padding: 0 0 16px 20px; border-left: 2px solid var(--grid); margin-left: 6px; }
.tl > li:last-child { border-left-color: transparent; }
.tl > li::before { content: ""; position: absolute; left: -7px; top: 4px; width: 12px; height: 12px;
  border-radius: 50%; background: var(--card); border: 2px solid var(--s1); }
.tl h3 { font-size: 15px; margin: 0; }
.fbs { list-style: none; margin: 8px 0 0; padding: 0; display: grid; gap: 8px; }
.fb { border: 1px solid var(--ring); border-radius: 8px; padding: 8px 10px; font-size: 13px; overflow-wrap: anywhere; }
.who { font-size: 11px; font-weight: 600; padding: 1px 7px; border-radius: 999px; margin-right: 4px; }
.who.user { background: var(--s1); color: #fff; }
.who.claude { background: var(--k3); color: #fff; }
.chip { font-size: 11px; color: var(--ink2); border: 1px solid var(--ring); border-radius: 999px; padding: 0 6px;
  margin-right: 4px; }
.ev { color: var(--muted); font-size: 11px; margin-top: 2px; }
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


def _bar(
    row: dict, scale: int, clip_id: str, series=SERIES, total_key: str = "total", unit: str = "토큰"
) -> str:
    """한 줄 막대: 종류별로 쌓은 SVG. x·폭은 %로 써서 화면 폭에 맞게 늘고 준다."""
    total = row[total_key]
    if not total or not scale:
        return '<svg aria-hidden="true"></svg>'
    full = 100 * total / scale
    parts, gaps, x = [], [], 0.0
    for key, label, var in series:
        v = row[key]
        if not v:
            continue
        w = 100 * v / scale
        tip = f"{escape(row['key'])} · {escape(label)}: {v:,} ({pct(v, total)})"
        parts.append(
            f'<rect class="seg" x="{x:.4f}%" y="0" width="{w:.4f}%" height="14" '
            f'fill="var({var})"><title>{tip}</title></rect>'
        )
        x += w
        if x < full - 0.01:
            gaps.append(f'<rect x="{x:.4f}%" y="0" width="2" height="14" fill="var(--card)" '
                        'transform="translate(-1 0)"/>')
    return (
        f'<svg role="img" aria-label="{escape(row["key"])}: {total:,} {unit}">'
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


def _legend(series=SERIES) -> str:
    items = "".join(
        f'<li><span class="sw" style="background:var({var})"></span>{escape(label)}</li>'
        for _, label, var in series
    )
    return f'<ul class="legend">{items}</ul>'


def _fold(rows: list[dict], limit: int) -> list[dict]:
    if len(rows) <= limit:
        return rows
    rest = rows[limit - 1 :]
    return rows[: limit - 1] + [{"key": f"그 밖 ({len(rest)})", **totals(rest)}]


def _table(rows: list[dict], first: str) -> str:
    t = totals(rows)
    head = (
        f"<tr><th>{escape(first)}</th><th class=\"hide-narrow\">응답</th>"
        "<th class=\"hide-narrow\">입력</th><th>출력</th><th class=\"hide-narrow\">캐시 쓰기</th>"
        "<th class=\"hide-narrow\">캐시 읽기</th><th>합계</th><th>%</th></tr>"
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
        f"<tfoot>{tr('합계', t)}</tfoot></table></div>"
    )


def _results(result: ScanResult, commits: list[Commit], days: list[dict], since, until) -> str:
    """결과 칸: 날짜별 토큰 막대와 커밋 막대를 나란히(축은 따로), 종류별 표."""
    rows, total = join(result.records, commits, "day", since, until)
    series = kind_series(kind_keys(total))
    tok_by_day = {d["key"]: d for d in days}
    tok_scale = max((d["total"] for d in days), default=0)
    com_scale = max((r["commits"] for r in rows), default=0)
    out = []
    for i, r in enumerate(rows):
        d = tok_by_day.get(r["key"], {"key": r["key"], "total": 0})
        out.append(
            '<div class="row"><div class="head">'
            f'<span class="name">{escape(r["key"])}</span>'
            f'<span class="num">{compact(r["tokens"])} 토큰 · 커밋 {r["commits"]}개</span></div>'
            '<div class="pair">'
            f'<div><div class="cap">토큰</div>{_bar(d, tok_scale, f"rt{i}")}</div>'
            f'<div><div class="cap">커밋</div>'
            f'{_bar(r, com_scale, f"rc{i}", series, "commits", "커밋")}</div>'
            "</div></div>"
        )
    lines = total["lines_added"] + total["lines_deleted"]
    per_build = total["tokens_per_build_commit"]
    per_lines = total["tokens_per_1k_lines"]
    kinds = "".join(
        f"<tr><td>{escape(label)}</td><td>{total[k]:,}</td><td>{pct(total[k], total['commits'])}</td></tr>"
        for k, label, _ in series
    )
    day_rows = "".join(
        f"<tr><td>{escape(r['key'])}</td><td>{r['tokens']:,}</td><td>{r['commits']}</td>"
        f"<td>{r.get(BUILD, 0)}</td><td class=\"hide-narrow\">{r['lines_added']:,}</td>"
        f"<td class=\"hide-narrow\">{r['lines_deleted']:,}</td>"
        f"<td>{compact(r['tokens_per_build_commit']) if r['tokens_per_build_commit'] else '-'}</td></tr>"
        for r in rows
    )
    return f"""
<section class="card" id="results"><h2>결과 — git 커밋</h2>
<p class="sub">같은 날의 커밋(모든 브랜치·태그). 종류는 제목 앞부분 규칙으로만 나눈다(<code>ccusage-lens kind list</code>).
토큰과 커밋은 눈금이 따로다.</p>
<div class="tiles">
<div class="tile"><div class="label">커밋</div><div class="value">{total["commits"]:,}</div>
<div class="note">{total.get(BUILD, 0)} {escape(dict((k, l) for k, l, _ in series).get(BUILD, BUILD))} · +{total["lines_added"]:,} / −{total["lines_deleted"]:,}줄</div></div>
<div class="tile"><div class="label">만들기 커밋 1개당 토큰</div>
<div class="value">{compact(per_build) if per_build else "-"}</div><div class="note">종류가 build(만들기)인 커밋으로 나눔</div></div>
<div class="tile"><div class="label">바뀐 줄 1천 줄당 토큰</div>
<div class="value">{compact(per_lines) if per_lines else "-"}</div>
<div class="note">더한+뺀 줄 {lines:,} (큰 삭제가 있으면 낮아짐)</div></div>
</div>
{_legend()}{_legend(series)}<div class="rows">{"".join(out)}</div></section>
<section class="card"><h2>표 — 종류별 커밋</h2><div class="table-wrap"><table>
<thead><tr><th>종류</th><th>커밋</th><th>%</th></tr></thead><tbody>{kinds}</tbody>
<tfoot><tr><td>합계</td><td>{total["commits"]:,}</td><td>100.0%</td></tr></tfoot></table></div></section>
<section class="card"><h2>표 — 날짜별 토큰과 커밋</h2><div class="table-wrap"><table>
<thead><tr><th>날짜</th><th>토큰</th><th>커밋</th><th>만들기</th><th class="hide-narrow">+줄</th>
<th class="hide-narrow">−줄</th><th>만들기 1개당</th></tr></thead><tbody>{day_rows}</tbody></table></div></section>"""


AGENT_COLORS = ("--s1", "--k3", "--s3", "--s4", "--k1", "--k4")


def _versions(rows: list[dict]) -> str:
    """방법론 버전 비교: 버전마다 토큰이 어느 에이전트로 갔나(100% 막대)와 커밋 종류, 숫자 표."""
    totals_by_agent: dict[str, int] = {}
    for r in rows:
        for k, v in r["agents"].items():
            totals_by_agent[k] = totals_by_agent.get(k, 0) + v
    named = sorted(totals_by_agent, key=lambda k: (k != MAIN_AGENT, -totals_by_agent[k]))[: len(AGENT_COLORS) - 1]
    series = [(f"a:{k}", k, AGENT_COLORS[i]) for i, k in enumerate(named)] + [("a:(other)", "그 밖", "--k5")]
    knames: list[str] = []
    for r in rows:
        for k in kind_keys(r["commits"] or {}):
            if k not in knames:
                knames.append(k)
    kseries = kind_series([k for k in knames if k != OTHER] + [OTHER])
    out, table = [], []
    for i, r in enumerate(rows):
        bar_row = {"key": r["name"], "total": r["tokens"]}
        for k, v in r["agents"].items():
            key = f"a:{k}" if k in named else "a:(other)"
            bar_row[key] = bar_row.get(key, 0) + v
        for key, _, _ in series:
            bar_row.setdefault(key, 0)
        c = r["commits"]
        kinds = ""
        if c and c["commits"]:
            krow = {"key": r["name"], **{k: 0 for k, _, _ in kseries}, **c}
            kinds = f'<div><div class="cap">커밋 종류 ({c["commits"]}개)</div>{_bar(krow, c["commits"], f"vk{i}", kseries, "commits", "커밋")}</div>'
        period = f'{r["since"] or r["first_day"] or "…"} ~ {r["until"] or r["last_day"] or "…"}'
        per_build = r.get("tokens_per_build_commit")
        out.append(
            '<div class="row"><div class="head">'
            f'<span class="name"><b>{escape(r["name"])}</b> · {escape(period)}</span>'
            f'<span class="num">{compact(r["tokens"])} 토큰 · 하루 {compact(r["tokens_per_day"] or 0)}</span></div>'
            + (f'<div class="vnote">{escape(r["note"])}</div>' if r["note"] else "")
            + '<div class="pair">'
            f'<div><div class="cap">에이전트별 몫</div>{_bar(bar_row, r["tokens"], f"va{i}", series)}</div>'
            f"{kinds}</div></div>"
        )
        table.append(
            f"<tr><td>{escape(r['name'])}</td><td class=\"hide-narrow\">{r['active_days']}</td><td>{compact(r['tokens'])}</td>"
            f"<td class=\"hide-narrow\">{compact(r['tokens_per_day'] or 0)}</td>"
            f"<td>{pct(r['subagent_tokens'], r['tokens'])}</td>"
            f"<td class=\"hide-narrow\">{c['commits'] if c else '-'}</td>"
            f"<td class=\"hide-narrow\">{pct(c.get(BUILD, 0), c['commits']) if c else '-'}</td>"
            f"<td>{compact(per_build) if per_build else '-'}</td></tr>"
        )
    return f"""
<section class="card" id="versions"><h2>방법론 버전 비교</h2>
<p class="sub">버전마다 토큰이 어느 에이전트로 갔고, 그동안 어떤 커밋이 나왔나. 막대는 버전마다 100%.</p>
{_legend(series)}{_legend(kseries)}<div class="rows">{"".join(out)}</div>
<div class="table-wrap" style="margin-top:12px"><table><thead><tr><th>버전</th><th class="hide-narrow">일한 날</th><th>토큰</th>
<th class="hide-narrow">하루 평균</th><th>하위 에이전트</th><th class="hide-narrow">커밋</th><th class="hide-narrow">만들기</th>
<th>만들기 1개당</th></tr></thead><tbody>{"".join(table)}</tbody></table></div></section>"""


def _ev_text(ev: dict | None) -> str:
    if not ev or "metric" not in ev:
        return ""
    v = ev.get("value")
    if isinstance(v, float) and v <= 1.5 and ev["metric"].endswith("_share"):
        shown = f"{100 * v:.1f}%"
        th = f"{100 * ev.get('threshold', 0):.0f}%"
    elif isinstance(v, (int, float)):
        shown = f"{v:.2f}" if isinstance(v, float) and v < 100 else compact(round(v))
        th = str(ev.get("threshold"))
    else:
        return ""
    name = METRICS.get(ev["metric"], ev["metric"])
    return f"근거: {name} = {shown} (기준 {ev.get('op', '')} {th})"


def _fb_item(who: str, tags: list[str], text: str, ev: dict | None, when: str = "", auto: bool = False) -> str:
    label = BY.get(who, who) + (" · 자동" if auto else "")
    chips = "".join(f'<span class="chip">#{escape(t)}</span>' for t in tags)
    meta = " · ".join(escape(x) for x in (_ev_text(ev), when) if x)
    return (f'<li class="fb"><span class="who {"claude" if who == "claude" else "user"}">{escape(label)}</span>'
            f'{chips}{escape(text)}' + (f'<div class="ev">{meta}</div>' if meta else "")
            + "</li>")


def _overlaps(f, since: str | None, until: str | None) -> bool:
    if not (f.since or f.until):
        return False
    # 날짜 앞 10자로 견준다(버전 경계에 시각이 붙어도 그날 적은 피드백은 겹친 것으로)
    since, until = since and since[:10], until and until[:10]
    return not ((until and f.since and f.since[:10] > until) or (since and f.until and f.until[:10] < since))


def _feedback(versions: list[dict] | None, feedback: list, period_findings: list[dict], period: str) -> str:
    """피드백 칸: 버전(또는 이 기간) 타임라인 위에 사용자·Claude 피드백과 근거 숫자."""
    groups, used = [], set()
    if versions:
        for r in versions:
            mine = [f for f in feedback if f.version == r["name"]
                    or (f.version is None and _overlaps(f, r["since"], r["until"]))]
            used.update(f.id for f in mine)
            span = f'{r["since"] or r["first_day"] or "…"} ~ {r["until"] or r["last_day"] or "…"}'
            groups.append((r["name"], span, r["note"], r.get("findings") or [], mine))
        rest = [f for f in feedback if f.id not in used]
        if rest:
            groups.append(("버전 밖", "", "", [], rest))
    else:
        groups.append(("이 기간", period, "", period_findings, feedback))
    lis = []
    for name, span, note, findings, items in groups:
        saved_rules = {(f.evidence or {}).get("rule") for f in items if f.by == "claude"}
        rows = [_fb_item(f.by, f.tags, f.text, f.evidence, f.created) for f in items]
        rows += [_fb_item("claude", [x["tag"]], x["text"], x["evidence"], auto=True)
                 for x in findings if x["rule"] not in saved_rules]
        body = "".join(rows) or '<li class="fb">아직 피드백이 없다.</li>'
        lis.append(
            f'<li><h3>{escape(name)}</h3><div class="ev">{escape(span)}'
            + (f" · {escape(note)}" if note else "") + f'</div><ul class="fbs">{body}</ul></li>'
        )
    return f"""
<section class="card" id="feedback"><h2>피드백</h2>
<p class="sub">사용자와 Claude가 적은 피드백, 그리고 숫자를 규칙에 대 본 자동 분석(Claude · 자동).
더하기: <code>ccusage-lens feedback add "…" --version 이름</code>, 저장: <code>ccusage-lens analyze --each-version --save</code></p>
<ul class="tl">{"".join(lis)}</ul></section>"""


def _menu(items: list[tuple[str, str]]) -> str:
    """위쪽 메뉴: 칸으로 건너뛰는 링크. 있는 칸만 보인다."""
    links = "".join(f'<a href="#{i}">{escape(label)}</a>' for i, label in items)
    return f'<nav class="menu" aria-label="칸 메뉴">{links}</nav>'


def render(
    result: ScanResult,
    since: date | None = None,
    until: date | None = None,
    project: str | None = None,
    generated: datetime | None = None,
    commits: list[Commit] | None = None,
    versions: list[dict] | None = None,
    feedback: list | None = None,
    period_findings: list[dict] | None = None,
) -> str:
    agents = group(result.records, "agent")
    days = group(result.records, "day")
    t = totals(agents)
    grand = t["total"]
    sub = sum(r["total"] for r in agents if r["key"] != MAIN_AGENT)
    first_day = days[0]["key"] if days else "-"
    last_day = days[-1]["key"] if days else "-"
    period = f"{fmt_bound(since) or first_day} – {fmt_bound(until) or last_day}"
    scope = f"프로젝트 이름에 “{escape(project)}” 포함" if project else "모든 프로젝트"
    s = result.stats
    gen = (generated or datetime.now().astimezone()).strftime("%Y-%m-%d %H:%M")

    if result.records:
        charts = f"""
<section class="card" id="agents"><h2>에이전트별</h2>
<p class="sub">막대마다 토큰 네 종류를 쌓았다. "main"은 하위 에이전트 밖(메인 대화)의 일. 칸에 마우스를 올리면 숫자가 나온다.</p>
{_legend()}{_bars(_fold(agents, MAX_AGENT_ROWS), "a", grand)}</section>
<section class="card" id="days"><h2>날짜별</h2>
<p class="sub">이 PC 시간대 날짜.</p>
{_legend()}{_bars(days, "d", grand)}</section>
<section class="card" id="tables"><h2>표 — 에이전트별</h2>{_table(agents, "에이전트")}</section>
<section class="card"><h2>표 — 날짜별</h2>{_table(days, "날짜")}</section>"""
    else:
        charts = '<section class="card"><p>이 조건에 맞는 사용 기록이 없다.</p></section>'
    if commits is not None:
        charts += _results(result, commits, days, since, until)
    show_fb = bool(feedback or period_findings or any(r.get("findings") for r in versions or []))
    if show_fb:
        charts = _feedback(versions, feedback or [], period_findings or [], period) + charts
    if versions:
        charts = _versions(versions) + charts
    menu = [("summary", "요약")]
    menu += [("versions", "버전 비교")] if versions else []
    menu += [("feedback", "피드백")] if show_fb else []
    menu += [("agents", "에이전트"), ("days", "날짜")] if result.records else []
    menu += [("results", "결과")] if commits is not None else []
    menu += [("tables", "표")] if result.records else []

    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Claude Code 사용량</title>
<style>{CSS}</style></head>
<body><main>
<h1>Claude Code 사용량</h1>
<p class="sub">{escape(period)} · {scope} · 만든 때 {gen}</p>
{_menu(menu)}
<div class="tiles" id="summary">
<div class="tile"><div class="label">총 토큰</div><div class="value">{compact(grand)}</div>
<div class="note">{grand:,} · 응답 {t["messages"]:,}개</div></div>
<div class="tile"><div class="label">하위 에이전트 몫</div><div class="value">{pct(sub, grand)}</div>
<div class="note">main 밖 {sub:,} 토큰</div></div>
<div class="tile"><div class="label">캐시 읽기 몫</div><div class="value">{pct(t["cache_read_input_tokens"], grand)}</div>
<div class="note">{t["cache_read_input_tokens"]:,} 토큰</div></div>
</div>
{charts}
<p class="foot">파일 {s.files} · 줄 {s.lines:,} · 건너뛴 깨진 줄 {s.broken_lines} ·
같은 message.id라 건너뛴 줄 {s.duplicate_lines:,}. 숫자만 담았다 — 대화 본문은 넣지 않는다.</p>
</main></body></html>
"""
