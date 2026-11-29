// 방법론 구조 그림: 버전마다 칸(사람·세션·에이전트·문서·갈림)과 화살표를 손으로 쓴 SVG로 그리고,
// 칸마다 그 버전의 토큰 몫을 DB에서 읽어 붙인다. 칸·화살표·에이전트 대응은 ~/.ccusage-lens/structure.json.
import { useEffect, useState, type KeyboardEvent } from "react";
import { api, type Breakdown, type DEdge, type Diagram, type DNode, type VersionRow } from "./api";
import { Bar } from "./Bar";
import { RetroPanel } from "./Retro";
import { amount, pct } from "./format";
import { agentName, W } from "./words";

type Pt = [number, number];

// 칸 안인가 (마름모는 마름모로, 나머지는 네모로 본다)
function inside(n: DNode, [x, y]: Pt): boolean {
  const dx = Math.abs(x - n.x) / (n.w / 2);
  const dy = Math.abs(y - n.y) / (n.h / 2);
  return n.shape === "diamond" ? dx + dy <= 1 : dx <= 1 && dy <= 1;
}

// from(칸 안의 점)에서 toward 쪽으로 가다 칸 테두리를 나가는 점 (이분 탐색이라 모양에 상관없다)
function exit(n: DNode, from: Pt, toward: Pt): Pt {
  const d: Pt = [toward[0] - from[0], toward[1] - from[1]];
  const len = Math.hypot(d[0], d[1]) || 1;
  let lo = 0;
  let hi = (n.w + n.h) / len;
  for (let i = 0; i < 24; i++) {
    const mid = (lo + hi) / 2;
    if (inside(n, [from[0] + d[0] * mid, from[1] + d[1] * mid])) lo = mid;
    else hi = mid;
  }
  return [from[0] + d[0] * lo, from[1] + d[1] * lo];
}

function edgePoints(e: DEdge, a: DNode, b: DNode): Pt[] {
  const [ox, oy] = e.offset ?? [0, 0];
  const ca: Pt = [a.x + ox, a.y + oy];
  const cb: Pt = [b.x + ox, b.y + oy];
  const via = e.via ?? [];
  const start = exit(a, ca, via[0] ?? cb);
  const end = exit(b, cb, via[via.length - 1] ?? ca);
  return [start, ...via, end];
}

function lines(label: string): string[] {
  return label.split("\n");
}

function Shape({ n }: { n: DNode }) {
  const x = n.x - n.w / 2;
  const y = n.y - n.h / 2;
  switch (n.shape) {
    case "diamond":
      return <polygon className="shape" points={`${n.x},${y} ${x + n.w},${n.y} ${n.x},${y + n.h} ${x},${n.y}`} />;
    case "pill":
      return <rect className="shape" x={x} y={y} width={n.w} height={n.h} rx={n.h / 2} />;
    case "cylinder": {
      const ry = 7;
      return (
        <>
          <path className="shape" d={`M${x},${y + ry} a${n.w / 2},${ry} 0 0 1 ${n.w},0 v${n.h - 2 * ry} a${n.w / 2},${ry} 0 0 1 ${-n.w},0 z`} />
          <path className="shape-line" d={`M${x},${y + ry} a${n.w / 2},${ry} 0 0 0 ${n.w},0`} />
        </>
      );
    }
    case "sub":
      return (
        <>
          <rect className="shape" x={x} y={y} width={n.w} height={n.h} rx={3} />
          <path className="shape-line" d={`M${x + 8},${y} v${n.h} M${x + n.w - 8},${y} v${n.h}`} />
        </>
      );
    default:
      return <rect className="shape" x={x} y={y} width={n.w} height={n.h} rx={8} />;
  }
}

type View = { data: Breakdown; selected: string | null; select: (id: string) => void };

function nodeNumbers(data: Breakdown, id: string): string | null {
  const t = data.nodes[id];
  return t && t.total ? `${pct(t.total, data.tokens)} · ${amount(t.total)}` : null;
}

function onKey(fn: () => void) {
  return (e: KeyboardEvent) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fn();
    }
  };
}

