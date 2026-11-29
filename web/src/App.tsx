import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type Feedback, type Filter, type Kind, type Project, type Results, type Row, type Summary, type VersionRow } from "./api";
import { FilterBar, readFilter, sameFilter, versionFilter, writeFilter } from "./Filter";
import { Bar, Legend, TOKEN_SERIES, type Series } from "./Bar";
import { compact, pct } from "./format";
import { StructureCard } from "./Structure";

const MAX_AGENT_ROWS = 12;
const KIND_COLORS = ["--k1", "--k2", "--k3", "--k4", "--k6", "--k7", "--k8"];
const AGENT_COLORS = ["--s1", "--k3", "--s3", "--s4", "--k1"];

type Data = {
  summary: Summary;
  results: Results;
  versions: VersionRow[];
  kinds: Kind[];
  feedback: Feedback[];
  projects: Project[];
};

// 피드백은 프로젝트를 모르니 기간만 본다: 버전은 기간이 겹치면, 버전 밖 피드백은 적은 날(또는 그 기간)이 들면 보인다.
function overlaps(since: string | null, until: string | null, f: Filter): boolean {
  return !((f.until && since && since > f.until) || (f.since && until && until < f.since));
}

// 종류 이름 → 막대 칸. "그 밖"은 늘 회색으로 맨 끝.
function kindSeries(kinds: Kind[], seen: string[]): Series[] {
  const label = new Map(kinds.map((k) => [k.name, k.label]));
  const named = seen.filter((k) => k !== "other");
  const out = named.map((k, i) => ({ key: k, label: label.get(k) ?? k, color: `var(${KIND_COLORS[i % KIND_COLORS.length]})` }));
  return [...out, { key: "other", label: label.get("other") ?? "그 밖", color: "var(--k5)" }];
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

function TokenRows({ rows, grand }: { rows: Row[]; grand: number }) {
  const scale = Math.max(0, ...rows.map((r) => r.total));
  return (
    <div className="rows">
      {rows.map((r) => (
        <div className="row" key={r.key}>
          <div className="head">
            <span className="name">{r.key}</span>
            <span className="num">
              {compact(r.total)} · {pct(r.total, grand)}
            </span>
          </div>
          <Bar name={r.key} values={r as unknown as Record<string, number>} series={TOKEN_SERIES} total={r.total} scale={scale} />
        </div>
      ))}
    </div>
  );
}

function Versions({ rows, kinds }: { rows: VersionRow[]; kinds: Kind[] }) {
  const byAgent = new Map<string, number>();
  for (const r of rows) for (const [k, v] of Object.entries(r.agents)) byAgent.set(k, (byAgent.get(k) ?? 0) + v);
  const named = [...byAgent.keys()]
    .sort((a, b) => Number(a !== "main") - Number(b !== "main") || byAgent.get(b)! - byAgent.get(a)!)
    .slice(0, AGENT_COLORS.length);
  const aSeries: Series[] = [
    ...named.map((k, i) => ({ key: k, label: k, color: `var(${AGENT_COLORS[i]})` })),
    { key: "(other)", label: "그 밖", color: "var(--k5)" },
  ];
  const seenKinds: string[] = [];
  for (const r of rows) for (const k of Object.keys(r.commits ?? {})) if (!BASE_KEYS.has(k) && !seenKinds.includes(k)) seenKinds.push(k);
  const kSeries = kindSeries(kinds, seenKinds);
  return (
    <section className="card" id="versions">
      <h2>방법론 버전 비교</h2>
      <p className="sub">버전마다 토큰이 어느 에이전트로 갔나(100% 막대)와 커밋 종류. 버전은 <code>ccusage-lens version add</code>로 적는다.</p>
      <Legend series={aSeries} />
      <div className="rows">
        {rows.map((r) => {
          const a: Record<string, number> = {};
          for (const [k, v] of Object.entries(r.agents)) {
            const key = named.includes(k) ? k : "(other)";
            a[key] = (a[key] ?? 0) + v;
          }
          const c = r.commits;
          const period = `${r.since ?? r.first_day ?? "…"} ~ ${r.until ?? r.last_day ?? "…"}`;
          return (
            <div className="row" key={r.name}>
              <div className="head">
                <span className="name">
                  <b>{r.name}</b> · {period}
                </span>
                <span className="num">
                  {compact(r.tokens)} 토큰 · 하루 {compact(r.tokens_per_day ?? 0)}
                </span>
              </div>
              {r.note && <div className="vnote">{r.note}</div>}
              <div className="pair">
                <div>
                  <div className="cap">에이전트별 몫 · 하위 에이전트 {pct(r.subagent_tokens, r.tokens)}</div>
                  <Bar name={r.name} values={a} series={aSeries} total={r.tokens} scale={r.tokens} />
                </div>
                {c && c.commits ? (
                  <div>
                    <div className="cap">
                      커밋 종류 ({c.commits}개) · 만들기 1개당 {compact(r.tokens_per_build_commit ?? null)} 토큰
                    </div>
                    <Bar name={r.name} values={c} series={kSeries} total={c.commits} scale={c.commits} unit="커밋" />
                  </div>
                ) : (
                  <div className="cap">커밋 정보 없음</div>
                )}
              </div>
            </div>
          );
        })}
      </div>
      <Legend series={kSeries} />
    </section>
  );
}

function ResultsCard({ results, kinds }: { results: Results; kinds: Kind[] }) {
  const total = results.total!;
  const seen = Object.keys(total).filter((k) => !BASE_KEYS.has(k));
  const series = kindSeries(kinds, seen);
  const rows = results.rows.filter((r) => r.commits || r.tokens);
  const scale = Math.max(0, ...rows.map((r) => r.commits));
  return (
    <section className="card" id="results">
      <h2>결과 — git 커밋</h2>
      <p className="sub">
        날짜마다 커밋 수(종류별)와 그날 토큰. 커밋 {total.commits}개 · +{total.lines_added.toLocaleString()} / −
        {total.lines_deleted.toLocaleString()}줄 · 만들기 커밋 1개당 {compact(total.tokens_per_build_commit)} 토큰
      </p>
      <Legend series={series} />
      <div className="rows">
        {rows.map((r) => (
          <div className="row" key={r.key}>
            <div className="head">
              <span className="name">{r.key}</span>
              <span className="num">
                커밋 {r.commits} · {compact(r.tokens)} 토큰
              </span>
            </div>
            <Bar name={r.key} values={r as Record<string, number>} series={series} total={r.commits} scale={scale} unit="커밋" />
          </div>
        ))}
      </div>
    </section>
  );
}

function FbItem({ f, auto }: { f: Pick<Feedback, "by" | "tags" | "text" | "created"> & { ev?: string }; auto?: boolean }) {
  return (
    <li className="fb">
      <span className={`who ${f.by}`}>{f.by === "user" ? "사용자" : "Claude"}</span>
      {auto && <span className="chip">자동 · 저장 안 함</span>}
      {f.tags.map((t) => (
        <span className="chip" key={t}>
          #{t}
        </span>
      ))}
      <div>{f.text}</div>
      {(f.ev || f.created) && <div className="ev">{[f.ev, f.created].filter(Boolean).join(" · ")}</div>}
    </li>
  );
}

function evidenceText(e: Feedback["evidence"] | VersionRow["findings"][number]["evidence"] | null): string | undefined {
  if (!e || typeof e.metric !== "string") return undefined;
  const v = e.value as number;
  const shown = Number.isInteger(v) ? v.toLocaleString() : v.toFixed(2);
  return `근거: ${e.metric} = ${shown} (${String(e.op)} ${String(e.threshold)})`;
}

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
      setMsg(r.added ? `발견 ${r.added}개를 Claude 피드백으로 저장했다.` : "새로 저장할 발견이 없다.");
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
      <p className="sub">사용자와 Claude가 적은 피드백, 그리고 숫자를 규칙에 대 본 자동 분석. 버전마다 타임라인으로 쌓인다. 위에서 고른 기간에 걸친 것만 보인다.</p>
      <form className="fbform" onSubmit={submit}>
        <label htmlFor="fb-text">피드백 쓰기</label>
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
            꼬리표
            <input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="읽기, 검토" />
          </label>
          <button type="submit" disabled={busy || !text.trim()}>
            저장
          </button>
        </div>
        <div className="fbrow">
          {unsaved > 0 && (
            <button type="button" className="ghost" onClick={saveFindings} disabled={busy}>
              자동 발견 {unsaved}개를 피드백으로 저장
            </button>
          )}
          {msg && <span className="msg" role="status">{msg}</span>}
        </div>
      </form>
      <ul className="tl">
        {groups.map(({ v, items, auto }) => (
          <li key={v.name}>
            <h3>{v.name}</h3>
            <div className="ev">
              {v.since ?? v.first_day ?? "…"} ~ {v.until ?? v.last_day ?? "…"}
              {v.note && ` · ${v.note}`}
            </div>
            <ul className="fbs">
              {items.map((f) => (
                <FbItem key={f.id} f={{ ...f, ev: evidenceText(f.evidence) }} />
              ))}
              {auto.map((x) => (
                <FbItem key={x.rule} auto f={{ by: "claude", tags: [x.tag], text: x.text, created: "", ev: evidenceText(x.evidence) }} />
              ))}
              {!items.length && !auto.length && <li className="fb">아직 피드백이 없다.</li>}
            </ul>
          </li>
        ))}
        {(loose.length > 0 || !groups.length) && (
          <li>
            <h3>버전 밖</h3>
            <ul className="fbs">
              {loose.map((f) => (
                <FbItem key={f.id} f={{ ...f, ev: evidenceText(f.evidence) }} />
              ))}
              {!loose.length && <li className="fb">아직 피드백이 없다.</li>}
            </ul>
          </li>
        )}
      </ul>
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


  if (error) return <main><p className="card">API를 읽지 못했다: {error}. <code>ccusage-lens serve</code>가 떠 있는지 본다.</p></main>;
  if (!data) return <main><p className="sub">읽는 중…</p></main>;

  const s = data.summary;
  const picked = data.versions.find((v) => sameFilter(versionFilter(v), filter))?.name ?? null;
  const filtered = Boolean(filter.since || filter.until || filter.project);
  const grand = s.total.total;
  const sub = s.agents.filter((r) => r.key !== "main").reduce((a, r) => a + r.total, 0);
  const days = s.days.filter((d) => d.key !== "unknown");
  const period = days.length ? `${days[0].key} – ${days[days.length - 1].key}` : "기록 없음";
  const source = s.source === "demo" ? "가짜 기록(--demo)" : `DB · 마지막 ingest ${s.last_ingest ?? "없음"}`;
  const has = grand > 0;
  const menu: [string, string][] = [
    ["summary", "요약"],
    ...(data.versions.length ? ([["versions", "버전 비교"], ["structure", "방법론 구조"]] as [string, string][]) : []),
    ["feedback", "피드백"],
    ...(has ? ([["agents", "에이전트"], ["days", "날짜"]] as [string, string][]) : []),
    ...(data.results.available ? ([["results", "결과"]] as [string, string][]) : []),
  ];

  return (
    <main>
      <header className="top">
        <div>
          <h1>Claude Code 사용량</h1>
          <p className="sub">
            {period} · {source}
          </p>
        </div>
        <ThemeButton />
      </header>
      <nav className="menu" aria-label="칸 메뉴">
        {menu.map(([id, label]) => (
          <a key={id} href={`#${id}`}>
            {label}
          </a>
        ))}
      </nav>
      <FilterBar filter={filter} onChange={setFilter} versions={data.versions} projects={data.projects} busy={busy} />
      <div className="tiles" id="summary">
        <div className="tile">
          <div className="label">총 토큰</div>
          <div className="value">{compact(grand)}</div>
          <div className="note">
            {grand.toLocaleString()} · 응답 {s.total.messages.toLocaleString()}개 · 세션 {s.sessions}
          </div>
        </div>
        <div className="tile">
          <div className="label">하위 에이전트 몫</div>
          <div className="value">{pct(sub, grand)}</div>
          <div className="note">main 밖 {sub.toLocaleString()} 토큰</div>
        </div>
        <div className="tile">
          <div className="label">캐시 읽기 몫</div>
          <div className="value">{pct(s.total.cache_read_input_tokens, grand)}</div>
          <div className="note">{s.total.cache_read_input_tokens.toLocaleString()} 토큰</div>
        </div>
      </div>
      {data.versions.length > 0 && <Versions rows={data.versions} kinds={data.kinds} />}
      {data.versions.length > 0 && <StructureCard versions={data.versions} pick={picked} />}
      <FeedbackCard data={data} filter={filter} reload={reloadFeedback} />
      {has ? (
        <>
          <section className="card" id="agents">
            <h2>에이전트별</h2>
            <p className="sub">막대마다 토큰 네 종류를 쌓았다. "main"은 메인 대화의 일. 칸에 마우스를 올리면 숫자가 나온다.</p>
            <Legend series={TOKEN_SERIES} />
            <TokenRows rows={fold(s.agents, MAX_AGENT_ROWS)} grand={grand} />
          </section>
          <section className="card" id="days">
            <h2>날짜별</h2>
            <p className="sub">이 PC 시간대 날짜.</p>
            <Legend series={TOKEN_SERIES} />
            <TokenRows rows={s.days} grand={grand} />
          </section>
        </>
      ) : (
        <section className="card">
          {filtered ? (
            <p>고른 기간·프로젝트에 맞는 기록이 없다. 위에서 '전체'를 누르면 다 본다.</p>
          ) : (
            <p>
              DB에 사용 기록이 없다. <code>ccusage-lens ingest</code>로 넣거나 <code>serve --demo</code>로 본다.
            </p>
          )}
        </section>
      )}
      {data.results.available && data.results.total && <ResultsCard results={data.results} kinds={data.kinds} />}
      <p className="foot">숫자만 담았다 — 대화 본문은 DB에도 화면에도 넣지 않는다. 이 서버는 이 PC 전용(로그인 없음)이다.</p>
    </main>
  );
}
