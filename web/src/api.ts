// ccusage-lens serve의 API 꼴. 파이썬 쪽(ccusage_lens/web.py)과 같은 이름을 쓴다.

export type Row = {
  key: string;
  messages: number;
  input_tokens: number;
  output_tokens: number;
  cache_creation_input_tokens: number;
  cache_read_input_tokens: number;
  total: number;
};

export type Summary = {
  source: "db" | "demo";
  last_ingest: string | null;
  total: Omit<Row, "key">;
  sessions: number;
  agents: Row[];
  days: Row[];
  projects: Row[];
};

// 커밋 종류 칸(build·cleanup·…)은 규칙 파일로 늘어나므로 열린 꼴로 둔다.
export type ResultRow = {
  key: string;
  tokens: number;
  commits: number;
  lines_added: number;
  lines_deleted: number;
  tokens_per_build_commit: number | null;
  tokens_per_1k_lines: number | null;
  [kind: string]: number | string | null;
};

export type Results = { available: boolean; rows: ResultRow[]; total: ResultRow | null };

export type Finding = {
  rule: string;
  tag: string;
  text: string;
  evidence: { metric: string; value: number; op: string; threshold: number };
};

export type VersionRow = {
  name: string;
  project: string | null;
  since: string | null;
  until: string | null;
  note: string;
  first_day: string | null;
  last_day: string | null;
  active_days: number;
  counted_days?: number; // 시각 경계로 잘린 날은 시간/24로 센 일수(하루 토큰의 분모)
  tokens: number;
  tokens_per_day: number | null;
  subagent_tokens: number;
  agents: Record<string, number>;
  commits: Record<string, number> | null;
  tokens_per_build_commit?: number | null;
  findings: Finding[];
  // 세 축 (docs/methods/README.md 평가 틀). 이름은 retro·compare JSON과 같다.
  request_minutes_median?: number | null;
  rework_ratio?: number | null;
  first_push_green?: number | null;
  lead_share?: number | null; // 총괄(다른 세션을 띄운 세션) 몫
  axes?: Axis[];
  verdict?: Verdict;
};

export type AxisStatus = "better" | "same" | "worse" | null;
export type Axis = { axis: "accuracy" | "speed" | "tokens"; label: string; metric: string; now: number | null; before: number | null; status: AxisStatus; status_label: string };
export type Verdict = { verdict: "upgrade" | "trade" | "regress" | "hold"; label: string; why: string; lean: string | null; lean_label: string | null };

export type Feedback = {
  id: string;
  text: string;
  by: "user" | "claude";
  tags: string[];
  version: string | null;
  since: string | null;
  until: string | null;
  created: string;
  evidence: (Record<string, unknown> & { rule?: string }) | null;
};

export type Kind = { name: string; label: string };

// 방법론 구조 그림 (/api/versions/{name}/breakdown). 칸·화살표는 structure.json에서 온다.
export type DNode = {
  id: string;
  label: string;
  kind: string; // person · session · agent · review · doc · store · decision · waste
  shape: "rect" | "pill" | "cylinder" | "diamond" | "sub";
  x: number; // 가운데 점
  y: number;
  w: number;
  h: number;
  waste?: boolean;
};

export type DEdge = { from: string; to: string; label?: string; dashed?: boolean; via?: [number, number][]; offset?: [number, number]; label_at?: [number, number] };

export type Diagram = { version: string; title?: string; width: number; height: number; main_rest?: string; nodes: DNode[]; edges: DEdge[] };

export type Share = { key: string; total: number; share: number };

export type NodeTokens = { label: string; total: number; share: number; in_diagram: boolean; agents: Share[]; sessions: Share[] };

export type Breakdown = {
  version: string;
  tokens: number;
  hot_share: number;
  diagram: Diagram | null;
  nodes: Record<string, NodeTokens>;
  hot: string[];
  sessions: (Share & { node: string | null })[];
  session_count: number;
};

// 버전 회고 (/api/versions/{name}/retro, retro --json과 같은 꼴 + markdown 초안)
export type RetroVersion = { name: string; key: string; since: string | null; until: string | null; note: string; project: string | null };
export type RetroNumber = { label: string; now: number | null; before: number | null; change: number | null; now_shown: string; before_shown: string };
export type RetroCandidate = {
  n: number;
  rule: string;
  title: string;
  do: string;
  why: string;
  evidence: { metric: string; label: string; value: number; op: string; threshold: number; shown: string; threshold_shown: string };
};
export type RetroCriterion = { name: string; target: string; why: string; met: boolean | null; note: string; value_shown?: string; threshold_shown?: string };
export type Retro = {
  version: RetroVersion;
  previous: RetroVersion | null;
  headline: string;
  numbers: Record<string, RetroNumber>;
  nodes: { id: string; label: string; share: number; total: number; before: number | null; delta: number | null; hot: boolean }[];
  hot: { id: string; label: string; share: number; total: number }[];
  criteria: { source: string | null; rows: RetroCriterion[]; met: number; judged: number };
  candidates: RetroCandidate[];
  matched: number;
  feedback: Feedback[];
  next_name: string | null;
  markdown: string;
};

// 화면 위 고르는 줄의 조건. 빈 값은 '제한 없음'. API의 since·until·project 인자와 같다.
export type Filter = { since: string; until: string; project: string };
export const NO_FILTER: Filter = { since: "", until: "", project: "" };

export function filterQuery(f: Filter): string {
  const q = new URLSearchParams();
  if (f.since) q.set("since", f.since);
  if (f.until) q.set("until", f.until);
  if (f.project.trim()) q.set("project", f.project.trim());
  const s = q.toString();
  return s ? `?${s}` : "";
}

export type Project = { name: string; messages: number };

async function get<T>(path: string): Promise<T> {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json() as Promise<T>;
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json() as Promise<T>;
}

// 결론 칸과 구조 칸이 같은 버전을 읽으니 한 번만 묻는다 (실패하면 다음에 다시)
const breakdowns = new Map<string, Promise<Breakdown>>();
function breakdownOnce(name: string): Promise<Breakdown> {
  let p = breakdowns.get(name);
  if (!p) {
    p = get<Breakdown>(`/api/versions/${encodeURIComponent(name)}/breakdown`);
    p.catch(() => breakdowns.delete(name));
    breakdowns.set(name, p);
  }
  return p;
}

export const api = {
  summary: (f: Filter) => get<Summary>(`/api/summary${filterQuery(f)}`),
  results: (f: Filter) => get<Results>(`/api/results${filterQuery(f)}`),
  projects: () => get<{ projects: Project[] }>("/api/projects").then((x) => x.projects),
  versions: () => get<{ versions: VersionRow[] }>("/api/versions").then((x) => x.versions),
  breakdown: (name: string) => breakdownOnce(name),
  retro: (name: string) => get<Retro>(`/api/versions/${encodeURIComponent(name)}/retro`),
  kinds: () => get<{ kinds: Kind[] }>("/api/kinds").then((x) => x.kinds),
  feedback: () => get<{ feedback: Feedback[] }>("/api/feedback").then((x) => x.feedback),
  addFeedback: (body: { text: string; tags: string[]; version: string | null }) =>
    post<Feedback>("/api/feedback", { ...body, by: "user" }),
  saveFindings: () => post<{ added: number }>("/api/analyze/save?each_version=true"),
};