function DiagramSvg({ d, data, selected, select }: View & { d: Diagram }) {
  const byId = new Map(d.nodes.map((n) => [n.id, n]));
  const hot = new Set(data.hot);
  return (
    <svg className="struct" viewBox={`0 0 ${d.width} ${d.height}`} role="group" aria-label={`${data.version} 구조 그림`}>
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" className="arrowhead" />
        </marker>
      </defs>
      <g className="edges">
        {d.edges.map((e, i) => {
          const a = byId.get(e.from);
          const b = byId.get(e.to);
          if (!a || !b) return null;
          const pts = edgePoints(e, a, b);
          const mid = Math.floor((pts.length - 1) / 2);
          const [lx, ly] = e.label_at ?? [(pts[mid][0] + pts[mid + 1][0]) / 2, (pts[mid][1] + pts[mid + 1][1]) / 2];
          return (
            <g key={i}>
              <polyline className={e.dashed ? "edge dashed" : "edge"} points={pts.map((p) => p.join(",")).join(" ")} markerEnd="url(#arrow)" />
              {e.label && (
                <text className="elabel" x={lx} y={ly} dy="0.35em">
                  {e.label}
                </text>
              )}
            </g>
          );
        })}
      </g>
      {d.nodes.map((n) => {
        const num = nodeNumbers(data, n.id);
        const ls = lines(n.label);
        const all = num ? [...ls, num] : ls;
        const cls = ["node", `k-${n.kind}`, hot.has(n.id) && "hot", n.waste && "waste", num && "has", selected === n.id && "sel"]
          .filter(Boolean)
          .join(" ");
        const pick = () => select(n.id);
        return (
          <g
            key={n.id}
            className={cls}
            {...(num ? { role: "button", tabIndex: 0, onClick: pick, onKeyDown: onKey(pick), "aria-pressed": selected === n.id } : {})}
            aria-label={`${ls.join(" ")}${num ? ` ${num}` : ""}${hot.has(n.id) ? " (병목)" : ""}${n.waste ? " (낭비로 본 장치)" : ""}`}
          >
            {selected === n.id && <rect className="selring" x={n.x - n.w / 2 - 6} y={n.y - n.h / 2 - 6} width={n.w + 12} height={n.h + 12} rx={12} />}
            <Shape n={n} />
            <text x={n.x} y={n.y - ((all.length - 1) * 15) / 2} dy="0.35em">
              {all.map((t, i) => (
                <tspan key={i} x={n.x} dy={i ? 15 : undefined} className={num && i === all.length - 1 ? "num" : undefined}>
                  {t}
                </tspan>
              ))}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

// 좁은 화면: 그림 대신 칸을 위에서 아래로, 칸마다 어디로 가는지
function DiagramList({ d, data, selected, select }: View & { d: Diagram }) {
  const byId = new Map(d.nodes.map((n) => [n.id, n]));
  const hot = new Set(data.hot);
  const order = [...d.nodes].sort((a, b) => a.y - b.y || a.x - b.x);
  return (
    <ol className="slist">
      {order.map((n) => {
        const num = nodeNumbers(data, n.id);
        const outs = d.edges.filter((e) => e.from === n.id);
        const body = (
          <>
            <span className={`sw k-${n.kind}`} />
            <span className="sname">{lines(n.label).join(" ")}</span>
            {num && <span className="snum">{num}</span>}
            {hot.has(n.id) && <span className="badge hot">병목</span>}
            {n.waste && <span className="badge waste">낭비</span>}
            {outs.length > 0 && (
              <span className="souts">
                {outs.map((e, i) => (
                  <span key={i}>
                    → {lines(byId.get(e.to)?.label ?? e.to)[0]}
                    {e.label ? ` (${e.label})` : ""}
                  </span>
                ))}
              </span>
            )}
          </>
        );
        return (
          <li key={n.id} className={[selected === n.id && "sel", hot.has(n.id) && "hot", n.waste && "waste"].filter(Boolean).join(" ") || undefined}>
            {num ? (
              <button type="button" className="srow" onClick={() => select(n.id)} aria-pressed={selected === n.id}>
                {body}
              </button>
            ) : (
              <div className="srow">{body}</div>
            )}
          </li>
        );
      })}
    </ol>
  );
}

function short(s: string): string {
  return s.length > 13 ? s.slice(0, 8) : s;
}

function Detail({ data, id }: { data: Breakdown; id: string }) {
  const t = data.nodes[id];
  if (!t) return null;
  const bySession = t.sessions.length > 0;
  const rows = bySession ? t.sessions : t.agents;
  const scale = Math.max(0, ...rows.map((r) => r.total));
  return (
    <div className="sdetail" aria-live="polite">
      <h3>
        {t.label} · {pct(t.total, data.tokens)} · {amount(t.total)} 토큰
      </h3>
      <p className="sub">{bySession ? `세션별 (${W.main})` : "에이전트별"} — 이 버전 토큰에서의 몫</p>
      <div className="rows">
        {rows.map((r) => (
          <div className="row" key={r.key}>
            <div className="head">
              <span className="name">{bySession ? `세션 ${short(r.key)}` : agentName(r.key)}</span>
              <span className="num">
                {amount(r.total)} · {pct(r.total, data.tokens)}
              </span>
            </div>
            <Bar name={bySession ? `세션 ${short(r.key)}` : agentName(r.key)} values={{ v: r.total }} series={[{ key: "v", label: "토큰", color: "var(--bar)" }]} total={r.total} scale={scale} />
          </div>
        ))}
      </div>
    </div>
  );
}

function VersionStructure({ name }: { name: string }) {
  const [data, setData] = useState<Breakdown | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setData(null);
    setError(null);
    api
      .breakdown(name)
      .then((b) => {
        if (!live) return;
        setData(b);
        setSelected(b.hot[0] ?? null);
      })
      .catch((e) => live && setError(String(e)));
    return () => {
      live = false;
    };
  }, [name]);

  if (error) return <p className="sub">구조를 읽지 못했다: {error}</p>;
  if (!data) return <p className="sub">읽는 중…</p>;
  const d = data.diagram;
  const outside = Object.entries(data.nodes)
    .filter(([, t]) => !t.in_diagram && t.total)
    .sort((a, b) => b[1].total - a[1].total);
  const hotText = data.hot.map((id) => `${data.nodes[id].label} ${pct(data.nodes[id].total, data.tokens)}`).join(" · ");
  const view: View = { data, selected, select: setSelected };
  const labelOf = (id: string | null) => (id && data.nodes[id]?.label) || "-";

  return (
    <div>
      {d ? (
        <>
          <p className="stitle">
            <b>{d.title ?? data.version}</b> · 모두 {amount(data.tokens)}
            {hotText && <> · <span className="hotword">{W.hot}: {hotText}</span></>}
          </p>
          <div className="struct-wide">
            <DiagramSvg d={d} {...view} />
          </div>
          <div className="struct-narrow">
            <DiagramList d={d} {...view} />
          </div>
        </>
      ) : (
        <p className="sub">
          이 버전의 그림이 아직 없다. <code>~/.ccusage-lens/structure.json</code>의 <code>diagrams</code>에 더하면 나온다. 칸별 숫자는 아래와 같다.
        </p>
      )}
      {outside.length > 0 && (
        <p className="souter">
          그림에 없는 칸:{" "}
          {outside.map(([id, t]) => (
            <button key={id} type="button" className="ghost chipbtn" onClick={() => setSelected(id)} aria-pressed={selected === id}>
              {t.label} {pct(t.total, data.tokens)}
            </button>
          ))}
        </p>
      )}
      {!d && (
        <p className="souter">
          {Object.entries(data.nodes)
            .filter(([, t]) => t.in_diagram)
            .map(([id, t]) => (
              <button key={id} type="button" className="ghost chipbtn" onClick={() => setSelected(id)}>
                {t.label} {pct(t.total, data.tokens)}
              </button>
            ))}
        </p>
      )}
      {selected && data.nodes[selected] ? <Detail data={data} id={selected} /> : <p className="sub">숫자가 붙은 칸을 누르면 그 칸의 에이전트별 숫자가 나온다.</p>}
      {data.sessions.length > 0 && (
        <details className="ssessions">
          <summary>
            세션별 ({data.session_count}개{data.session_count > data.sessions.length ? `, 위 ${data.sessions.length}개` : ""})
          </summary>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>세션</th>
                  {d?.main_rest && <th>칸</th>}
                  <th>토큰</th>
                  <th>몫</th>
                </tr>
              </thead>
              <tbody>
                {data.sessions.map((s) => (
                  <tr key={s.key}>
                    <td>{short(s.key)}</td>
                    {d?.main_rest && <td>{labelOf(s.node)}</td>}
                    <td>{amount(s.total)}</td>
                    <td>{pct(s.total, data.tokens)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </div>
  );
}

const LEGEND: [string, string][] = [
  ["person", "사람"],
  ["session", "세션"],
  ["agent", "에이전트"],
  ["review", "검토"],
  ["doc", "문서·기록"],
  ["decision", "갈림길"],
];

// pick: 위 고르는 줄에서 버전을 고르면 그 이름 — 탭이 같이 바뀐다. 탭을 눌러도 고르는 줄은 그대로다.
export function StructureCard({ versions, pick }: { versions: VersionRow[]; pick?: string | null }) {
  const [name, setName] = useState(pick ?? versions[0]?.name ?? "");
  const [retro, setRetro] = useState(false);
  useEffect(() => {
    if (pick) setName(pick);
  }, [pick]);
  return (
    <section className="card" id="structure">
      <h2>구조와 병목</h2>
      <p className="sub">버전마다 일이 흐르는 길. 칸의 %는 그 버전 토큰에서의 몫이고, 빨강 굵은 칸이 {W.hot}(가장 크거나 20%를 넘는 칸)이다.</p>
      <div className="stabs" role="tablist" aria-label="버전 고르기">
        {versions.map((v) => (
          <button
            key={v.name}
            type="button"
            role="tab"
            aria-selected={v.name === name}
            className={v.name === name ? "stab on" : "stab ghost"}
            onClick={() => setName(v.name)}
          >
            {v.name}
          </button>
        ))}
        <button type="button" className={retro ? "stab rbtn on" : "stab rbtn ghost"} aria-pressed={retro} aria-controls="retro-panel" onClick={() => setRetro((x) => !x)}>
          {W.retro}
        </button>
      </div>
      {retro && name && (
        <div id="retro-panel" className="rpanel">
          <h3 className="rtitle">
            {W.retro} · {name}
          </h3>
          <RetroPanel key={name} name={name} />
        </div>
      )}
      <ul className="legend">
        {LEGEND.map(([k, label]) => (
          <li key={k}>
            <span className={`sw k-${k}`} />
            {label}
          </li>
        ))}
        <li>
          <span className="sw hotsw" />
          병목
        </li>
        <li>
          <span className="sw wastesw" />
          낭비 장치
        </li>
      </ul>
      {name && <VersionStructure key={name} name={name} />}
    </section>
  );
}
