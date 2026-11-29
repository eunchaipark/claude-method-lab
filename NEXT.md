# NEXT — 다음 세션이 읽고 시작하는 한 쪽

방법론 **v4 총괄도 교대**(11-30부터, [docs/methods/v4.md](docs/methods/v4.md)): 세션은 요청 하나(또는 단계 하나)를 끝내면 이 파일을 고쳐 쓰고 닫는다. 새 요청은 새 세션에서, 이 파일과 README 필요한 절만 읽고 시작한다. 문맥 40%를 넘으면 그 자리에서 이 파일을 쓰고 교대.

## 지금 상태 (2026-11-29 저녁)
- 저장소 `eunchaipark/claude-method-lab`(옛 SelfAudit), 로컬 `C:\project\claude-method-lab`. 플러그인은 따로 `eunchaipark/claude-method-lab-plugin`(`C:\project\claude-method-lab-plugin`, usage-lens 0.2.0).
- 만든 것: `ccusage-lens` 명령줄(에이전트·날짜·프로젝트·세션별 토큰, report, commits, version·compare, kind, feedback, analyze, ingest·serve), 웹(FastAPI + SQLite + React: 요약·에이전트·날짜·결과·버전 비교·피드백·방법론 구조), Docker(`docker compose up -d --build` → http://127.0.0.1:8765, TZ 기본 Asia/Seoul), 플러그인(채팅 옆 칸 `/lens`·`/lens-feedback`·`/lens-analyze`).
- 방법론 버전: v1 분업 · v2 경량화 · v3 세션 하나 · v4 총괄도 교대(`ccusage-lens version list`, project는 `SelfAudit,claude-method-lab` — 폴더 이름을 바꿔 기록이 두 곳).
- 웹 화면(11-29 저녁 다시 그림): 맨 위 한 줄 결론과 큰 숫자 셋 → 버전 비교 → 구조와 병목 → 세부(접어 둠) → 피드백, 위에 기간·프로젝트 고르는 줄. 낱말은 `web/src/words.ts` 한 벌(메인 대화·하위 에이전트·다시 읽은 양·병목), 숫자는 억·만, 빨강은 병목만.

## 다음에 할 것 (위에서부터)
0-a. ~~웹 화면 디자인 다시~~ — **끝 (4d00091)**. 앞 세션이 남긴 기간·프로젝트 고르기는 2ed9c16으로 넣었다. Docker가 꺼져 있어 `docker compose up -d --build` 확인은 못 했다(`serve --demo`와 내장 브라우저로 밝은·어두운·좁은 화면 확인). 다음 세션이 Docker로 한 번 띄워 본다.
**다음은 0-b.**
0-b. **버전 회고 자동화 `ccusage-lens retro`** (사용자 11-29: 버전마다 구조·개선사항이 계속 나와야 하니 자동화) — 0-a 다음, 새 세션 하나. 토큰을 쓰지 않는 규칙으로:
   - 지금 버전 vs 앞 버전: 칸(구조 칸)별 토큰 몫과 증감, 병목(가장 큰 칸·20% 넘는 칸), 하루 토큰·만들기 커밋 1개당 토큰, 그 버전의 성공 기준 달성 여부(`docs/methods/vN.md` 표를 규칙 파일로).
   - **병목 → 처방 규칙표**(`~/.ccusage-lens/remedies.json`, 기본값 내장): 총괄 몫 50%↑ → "총괄도 교대", 캐시 읽기 95%↑ → "문맥 짧게·세션 교대", 검토 몫 증가 → "검토 줄이기", 정리 커밋 > 만들기 → "정리 줄이기", 문서 몫 증가 → "명세 맞추기 줄이기", 에이전트 종류 많음 → "에이전트 줄이기" … 규칙으로 늘릴 수 있게.
   - 그 버전의 사용자·Claude 피드백(`feedback list`)을 붙인다.
   - 출력: `docs/methods/<버전>.md` 초안(무엇이었나·숫자·병목·개선 후보 3개·피드백, Mermaid 구조 그림) + `--json`. 후보 하나를 고르면 `version add`와 NEXT.md 규칙 줄을 바꾸는 `retro --adopt <번호>`.
   - (선택) `--polish`: 숫자 요약만(몇 천 토큰) `claude -p`에 넘겨 문장 다듬기 — 기본은 끔.
   - 웹 '방법론 구조'에 "회고" 버튼·칸, 플러그인에 "성공 기준 넘음 → 회고 권장" 알림. 시험, 커밋·push.
1. **태그 `method-v3`**: 11-29의 마지막 커밋에 `git tag -a method-v3 <커밋> -m "v3 세션 하나 끝 상태"` → `git push origin method-v3`.
2. ~~웹 기간 고르기~~ — 끝 (2ed9c16).
3. 플러그인 문맥 알림을 v4 규칙에 맞춰 60% → 40%(`hooks/register.tsx`의 `CONTEXT_WARN`), 플러그인 저장소 버전 0.3.0으로 push.
4. 며칠 쓰고 `/lens-analyze`(또는 `ccusage-lens analyze --save`)로 v4 피드백을 쌓고, `compare`로 v3와 비교 — 성공 기준은 v4.md 표(총괄 몫 30% 이하 등).
- 미룬 것: 라이선스(사용자가 정함), 플러그인 공개 목록 등록(라이선스 필요), Docker 안 '결과'(git 없음).

## 지킬 것
- 대화 본문은 옮기지 않는다 — 저장소·출력엔 숫자·이름·시각만.
- 커밋은 경로를 적어서, 제목 앞에 `[만들기]`·`[정리]`·`[문서]` 접두어(커밋 종류 셈에 쓰임).
- 보고는 한국어, 쉬운 말.
