export function compact(n: number | null | undefined): string {
  if (n == null) return "-";
  for (const [size, unit] of [
    [1e9, "B"],
    [1e6, "M"],
    [1e3, "K"],
  ] as const) {
    if (Math.abs(n) >= size) return `${(n / size).toFixed(1)}${unit}`;
  }
  return n.toLocaleString();
}

export function pct(part: number, whole: number): string {
  return whole ? `${((100 * part) / whole).toFixed(1)}%` : "-";
}

// 한국어 큰 수: 2.48억 · 12.3만 (README 구조 그림과 같은 꼴)
export function eok(n: number | null | undefined): string {
  if (n == null) return "-";
  if (Math.abs(n) >= 1e8) return `${(n / 1e8).toFixed(2)}억`;
  if (Math.abs(n) >= 1e4) return `${(n / 1e4).toFixed(1)}만`;
  return n.toLocaleString();
}
