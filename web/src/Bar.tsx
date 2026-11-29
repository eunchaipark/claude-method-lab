// 손으로 쓴 SVG 막대: 여러 칸을 쌓은 한 줄. x·폭을 %로 써서 화면 폭에 따라 늘고 준다.
import { useId } from "react";
import { compact, pct } from "./format";

export type Series = { key: string; label: string; color: string };

export const TOKEN_SERIES: Series[] = [
  { key: "cache_read_input_tokens", label: "캐시 읽기", color: "var(--s1)" },
  { key: "cache_creation_input_tokens", label: "캐시 쓰기", color: "var(--s2)" },
  { key: "output_tokens", label: "출력", color: "var(--s3)" },
  { key: "input_tokens", label: "입력", color: "var(--s4)" },
];

type Props = {
  name: string;
  values: Record<string, number>;
  series: Series[];
  total: number; // 이 줄의 합
  scale: number; // 가장 긴 줄의 합 (막대 길이 기준)
  unit?: string;
};

export function Bar({ name, values, series, total, scale, unit = "토큰" }: Props) {
  const clip = useId();
  if (!total || !scale) return <svg className="bar" aria-hidden="true" />;
  const full = (100 * total) / scale;
  let x = 0;
  const segs = series
    .filter((s) => values[s.key])
    .map((s) => {
      const v = values[s.key];
      const w = (100 * v) / scale;
      const seg = (
        <rect key={s.key} className="seg" x={`${x}%`} y={0} width={`${w}%`} height={14} fill={s.color}>
          <title>{`${name} · ${s.label}: ${v.toLocaleString()} (${pct(v, total)})`}</title>
        </rect>
      );
      x += w;
      // 칸 사이 2px 틈: 같은 색이 붙어 보이지 않게
      const gap =
        x < full - 0.01 ? (
          <rect key={s.key + "-gap"} x={`${x}%`} y={0} width={2} height={14} fill="var(--card)" transform="translate(-1 0)" />
        ) : null;
      return [seg, gap];
    });
  return (
    <svg className="bar" role="img" aria-label={`${name}: ${compact(total)} ${unit}`}>
      <defs>
        <clipPath id={clip}>
          <rect x={0} y={0} width={`${full}%`} height={14} rx={4} />
        </clipPath>
      </defs>
      <rect x={0} y={0} width="100%" height={14} rx={4} fill="var(--track)" />
      <g clipPath={`url(#${clip})`}>{segs}</g>
    </svg>
  );
}

export function Legend({ series }: { series: Series[] }) {
  return (
    <ul className="legend">
      {series.map((s) => (
        <li key={s.key}>
          <span className="sw" style={{ background: s.color }} />
          {s.label}
        </li>
      ))}
    </ul>
  );
}
