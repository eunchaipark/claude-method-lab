# NEXT — 다음 세션이 읽고 시작하는 한 쪽

방법론 **v4 총괄도 교대**(11-30부터, [docs/methods/v4.md](docs/methods/v4.md)): 세션은 요청 하나(또는 단계 하나)를 끝내면 이 파일을 고쳐 쓰고 닫는다. 새 요청은 새 세션에서, 이 파일과 README 필요한 절만 읽고 시작한다. 문맥 40%를 넘으면 그 자리에서 이 파일을 쓰고 교대.

## 지금 상태 (2026-11-29 저녁)
- 저장소 `eunchaipark/claude-method-lab`(옛 SelfAudit), 로컬 `C:\project\claude-method-lab`. 플러그인은 따로 `eunchaipark/claude-method-lab-plugin`(`C:\project\claude-method-lab-plugin`, usage-lens 0.2.0).
- 만든 것: `ccusage-lens` 명령줄(에이전트·날짜·프로젝트·세션별 토큰, report, commits, version·compare, kind, feedback, analyze, ingest·serve), 웹(FastAPI + SQLite + React: 요약·에이전트·날짜·결과·버전 비교·피드백·방법론 구조), Docker(`docker compose up -d --build` → http://127.0.0.1:8765, TZ 기본 Asia/Seoul), 플러그인(채팅 옆 칸 `/lens`·`/lens-feedback`·`/lens-analyze`).
- 방법론 버전: v1 분업 · v2 경량화 · v3 세션 하나 · v4 총괄도 교대(`ccusage-lens version list`, project는 `SelfAudit,claude-method-lab` — 폴더 이름을 바꿔 기록이 두 곳).
- 진행 중일 수 있음: 웹 기간·프로젝트 고르기(세션 'web-period'). 끝났는지는 `git log`로 본다.

## 다음에 할 것 (위에서부터)
1. **태그 `method-v3`**: 11-29의 마지막 커밋에 `git tag -a method-v3 <커밋> -m "v3 세션 하나 끝 상태"` → `git push origin method-v3`.
2. 웹 기간 고르기가 끝났는지 확인하고, 안 끝났으면 이어서(웹 화면 위쪽 고르는 줄, 주소에 조건, `/api/projects`).
3. 플러그인 문맥 알림을 v4 규칙에 맞춰 60% → 40%(`hooks/register.tsx`의 `CONTEXT_WARN`), 플러그인 저장소 버전 0.3.0으로 push.
4. 며칠 쓰고 `/lens-analyze`(또는 `ccusage-lens analyze --save`)로 v4 피드백을 쌓고, `compare`로 v3와 비교 — 성공 기준은 v4.md 표(총괄 몫 30% 이하 등).
- 미룬 것: 라이선스(사용자가 정함), 플러그인 공개 목록 등록(라이선스 필요), Docker 안 '결과'(git 없음).

## 지킬 것
- 대화 본문은 옮기지 않는다 — 저장소·출력엔 숫자·이름·시각만.
- 커밋은 경로를 적어서, 제목 앞에 `[만들기]`·`[정리]`·`[문서]` 접두어(커밋 종류 셈에 쓰임).
- 보고는 한국어, 쉬운 말.
