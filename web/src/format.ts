// 숫자 꼴은 화면 전체가 하나: 큰 수는 억·만(README 구조 그림과 같음), 몫은 %.
export function amount(n: number | null | undefined): string {
  if (n == null || !Number.isFinite(n)) return "-";
  const a = Math.abs(n);
  if (a >= 1e8) return `${(n / 1e8).toFixed(a >= 1e9 ? 1 : 2)}억`;
  if (a >= 1e6) return `${Math.round(n / 1e4).toLocaleString()}만`;
  if (a >= 1e4) return `${(n / 1e4).toFixed(1).replace(/\.0$/, "")}만`;
  return Math.round(n).toLocaleString();
}

export function pct(part: number, whole: number): string {
  return whole ? `${((100 * part) / whole).toFixed(1)}%` : "-";
}

// 앞 값에서 지금 값으로 몇 % 바뀌었나: { text: "▼32%", word: "32% 적다" }. 앞 값이 없으면 null.
export function change(now: number | null | undefined, before: number | null | undefined) {
  if (now == null || before == null || !before) return null;
  const d = (100 * (now - before)) / before;
  const n = Math.round(Math.abs(d));
  if (n === 0) return { text: "±0%", word: "비슷하다" };
  return { text: `${d < 0 ? "▼" : "▲"}${n}%`, word: `${n}% ${d < 0 ? "적다" : "많다"}` };
}
