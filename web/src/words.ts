// 화면 용어표: 화면에 나오는 낱말은 모두 여기서 온다. 영어 키(main·cache_read_input_tokens·subagent_share …)는
// 화면에 그대로 내지 않고 이 표의 말로 바꾼다. README·docs/methods와 같은 말을 쓴다.
import { amount } from "./format";

export const W = {
  main: "메인 대화", // agent = main: 세션이 하위 에이전트에 맡기지 않고 직접 한 일
  sub: "하위 에이전트",
  read: "다시 읽은 양", // cache_read_input_tokens
  write: "새로 기억한 양", // cache_creation_input_tokens
  out: "Claude가 쓴 양", // output_tokens
  in: "새로 넣은 양", // input_tokens
  hot: "병목",
  version: "방법론 버전",
  perDay: "하루 토큰",
  perBuild: "만들기 커밋 1개당 토큰",
  retro: "회고",
  candidates: "개선 후보",
};

// 알려진 에이전트 종류 → 한국어. 모르는 이름(사용자가 만든 에이전트)은 그대로 낸다.
const AGENTS: Record<string, string> = {
  main: W.main,
  "general-purpose": "범용 에이전트",
  Explore: "탐색 에이전트",
  Plan: "계획 에이전트",
  "code-reviewer": "코드 검토 에이전트",
  "statusline-setup": "상태줄 설정 에이전트",
  "claude-code-guide": "안내 에이전트",
};

export function agentName(key: string): string {
  return AGENTS[key] ?? key;
}

// 프로젝트 폴더 이름(C--work-demo-shop)에서 드라이브 앞머리만 뗀다. 값은 그대로 쓴다.
export function projectName(key: string): string {
  return key.replace(/^[A-Za-z]--/, "");
}

// 자동 분석 근거의 지표 키 → 말과 숫자 꼴
const METRICS: Record<string, [string, "share" | "ratio" | "tokens"]> = {
  cache_read_share: [`${W.read} 몫`, "share"],
  main_share: [`${W.main} 몫`, "share"],
  subagent_share: [`${W.sub} 몫`, "share"],
  output_share: [`${W.out} 몫`, "share"],
  start_cost_per_run: [`${W.sub} 한 번 띄울 때 새로 기억한 양`, "tokens"],
  cleanup_to_build: ["정리 커밋 ÷ 만들기 커밋", "ratio"],
  tokens_per_build_commit: [W.perBuild, "tokens"],
};

function show(v: number, how: "share" | "ratio" | "tokens"): string {
  if (how === "share") return `${Math.round(v * 100)}%`;
  if (how === "ratio") return `${v.toFixed(2)}배`;
  return amount(v);
}

export function evidence(e: Record<string, unknown> | null | undefined): string | undefined {
  if (!e || typeof e.metric !== "string" || typeof e.value !== "number") return undefined;
  const [label, how] = METRICS[e.metric] ?? [e.metric, "ratio"];
  const th = typeof e.threshold === "number" ? show(e.threshold, how) : String(e.threshold);
  const op = e.op === ">" ? "넘음" : e.op === "<" ? "밑돎" : String(e.op);
  return `근거: ${label} ${show(e.value, how)} (기준 ${th} ${op})`;
}

// 맨 아래 낱말 풀이
export const GLOSSARY: [string, string][] = [
  [W.main, "세션이 하위 에이전트에 맡기지 않고 직접 한 일. 총괄 세션·단계 세션이 모두 여기 든다."],
  [W.sub, "세션이 일을 맡기려고 띄운 에이전트(탐색·검토 등)."],
  [W.read, "답할 때마다 앞 대화를 다시 읽은 토큰(캐시 읽기). 문맥이 길수록 커진다."],
  [W.hot, "토큰이 가장 많이 간 칸, 또는 20%를 넘는 칸. 화면에서 빨강은 이것만 뜻한다."],
  [W.retro, "버전 하나를 앞 버전과 견주어 병목·성공 기준·개선 후보를 규칙으로 낸 것(모델을 부르지 않음). 명령줄 ccusage-lens retro."],
  [W.version, "일하는 방식(v1 분업, v2 경량화 …). 기간으로 나눠 숫자를 비교한다."],
];
