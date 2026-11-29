// 한 화면, 질문 순서로: ① 한 줄 결론 ② 방법론 버전 비교 ③ 구조와 병목 ④ 세부 숫자(접어 둠) ⑤ 피드백.
// 낱말은 words.ts, 숫자 꼴은 format.ts 하나로. 빨강은 병목만 뜻한다.
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type Axis, type Breakdown, type Feedback, type Filter, type Kind, type Project, type Results, type Row, type Summary, type VersionRow } from "./api";
import { describe, FilterBar, readFilter, sameFilter, versionFilter, writeFilter } from "./Filter";
import { Bar, Legend, TOKEN_SERIES, type Series } from "./Bar";
import { amount, change, pct } from "./format";
import { StructureCard } from "./Structure";
import { agentName, evidence, GLOSSARY, W } from "./words";

const MAX_AGENT_ROWS = 12;
// 커밋 종류 색: 문서는 구조 그림의 문서 칸과 같은 초록. 빨강은 쓰지 않는다.
const KIND_COLOR: Record<string, string> = { build: "--c-build", cleanup: "--c-cleanup", docs: "--c-doc", design: "--c-design" };
const SPARE_COLORS = ["--c-spare1", "--c-spare2", "--c-spare3"];

type Data = {
  summary: Summary;
  results: Results;
  versions: VersionRow[];
  kinds: Kind[];
  feedback: Feedback[];
  projects: Project[];
};

const vStart = (v: VersionRow) => v.since ?? v.first_day;
const vEnd = (v: VersionRow) => v.until ?? v.last_day;
const vPeriod = (v: VersionRow) => `${vStart(v)?.slice(5) ?? "…"} ~ ${vEnd(v)?.slice(5) ?? "지금"}`;

// 피드백은 프로젝트를 모르니 기간만 본다: 버전은 기간이 겹치면, 버전 밖 피드백은 적은 날(또는 그 기간)이 들면 보인다.
// 경계에 시각이 붙어도(YYYY-MM-DD HH:MM) 날짜 앞 10자로 견준다.
function overlaps(since: string | null, until: string | null, f: Filter): boolean {
  const s = since?.slice(0, 10), u = until?.slice(0, 10), fs = f.since.slice(0, 10), fu = f.until.slice(0, 10);
  return !((fu && s && s > fu) || (fs && u && u < fs));
}

function kindSeries(kinds: Kind[], seen: string[]): Series[] {
  const label = new Map(kinds.map((k) => [k.name, k.label]));
  let spare = 0;
  const named = seen.filter((k) => k !== "other").map((k) => {
    const color = KIND_COLOR[k] ?? SPARE_COLORS[spare++ % SPARE_COLORS.length];
    return { key: k, label: label.get(k) ?? k, color: `var(${color})` };
  });
  return [...named, { key: "other", label: label.get("other") ?? "그 밖", color: "var(--c-other)" }];
}

const BASE_KEYS = new Set(["key", "tokens", "commits", "lines_added", "lines_deleted", "tokens_per_build_commit", "tokens_per_1k_lines"]);

function fold(rows: Row[], max: number): Row[] {
  if (rows.length <= max) return rows;
  const rest = rows.slice(max - 1);
  const sum = (k: keyof Row) => rest.reduce((a, r) => a + (r[k] as number), 0);
  return [
    ...rows.slice(0, max - 1),
    {
      key: `그 밖 ${rest.length}개`,
      messages: sum("messages"),
      input_tokens: sum("input_tokens"),
      output_tokens: sum("output_tokens"),
      cache_creation_input_tokens: sum("cache_creation_input_tokens"),
      cache_read_input_tokens: sum("cache_read_input_tokens"),
      total: sum("total"),
    },
  ];
}

function TokenRows({ rows, grand, name }: { rows: Row[]; grand: number; name: (k: string) => string }) {
  const scale = Math.max(0, ...rows.map((r) => r.total));
  return (
    <div className="rows">
      {rows.map((r) => (
        <div className="row" key={r.key}>
          <div className="head">
            <span className="name">{name(r.key)}</span>
            <span className="num">
              {amount(r.total)} · {pct(r.total, grand)}
            </span>
          </div>
          <Bar name={name(r.key)} values={r as unknown as Record<string, number>} series={TOKEN_SERIES} total={r.total} scale={scale} />
        </div>
      ))}
    </div>
  );
}

