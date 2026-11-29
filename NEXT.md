# NEXT — 다음 세션이 읽고 시작하는 한 쪽

방법론 **v4 총괄도 교대**(11-30부터, [docs/methods/v4.md](docs/methods/v4.md)): 세션은 요청 하나(또는 단계 하나)를 끝내면 이 파일을 고쳐 쓰고 닫는다. 새 요청은 새 세션에서, 이 파일과 README 필요한 절만 읽고 시작한다. 문맥 40%를 넘으면 그 자리에서 이 파일을 쓰고 교대.

## 지금 상태 (2026-11-29 저녁)
- 저장소 `eunchaipark/claude-method-lab`(옛 SelfAudit), 로컬 `C:\project\claude-method-lab`. 플러그인은 따로 `eunchaipark/claude-method-lab-plugin`(`C:\project\claude-method-lab-plugin`, usage-lens 0.2.0).
- 만든 것: `ccusage-lens` 명령줄(에이전트·날짜·프로젝트·세션별 토큰, report, commits, version·compare, kind, feedback, analyze, ingest·serve), 웹(FastAPI + SQLite + React: 요약·에이전트·날짜·결과·버전 비교·피드백·방법론 구조), Docker(`docker compose up -d --build` → http://127.0.0.1:8765, TZ 기본 Asia/Seoul), 플러그인(채팅 옆 칸 `/lens`·`/lens-feedback`·`/lens-analyze`).
- 방법론 버전: v1 분업 · v2 경량화 · v3 세션 하나 · v4 총괄도 교대(`ccusage-lens version list`, project는 `SelfAudit,claude-method-lab` — 폴더 이름을 바꿔 기록이 두 곳).
- 웹 화면(11-29 저녁 다시 그림): 맨 위 한 줄 결론과 큰 숫자 셋 → 버전 비교 → 구조와 병목 → 세부(접어 둠) → 피드백, 위에 기간·프로젝트 고르는 줄. 낱말은 `web/src/words.ts` 한 벌(메인 대화·하위 에이전트·다시 읽은 양·병목), 숫자는 억·만, 빨강은 병목만.

## 다음에 할 것 (위에서부터)
0-a. ~~웹 화면 디자인 다시~~ — **끝 (4d00091)**. 앞 세션이 남긴 기간·프로젝트 고르기는 2ed9c16으로 넣었다. Docker 확인은 0-b 세션이 함께 했다(`docker compose up -d --build` → 8765에서 새 화면·회고 칸).
0-b. ~~버전 회고 자동화 `ccusage-lens retro`~~ — **끝 (b66edd7)**. `uv run ccusage-lens retro v3`: 앞 버전 대비 칸별 몫·병목·하루 토큰·만들기 커밋당 토큰, `docs/methods/vN.md` 성공 기준 표 판정(v3는 표가 없어 '기준 없음', v4는 3줄을 읽음), 처방 규칙표(`~/.ccusage-lens/remedies.json`, 기본 8개)로 개선 후보 3개, 피드백, Mermaid 초안. `--json`·`--out`(있는 파일 안 덮음)·`--adopt N`(바뀔 것 보여 주고 `--yes`로 version add + NEXT.md 규칙 줄)·`--polish`(기본 끔). 웹 '구조와 병목'에 "회고" 단추·칸(Docker 8765에서 확인, 컨테이너에 docs/methods를 넣어 성공 기준도 읽음), Actions 초록. v3 실제 결과: 후보 1 '총괄도 교대'(오래 산 세션 몫 — 메인 대화 혼자 20% 넘은 세션 합 — 명령줄 81%, 웹 DB 68%), 2 '문맥 짧게'(다시 읽은 양 98%), 3 '띄우는 횟수 줄이기'.
   - 알아 둘 것: 명령줄(기록 파일을 읽음)과 웹(DB, 지워진 파일 기록도 남음)의 v3 합이 다르다(1.91억 vs 2.25억) — 원래 그렇다. 웹 버전 비교가 느렸던 것은 git log(한 번에 13초)를 매번 읽어서라 60초 캐시를 넣었다(56초 → 17초).
**다음은 0-c.**
0-c. **플러그인 '성공 기준 넘음 → 회고 권장' 알림** — 플러그인 저장소(`C:\project\claude-method-lab-plugin`)에서. 지금 버전의 `ccusage-lens retro <버전> --json`의 `criteria.rows[].met`이 모두 참이 되거나 `candidates`가 생기면 채팅 옆 칸에 "회고 권장" 한 줄. 3번(문맥 알림 40%)과 같이 0.3.0으로 묶어도 된다.
1. ~~태그 `method-v3`~~ — 끝 (11-29 마지막 커밋에 달고 push).
2. ~~웹 기간 고르기~~ — 끝 (2ed9c16).
3. 플러그인 문맥 알림을 v4 규칙에 맞춰 60% → 40%(`hooks/register.tsx`의 `CONTEXT_WARN`), 플러그인 저장소 버전 0.3.0으로 push.
4. 며칠 쓰고 `/lens-analyze`(또는 `ccusage-lens analyze --save`)로 v4 피드백을 쌓고, `ccusage-lens retro v4`로 v3와 견준 회고(성공 기준은 v4.md 표를 규칙으로 판정 — 총괄 몫 30% 이하 등), 후보를 고르면 `retro v4 --adopt N`(먼저 보여 주고 `--yes`). 이 회고·v5 구조 정하기는 새 세션 하나를 **effort xhigh**로(아래 '지킬 것').
- 미룬 것: 라이선스(사용자가 정함), 플러그인 공개 목록 등록(라이선스 필요), Docker 안 '결과'(git 없음).

## 지킬 것
- 대화 본문은 옮기지 않는다 — 저장소·출력엔 숫자·이름·시각만.
- 커밋은 경로를 적어서, 제목 앞에 `[만들기]`·`[정리]`·`[문서]` 접두어(커밋 종류 셈에 쓰임).
- 보고는 한국어, 쉬운 말.
- **버전 바꾸기(회고·구조 다시 짜기·다음 버전 규칙 정하기)를 하는 세션만 생각 깊이 '아주 높음'(effort xhigh)으로 띄운다** (사용자 11-29). 근거: 구조 결정 하나가 그 버전 내내 토큰을 좌우한다(v3 총괄 몫 92.5%). 그래서 결정 세션 한 번에 더 쓰는 편이 싸다. 만들기·고치기 세션은 지금 깊이 그대로. 이 결정 세션의 토큰은 `retro`에서 따로 보이게 세션 제목에 '회고'를 넣는다.
