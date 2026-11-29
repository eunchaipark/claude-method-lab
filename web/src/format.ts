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