// ① 한 줄 결론 + 큰 숫자 셋 + 그림 하나(토큰이 간 칸)
function Hero({ data, filter, picked, focus, prev, bd }: {
  data: Data; filter: Filter; picked: string | null; focus: VersionRow | null; prev: VersionRow | null; bd: Breakdown | null;
}) {
  const s = data.summary;
  const grand = s.total.total;
  const where = picked ? `${picked} 기간` : describe(filter);
  if (!grand) {
    const filtered = Boolean(filter.since || filter.until || filter.project);
    return (
      <section className="card hero" id="summary">
        <p className="lead">
          {filtered ? `${where}에 맞는 기록이 없다. 위에서 '전체'를 누르면 다 본다.` : "아직 사용 기록이 없다."}
        </p>
        {!filtered && (
          <p className="sub">
            <code>ccusage-lens ingest</code>로 기록을 넣거나 <code>serve --demo</code>로 가짜 기록을 본다.
          </p>
        )}
      </section>
    );
  }
  const hotId = bd?.hot[0];
  const hot = hotId ? bd!.nodes[hotId] : null;
  const hotShare = hot ? pct(hot.total, bd!.tokens) : null;
  const chg = focus && prev ? change(focus.tokens_per_day, prev.tokens_per_day) : null;
  const days = s.days.filter((d) => d.key !== "unknown").length;

  // 그림: 그 버전 토큰이 간 칸(큰 것부터 5개 + 나머지). 병목만 빨강, 나머지는 회색 단계.
  let parts: Series[] = [];
  const values: Record<string, number> = {};
  if (bd) {
    const hotSet = new Set(bd.hot);
    const all = Object.entries(bd.nodes).filter(([, t]) => t.total > 0).sort((a, b) => b[1].total - a[1].total);
    const top = all.slice(0, 5);
    const rest = all.slice(5).reduce((a, [, t]) => a + t.total, 0);
    let g = 0;
    parts = top.map(([id, t]) => {
      values[id] = t.total;
      return { key: id, label: `${t.label} ${pct(t.total, bd.tokens)}`, color: hotSet.has(id) ? "var(--hot)" : `var(--g${(g++ % 4) + 1})` };
    });
    if (rest) {
      values["(rest)"] = rest;
      parts.push({ key: "(rest)", label: `나머지 ${pct(rest, bd.tokens)}`, color: "var(--g4)" });
    }
  }

  return (
    <section className="card hero" id="summary" aria-label="한 줄 결론">
      <p className="lead">
        {where}에 쓴 토큰은 <b>{amount(grand)}</b>.{" "}
        {hot && focus && (
          <>
            {picked ? "그중" : `지금 버전 ${focus.name}에서는`} <b className="hotword">{hotShare}</b>가{" "}
            <b className="hotword">{hot.label}</b>에 갔다({W.hot}).{" "}
          </>
        )}
        {chg && prev && (
          <>
            {W.perDay}은 {prev.name}보다 <b>{chg.word}</b>.
          </>
        )}
      </p>
      <div className="tiles">
        <div className="tile">
          <div className="label">쓴 토큰</div>
          <div className="value">{amount(grand)}</div>
          <div className="note">
            응답 {s.total.messages.toLocaleString()}개 · 세션 {s.sessions}개
          </div>
        </div>
        {hot && focus ? (
          <div className="tile">
            <div className="label">{W.hot} 몫</div>
            <div className="value hotword">{hotShare}</div>
            <div className="note">
              {hot.label} · {focus.name}
            </div>
          </div>
        ) : (
          <div className="tile">
            <div className="label">{W.read} 몫</div>
            <div className="value">{pct(s.total.cache_read_input_tokens, grand)}</div>
            <div className="note">답할 때마다 앞 대화를 다시 읽은 토큰</div>
          </div>
        )}
        {chg && focus && prev ? (
          <div className="tile">
            <div className="label">
              {W.perDay} · {prev.name} 대비
            </div>
            <div className="value">{chg.text}</div>
            <div className="note">
              {amount(prev.tokens_per_day)} → {amount(focus.tokens_per_day)}
            </div>
          </div>
        ) : (
          <div className="tile">
            <div className="label">{W.perDay}</div>
            <div className="value">{amount(focus?.tokens_per_day ?? (days ? grand / days : null))}</div>
            <div className="note">{focus ? `${focus.name} · 비교할 앞 버전 없음` : `${days}일 평균`}</div>
          </div>
        )}
      </div>
      {bd && parts.length > 0 && (
        <figure className="where">
          <figcaption>{bd.version} 토큰이 간 곳 (구조 칸별)</figcaption>
          <Bar name={`${bd.version} 칸별`} values={values} series={parts} total={bd.tokens} scale={bd.tokens} tall />
          <Legend series={parts} />
        </figure>
      )}
    </section>
  );
}

