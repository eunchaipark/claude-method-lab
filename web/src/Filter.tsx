// 화면 위 고르는 줄: 시작일·끝일, 빠른 선택(최근 7일·30일·전체·방법론 버전마다), 프로젝트(쉼표로 여럿).
// 조건은 주소(?since=…&until=…&project=…)에 남겨 새로 고침·공유해도 같게 한다.
import { useEffect, useState, type FormEvent } from "react";
import { filterQuery, NO_FILTER, type Filter, type Project, type VersionRow } from "./api";
import { projectName } from "./words";

export function readFilter(): Filter {
  const q = new URLSearchParams(window.location.search);
  // 날짜(YYYY-MM-DD) 또는 버전 경계의 시각(YYYY-MM-DD HH:MM)
  const day = (k: string) => (/^\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2})?$/.test(q.get(k) ?? "") ? q.get(k)!.replace("T", " ") : "");
  return { since: day("since"), until: day("until"), project: (q.get("project") ?? "").trim() };
}

export function writeFilter(f: Filter) {
  const url = `${window.location.pathname}${filterQuery(f)}${window.location.hash}`;
  window.history.replaceState(null, "", url);
}

export const sameFilter = (a: Filter, b: Filter) => a.since === b.since && a.until === b.until && a.project === b.project;

export function versionFilter(v: VersionRow): Filter {
  return { since: v.since ?? "", until: v.until ?? "", project: v.project ?? "" };
}

function isoDay(d: Date): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

// 오늘을 넣어 n일 (이 PC 시간대 날짜)
function lastDays(n: number, project: string): Filter {
  const end = new Date();
  const start = new Date(end);
  start.setDate(end.getDate() - (n - 1));
  return { since: isoDay(start), until: isoDay(end), project };
}

function terms(project: string): string[] {
  return project.split(",").map((t) => t.trim()).filter(Boolean);
}

// 기간을 사람 말로: "전체 기간", "11-16 ~ 11-19", 프로젝트를 골랐으면 그 이름도
export function describe(f: Filter): string {
  const md = (d: string) => d.slice(5);
  const period = f.since || f.until ? `${f.since ? md(f.since) : "처음"} ~ ${f.until ? md(f.until) : "지금"}` : "전체 기간";
  return f.project.trim() ? `${period} · ${terms(f.project).map(projectName).join(", ")}` : period;
}

type Props = {
  filter: Filter;
  onChange: (f: Filter) => void;
  versions: VersionRow[];
  projects: Project[];
  busy: boolean;
};

export function FilterBar({ filter, onChange, versions, projects, busy }: Props) {
  const [draft, setDraft] = useState<Filter>(filter);
  useEffect(() => setDraft(filter), [filter]);

  const bad = Boolean(draft.since && draft.until && draft.since > draft.until);
  const changed = !sameFilter(draft, filter);
  const quick: [string, Filter][] = [
    ["최근 7일", lastDays(7, filter.project)],
    ["최근 30일", lastDays(30, filter.project)],
    ["전체", NO_FILTER],
    ...versions.map((v) => [v.name, versionFilter(v)] as [string, Filter]),
  ];

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!bad) onChange({ ...draft, project: terms(draft.project).join(",") });
  }

  function addProject(name: string) {
    if (!name) return;
    const now = terms(draft.project);
    if (now.includes(name)) return;
    onChange({ ...draft, project: [...now, name].join(",") });
  }

  return (
    <section className="filter" aria-label="기간·프로젝트 고르기">
      <div className="quick" role="group" aria-label="빠른 선택">
        <span className="flabel">볼 기간</span>
        {quick.map(([label, f]) => {
          const on = sameFilter(f, filter);
          return (
            <button key={label} type="button" className={on ? "chip on" : "chip"} aria-pressed={on} onClick={() => onChange(f)}>
              {label}
            </button>
          );
        })}
        <span className="fnow" role="status">
          {busy ? "읽는 중…" : describe(filter)}
        </span>
      </div>
      <details className="fmore">
        <summary>날짜·프로젝트 직접 고르기</summary>
        <form className="frow" onSubmit={submit}>
          <label>
            시작일
            <input type="date" value={draft.since.slice(0, 10)} max={draft.until.slice(0, 10) || undefined} onChange={(e) => setDraft({ ...draft, since: e.target.value })} />
          </label>
          <label>
            끝일
            <input type="date" value={draft.until.slice(0, 10)} min={draft.since.slice(0, 10) || undefined} onChange={(e) => setDraft({ ...draft, until: e.target.value })} />
          </label>
          <label className="grow">
            프로젝트 (쉼표로 여럿, 이름 일부만 써도 됨)
            <input value={draft.project} onChange={(e) => setDraft({ ...draft, project: e.target.value })} placeholder="비우면 모든 프로젝트" />
          </label>
          <label>
            기록에 있는 프로젝트
            <select value="" onChange={(e) => addProject(e.target.value)}>
              <option value="">목록에서 더하기…</option>
              {projects.map((p) => (
                <option key={p.name} value={p.name} disabled={terms(draft.project).includes(p.name)}>
                  {projectName(p.name)} (응답 {p.messages.toLocaleString()}개)
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={bad || !changed}>
            적용
          </button>
          {bad && <span className="msg">시작일이 끝일보다 늦다.</span>}
        </form>
      </details>
    </section>
  );
}
