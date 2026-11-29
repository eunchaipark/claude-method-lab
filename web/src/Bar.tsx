// 손으로 쓴 SVG 막대: 여러 칸을 쌓은 한 줄. x·폭을 %로 써서 화면 폭에 따라 늘고 준다.
import { useId } from "react";
import { amount, pct } from "./format";
import { W } from "./words";

export type Series = { key: string; label: string; color: string };

// 토큰 네 종류는 회색 단계로만 (색은 병목·세션·에이전트 같은 뜻에 아껴 둔다)
export const TOKEN_SERIES: Series[] = [
  { key: "cache_read_input_tokens", label: W.read, color: "var(--t1)" },
  { key: "cache_creation_input_tokens", label: W.write, color: "var(--t2)" },
  { key: "input_tokens", label: W.in, color: "var(--t3)" },
  { key: "output_tokens", label: W.out, color: "var(--t4)" },
];

type Props = {
  name: string;
  values: Record<string, number>;
  series: Series[];
  total: number; // 이 줄의 합
  scale: number; // 가장 긴 줄의 합 (막대 길이 기준)
  unit?: string;
  tall?: boolean;
};

export function Bar({ name, values, series, total, scale, unit = "토큰", tall }: Props) {
  const clip = useId();
  const h = tall ? 22 : 12;
  if (!total || !scale) return <svg className="bar" style={{ height: h }} aria-hidden="true" />;
  const full = (100 * total) / scale;
  let x = 0;
  const segs = series
    .filter((s) => values[s.key])
    .map((s) => {
      const v = values[s.key];
      const w = (100 * v) / scale;
      const shown = unit === "토큰" ? amount(v) : `${v.toLocaleString()}${unit}`;
      const seg = (
        <rect key={s.key} className="seg" x={`${x}%`} y={0} width={`${w}%`} height={h} fill={s.color}>
          <title>{`${name} · ${s.label}: ${shown} (${pct(v, total)})`}</title>
        </rect>
      );
      x += w;
      // 칸 사이 2px 틈: 같은 색이 붙어 보이지 않게
      const gap =
        x < full - 0.01 ? (
          <rect key={s.key + "-gap"} x={`${x}%`} y={0} width={2} height={h} fill="var(--card)" transform="translate(-1 0)" />
        ) : null;
      return [seg, gap];
    });
  const label = unit === "토큰" ? `${amount(total)} 토큰` : `${total.toLocaleString()}${unit}`;
  return (
    <svg className="bar" style={{ height: h }} role="img" aria-label={`${name}: ${label}`}>
      <defs>
        <clipPath id={clip}>
          <rect x={0} y={0} width={`${full}%`} height={h} rx={4} />
        </clipPath>
      </defs>
      <rect x={0} y={0} width="100%" height={h} rx={4} fill="var(--track)" />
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