// ② 버전 비교: 버전마다 무엇을 바꿨나 + 하루 토큰·만들기 1개당 토큰 막대(짧을수록 적게 씀)
function Metric({ label, value, max, before }: { label: string; value: number | null | undefined; max: number; before?: number | null }) {
  const chg = change(value, before);
  return (
    <div className="metric">
      <span className="mlabel">{label}</span>
      {value != null && max ? (
        <svg className="bar" style={{ height: 12 }} role="img" aria-label={`${label} ${amount(value)}`}>
          <rect x={0} y={0} width="100%" height={12} rx={4} fill="var(--track)" />
          <rect x={0} y={0} width={`${(100 * value) / max}%`} height={12} rx={4} fill="var(--bar)" />
        </svg>
      ) : (
        <span className="muted">기록 없음</span>
      )}
      <span className="mval">
        {amount(value)}
        {chg && <span className="delta">{chg.text}</span>}
      </span>
    </div>
  );
}

// 세 축 칸: 주 지표 큰 숫자 + 앞 버전과 견준 한 낱말(좋아짐·같음·나빠짐, ±15% 안은 같음)
function axisValue(a: Axis): string {
  if (a.now == null) return "못 잼";
  if (a.metric === "request_minutes_median") return `${Math.round(a.now)}분`;
  if (a.metric === "rework_ratio") return `${(100 * a.now).toFixed(0)}%`;
  return amount(a.now);
}

const AXIS_NAME: Record<string, string> = {
  accuracy: "정확성 · 다시 손댄 비율",
  speed: "속도 · 요청 하나 걸린 시간",
  tokens: "토큰 · 만들기 커밋 1개당",
};

function AxisTiles({ v }: { v: VersionRow }) {
  if (!v.axes) return null;
  const vd = v.verdict;
  return (
    <>
      <div className="axes">
        {v.axes.map((a) => (
          <div className="axis" key={a.axis}>
            <span className="label">{AXIS_NAME[a.axis] ?? a.label}</span>
            <span className="value">{axisValue(a)}</span>
            <span className={`word ${a.status ?? "none"}`}>{a.before == null && a.now != null ? "첫 값" : a.status_label}</span>
          </div>
        ))}
      </div>
      {vd && (
        <p className="vverdict" title={vd.why}>
          판정 <b>{vd.label}</b>
          {vd.lean_label ? ` (지금 숫자로는 ${vd.lean_label} 쪽)` : ""} · <span className="muted">{vd.why}</span>
        </p>
      )}
    </>
  );
}

function VersionsCard({ rows, focus }: { rows: VersionRow[]; focus: VersionRow | null }) {
  const maxDay = Math.max(0, ...rows.map((r) => r.tokens_per_day ?? 0));
  const maxBuild = Math.max(0, ...rows.map((r) => r.tokens_per_build_commit ?? 0));
  return (
    <section className="card" id="versions">
      <h2>방법론 버전 비교</h2>
      <p className="sub">버전마다 무엇을 바꿨고, 세 축(정확성·속도·토큰)이 바로 앞 버전보다 어땠나. ±15% 안은 같음, 만들기 커밋 10개·온전한 날 3일 전은 보류. 막대가 짧을수록 적게 썼다.</p>
      <div className="vlist">
        {rows.map((v, i) => {
          const before = rows[i - 1];
          const c = v.commits;
          return (
            <article className={v === focus ? "vrow on" : "vrow"} key={v.name}>
              <div className="vhead">
                <b>{v.name}</b>
                <span className="muted">
                  {vPeriod(v)} · {v.counted_days ?? v.active_days}일
                </span>
              </div>
              {v.note && <p className="vnote">{v.note}</p>}
              <AxisTiles v={v} />
              <Metric label={W.perDay} value={v.tokens_per_day} max={maxDay} before={before?.tokens_per_day} />
              <Metric label="만들기 커밋 1개당" value={v.tokens_per_build_commit} max={maxBuild} before={before?.tokens_per_build_commit} />
              <p className="vfoot">
                모두 {amount(v.tokens)} · {W.sub} 몫 {pct(v.subagent_tokens, v.tokens)}
                {c && c.commits ? ` · 커밋 ${c.commits}개` : ""}
              </p>
            </article>
          );
        })}
      </div>
    </section>
  );
}

