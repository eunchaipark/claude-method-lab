// 버전 회고 칸: /api/versions/{name}/retro (모델을 부르지 않는 규칙 기반). 명령줄 `ccusage-lens retro`와 같은 숫자.
// 고르기(--adopt)는 NEXT.md·버전 목록을 바꾸므로 화면에서는 하지 않고 명령만 보여 준다.
import { useEffect, useState } from "react";
import { api, type Retro } from "./api";
import { W } from "./words";

function pp(d: number | null): string {
  return d == null ? "-" : `${d >= 0 ? "+" : ""}${(100 * d).toFixed(1)}%p`;
}

function chg(c: number | null): string {
  if (c == null) return "-";
  const n = Math.round(Math.abs(100 * c));
  return n === 0 ? "±0%" : `${c < 0 ? "▼" : "▲"}${n}%`;
}

const MET: Record<string, string> = { true: "달성", false: "못 미침", null: "모름" };

export function RetroPanel({ name }: { name: string }) {
  const [data, setData] = useState<Retro | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let live = true;
    setData(null);
    setError(null);
    api
      .retro(name)
      .then((r) => live && setData(r))
      .catch((e) => live && setError(String(e)));
    return () => {
      live = false;
    };
  }, [name]);

  if (error) return <p className="sub">회고를 만들지 못했다: {error}</p>;
  if (!data) return <p className="sub">회고 만드는 중… (기록을 두 버전 읽는다)</p>;
  const v = data.version;
  const pk = data.previous?.key ?? "앞 버전";
  const cr = data.criteria;

  const copy = () => {
    navigator.clipboard?.writeText(data.markdown).then(
      () => setCopied(true),
      () => setCopied(false),
    );
  };

  return (
    <div className="retro" aria-live="polite">
      <p className="rhead">{data.headline}</p>
      <p className="sub">
        {data.previous ? `${data.previous.name}와 견준 숫자를 규칙에 대 본 결과다.` : "앞 버전이 없어 이 버전 숫자만 본다."} 모델을 부르지 않는다
        (명령줄 <code>ccusage-lens retro {v.key}</code>와 같음).
      </p>

      <h3>{W.candidates}</h3>
      {data.candidates.length ? (
        <ol className="rcands">
          {data.candidates.map((c) => (
            <li key={c.rule}>
              <b>{c.title}</b> — {c.why}
              <div className="muted">
                근거: {c.evidence.label} {c.evidence.shown} (기준 {c.evidence.threshold_shown} {c.evidence.op === ">" ? "넘음" : "밑돎"})
              </div>
              <div>할 것: {c.do}</div>
              <div className="muted">
                고르기: <code>ccusage-lens retro {v.key} --adopt {c.n}</code> (바뀔 것을 먼저 보여 주고, <code>--yes</code>로 적용)
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <p className="sub">걸린 처방 규칙이 없다. 규칙은 <code>~/.ccusage-lens/remedies.json</code>으로 더한다.</p>
      )}
      {data.matched > data.candidates.length && (
        <p className="muted">
          걸린 규칙 {data.matched}개 가운데 위 {data.candidates.length}개.
        </p>
      )}

      <h3>성공 기준</h3>
      {cr.rows.length === 0 ? (
        <p className="sub">
          기준 없음 — <code>docs/methods/{v.key}.md</code>에 '성공 기준' 표가 없다.
        </p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>기준</th>
                <th>목표</th>
                <th>실제</th>
                <th>달성</th>
              </tr>
            </thead>
            <tbody>
              {cr.rows.map((r) => (
                <tr key={r.name}>
                  <td>{r.name}</td>
                  <td>{r.target.replace(/\*\*/g, "")}</td>
                  <td>{r.value_shown ?? "-"}</td>
                  <td>
                    {MET[String(r.met)]}
                    {r.note && <span className="muted"> · {r.note}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h3>숫자 ({pk} 대비)</h3>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>숫자</th>
              <th>{pk}</th>
              <th>{v.key}</th>
              <th>증감</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(data.numbers).map(([k, n]) => (
              <tr key={k}>
                <td>{n.label}</td>
                <td>{n.before_shown}</td>
                <td>{n.now_shown}</td>
                <td>{k.endsWith("_share") ? pp(n.now != null && n.before != null ? n.now - n.before : null) : chg(n.change)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3>칸별 몫</h3>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>칸</th>
              <th>{pk}</th>
              <th>{v.key}</th>
              <th>증감</th>
            </tr>
          </thead>
          <tbody>
            {data.nodes.map((n) => (
              <tr key={n.id}>
                <td>
                  {n.label}
                  {n.hot && <span className="badge hot rbadge">{W.hot}</span>}
                </td>
                <td>{n.before == null ? "-" : `${(100 * n.before).toFixed(1)}%`}</td>
                <td>{(100 * n.share).toFixed(1)}%</td>
                <td>{pp(n.delta)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3>피드백</h3>
      {data.feedback.length ? (
        <ul className="rfb">
          {data.feedback.map((f) => (
            <li key={f.id}>
              <span className="muted">
                {f.by === "user" ? "사용자" : "Claude"} · {f.created}
              </span>{" "}
              {f.text}
            </li>
          ))}
        </ul>
      ) : (
        <p className="sub">이 버전에 적힌 피드백이 없다.</p>
      )}

      <details className="fold rdraft">
        <summary>초안 (docs/methods 꼴 · Mermaid 구조 그림 포함)</summary>
        <p className="sub">
          <button type="button" className="ghost" onClick={copy}>
            {copied ? "복사했다" : "초안 복사"}
          </button>{" "}
          저장은 명령줄로: <code>ccusage-lens retro {v.key} --out 파일</code> (있는 문서는 덮어쓰지 않음)
        </p>
        <pre>{data.markdown}</pre>
      </details>
    </div>
  );
}