// ④ 세부 숫자: 에이전트별·날짜별·커밋. 접어 둔다.
function DetailsCard({ data }: { data: Data }) {
  const s = data.summary;
  const grand = s.total.total;
  const r = data.results;
  const total = r.available ? r.total : null;
  const kSeries = total ? kindSeries(data.kinds, Object.keys(total).filter((k) => !BASE_KEYS.has(k))) : [];
  const crow = r.rows.filter((x) => x.commits || x.tokens);
  const cscale = Math.max(0, ...crow.map((x) => x.commits));
  return (
    <section className="card" id="details">
      <h2>세부 숫자</h2>
      <p className="sub">위 결론의 바탕이 되는 숫자. 눌러서 펼친다. 위에서 고른 기간·프로젝트만 센다.</p>
      <details className="fold">
        <summary>
          <b>에이전트별</b> <span className="muted">누가 토큰을 썼나</span>
        </summary>
        <Legend series={TOKEN_SERIES} />
        <TokenRows rows={fold(s.agents, MAX_AGENT_ROWS)} grand={grand} name={agentName} />
      </details>
      <details className="fold">
        <summary>
          <b>날짜별</b> <span className="muted">어느 날 많이 썼나 (이 PC 시간대 날짜)</span>
        </summary>
        <Legend series={TOKEN_SERIES} />
        <TokenRows rows={s.days} grand={grand} name={(k) => (k === "unknown" ? "날짜 모름" : k)} />
      </details>
      {total && (
        <details className="fold">
          <summary>
            <b>커밋(결과)</b> <span className="muted">그 토큰으로 무엇을 만들었나</span>
          </summary>
          <p className="sub">
            커밋 {total.commits}개 · 줄 +{total.lines_added.toLocaleString()} / −{total.lines_deleted.toLocaleString()} · {W.perBuild}{" "}
            {amount(total.tokens_per_build_commit)}
          </p>
          <Legend series={kSeries} />
          <div className="rows">
            {crow.map((x) => (
              <div className="row" key={x.key}>
                <div className="head">
                  <span className="name">{x.key}</span>
                  <span className="num">
                    커밋 {x.commits}개 · {amount(x.tokens)} 토큰
                  </span>
                </div>
                <Bar name={x.key} values={x as Record<string, number>} series={kSeries} total={x.commits} scale={cscale} unit="개" />
              </div>
            ))}
          </div>
        </details>
      )}
    </section>
  );
}

type FbView = Pick<Feedback, "by" | "tags" | "text" | "created"> & { ev?: string };

function FbItem({ f, auto }: { f: FbView; auto?: boolean }) {
  return (
    <li className="fb">
      <div className="fbmeta">
        <span className={`who ${f.by}`}>{f.by === "user" ? "사용자" : "Claude"}</span>
        {auto && <span className="tag">자동 분석 · 아직 저장 안 함</span>}
        {f.tags.map((t) => (
          <span className="tag" key={t}>
            #{t}
          </span>
        ))}
        {f.created && <span className="muted">{f.created.replace("T", " ").slice(0, 16)}</span>}
      </div>
      <div>{f.text}</div>
      {f.ev && <div className="ev">{f.ev}</div>}
    </li>
  );
}

// ⑤ 피드백: 버전마다 타임라인, 그 아래 쓰기
function FeedbackCard({ data, filter, reload }: { data: Data; filter: Filter; reload: () => void }) {
  const [text, setText] = useState("");
  const [tags, setTags] = useState("");
  const [version, setVersion] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const names = new Set(data.versions.map((v) => v.name));

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    setMsg(null);
    try {
      const f = await api.addFeedback({
        text,
        tags: tags.split(",").map((t) => t.trim()).filter(Boolean),
        version: version || null,
      });
      setText("");
      setTags("");
      setMsg(`${f.id} 저장했다.`);
      reload();
    } catch (err) {
      setMsg(`저장하지 못했다: ${String(err)}`);
    } finally {
      setBusy(false);
    }
  }

  async function saveFindings() {
    setBusy(true);
    try {
      const r = await api.saveFindings();
      setMsg(r.added ? `자동 분석 ${r.added}개를 Claude 피드백으로 저장했다.` : "새로 저장할 자동 분석이 없다.");
      reload();
    } catch (err) {
      setMsg(`저장하지 못했다: ${String(err)}`);
    } finally {
      setBusy(false);
    }
  }

  const groups = data.versions.filter((v) => overlaps(v.since, v.until, filter)).map((v) => {
    const items = data.feedback.filter((f) => f.version === v.name);
    const saved = new Set(items.filter((f) => f.by === "claude").map((f) => f.evidence?.rule));
    return { v, items, auto: v.findings.filter((x) => !saved.has(x.rule)) };
  });
  const loose = data.feedback.filter((f) => (!f.version || !names.has(f.version)) &&
    overlaps(f.since ?? f.created.slice(0, 10), f.until ?? f.created.slice(0, 10), filter));
  const unsaved = groups.reduce((a, g) => a + g.auto.length, 0);

  return (
    <section className="card" id="feedback">
      <h2>피드백</h2>
      <p className="sub">버전마다 사용자와 Claude가 남긴 말, 그리고 숫자를 규칙에 대 본 자동 분석. 고른 기간에 걸친 것만 보인다.</p>
      <ul className="tl">
        {groups.map(({ v, items, auto }) => (
          <li key={v.name}>
            <h3>
              {v.name} <span className="muted">{vPeriod(v)}</span>
            </h3>
            <ul className="fbs">
              {items.map((f) => (
                <FbItem key={f.id} f={{ ...f, ev: evidence(f.evidence) }} />
              ))}
              {auto.map((x) => (
                <FbItem key={x.rule} auto f={{ by: "claude", tags: [x.tag], text: x.text, created: "", ev: evidence(x.evidence) }} />
              ))}
              {!items.length && !auto.length && <li className="fb muted">아직 피드백이 없다.</li>}
            </ul>
          </li>
        ))}
        {(loose.length > 0 || !groups.length) && (
          <li>
            <h3>버전 밖</h3>
            <ul className="fbs">
              {loose.map((f) => (
                <FbItem key={f.id} f={{ ...f, ev: evidence(f.evidence) }} />
              ))}
              {!loose.length && <li className="fb muted">아직 피드백이 없다.</li>}
            </ul>
          </li>
        )}
      </ul>
      <form className="fbform" onSubmit={submit}>
        <label htmlFor="fb-text">
          <b>피드백 쓰기</b>
        </label>
        <textarea id="fb-text" rows={3} value={text} maxLength={4000} onChange={(e) => setText(e.target.value)}
          placeholder="예: 단계마다 검토를 띄우니 같은 파일을 여러 번 읽었다." />
        <div className="fbrow">
          <label>
            버전
            <select value={version} onChange={(e) => setVersion(e.target.value)}>
              <option value="">(버전 없음)</option>
              {data.versions.map((v) => (
                <option key={v.name} value={v.name}>
                  {v.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            꼬리표 (쉼표로 여럿)
            <input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="읽기, 검토" />
          </label>
          <button type="submit" disabled={busy || !text.trim()}>
            저장
          </button>
        </div>
        <div className="fbrow">
          {unsaved > 0 && (
            <button type="button" className="ghost" onClick={saveFindings} disabled={busy}>
              자동 분석 {unsaved}개를 피드백으로 저장
            </button>
          )}
          {msg && <span className="msg" role="status">{msg}</span>}
        </div>
      </form>
    </section>
  );
}

type Theme = "auto" | "light" | "dark";
const THEME_LABEL: Record<Theme, string> = { auto: "화면: 자동", light: "화면: 밝게", dark: "화면: 어둡게" };

function readTheme(): Theme {
  try {
    const t = localStorage.getItem("theme");
    return t === "light" || t === "dark" ? t : "auto";
  } catch {
    return "auto";
  }
}

function ThemeButton() {
  const [theme, setTheme] = useState<Theme>(readTheme);
  useEffect(() => {
    const root = document.documentElement;
    if (theme === "auto") delete root.dataset.theme;
    else root.dataset.theme = theme;
    try {
      localStorage.setItem("theme", theme);
    } catch {
      /* 저장이 막혀도 화면은 그대로 쓴다 */
    }
  }, [theme]);
  const next: Theme = theme === "auto" ? "light" : theme === "light" ? "dark" : "auto";
  return (
    <button type="button" className="ghost theme" onClick={() => setTheme(next)} aria-label={`${THEME_LABEL[theme]} (눌러서 바꿈)`}>
      {THEME_LABEL[theme]}
    </button>
  );
}

export default function App() {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>(readFilter);
  const [busy, setBusy] = useState(false);
  const [bd, setBd] = useState<Breakdown | null>(null);

  // 버전·종류·피드백·프로젝트 목록은 한 번, 숫자(요약·결과)는 조건이 바뀔 때마다
  const loadOnce = useCallback(async () => {
    const [versions, kinds, feedback, projects] = await Promise.all([api.versions(), api.kinds(), api.feedback(), api.projects()]);
    return { versions, kinds, feedback, projects };
  }, []);

  useEffect(() => {
    let live = true;
    setBusy(true);
    writeFilter(filter);
    Promise.all([api.summary(filter), api.results(filter), data ? Promise.resolve(null) : loadOnce()])
      .then(([summary, results, once]) => {
        if (live) setData((d) => ({ ...(d ?? once!), ...(once ?? {}), summary, results }));
      })
      .catch((err) => live && setError(String(err)))
      .finally(() => live && setBusy(false));
    return () => {
      live = false;
    };
    // data는 처음 한 번만 보려고 뺀다
  }, [filter, loadOnce]);

  const reloadFeedback = useCallback(async () => {
    const feedback = await api.feedback();
    setData((d) => (d ? { ...d, feedback } : d));
  }, []);

  // 결론에 쓸 버전: 고른 버전, 아니면 고른 기간에 걸친 가장 늦은 버전. 앞 버전은 그 바로 앞(기록이 있는 것).
  const versions = data?.versions ?? [];
  const picked = versions.find((v) => sameFilter(versionFilter(v), filter))?.name ?? null;
  const used = versions.filter((v) => v.tokens > 0);
  const inView = used.filter((v) => overlaps(vStart(v), vEnd(v), filter));
  const focus = used.find((v) => v.name === picked) ?? inView[inView.length - 1] ?? null;
  const prev = focus ? used.slice(0, used.indexOf(focus)).pop() ?? null : null;
  const focusName = focus?.name ?? null;

  useEffect(() => {
    let live = true;
    setBd(null);
    if (focusName) api.breakdown(focusName).then((b) => live && setBd(b)).catch(() => live && setBd(null));
    return () => {
      live = false;
    };
  }, [focusName]);

  if (error) return <main><p className="card">API를 읽지 못했다: {error}. <code>ccusage-lens serve</code>가 떠 있는지 본다.</p></main>;
  if (!data) return <main><p className="sub">읽는 중…</p></main>;

  const s = data.summary;
  const source = s.source === "demo" ? "가짜 기록으로 보는 중 (--demo)" : `내 기록 · 마지막으로 읽은 때 ${s.last_ingest?.replace("T", " ").slice(0, 16) ?? "없음"}`;
  const menu: [string, string][] = [
    ["summary", "결론"],
    ...(versions.length ? ([["versions", "버전 비교"], ["structure", "구조와 병목"]] as [string, string][]) : []),
    ["details", "세부 숫자"],
    ["feedback", "피드백"],
  ];

  return (
    <main>
      <header className="top">
        <div>
          <h1>Claude Code 토큰, 어디에 썼나</h1>
          <p className="sub">{source}</p>
        </div>
        <ThemeButton />
      </header>
      <nav className="menu" aria-label="칸 메뉴">
        {menu.map(([id, label], i) => (
          <a key={id} href={`#${id}`}>
            <span className="step">{i + 1}</span>
            {label}
          </a>
        ))}
      </nav>
      <FilterBar filter={filter} onChange={setFilter} versions={versions} projects={data.projects} busy={busy} />
      <Hero data={data} filter={filter} picked={picked} focus={focus} prev={prev} bd={bd} />
      {versions.length > 0 && <VersionsCard rows={versions} focus={focus} />}
      {versions.length > 0 && <StructureCard versions={versions} pick={picked ?? focusName} />}
      {s.total.total > 0 && <DetailsCard data={data} />}
      <FeedbackCard data={data} filter={filter} reload={reloadFeedback} />
      <footer className="foot">
        <h2>낱말 풀이</h2>
        <dl className="gloss">
          {GLOSSARY.map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
        <p className="muted">숫자만 담았다 — 대화 본문은 DB에도 화면에도 넣지 않는다. 이 서버는 이 PC 전용(로그인 없음)이다.</p>
      </footer>
    </main>
  );
}
