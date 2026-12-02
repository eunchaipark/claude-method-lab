# NEXT — 다음 세션이 읽고 시작하는 한 쪽

방법론 **v4 총괄도 교대**(11-29 18:00부터, [docs/methods/v4.md](docs/methods/v4.md)): 세션은 요청 하나(또는 단계 하나)를 끝내면 이 파일을 고쳐 쓰고 닫는다. 새 요청은 새 세션에서, 이 파일과 README 필요한 절만 읽고 시작한다. 문맥 40%를 넘으면 그 자리에서 이 파일을 쓰고 교대.

**고리 (끝없이 반복)**: 버전 시작 → 표준 과제([bench.md](docs/methods/bench.md), 3개 × 2번) → 할 일 목록([backlog.md](docs/methods/backlog.md))에서 위에서부터 → 충분한 양(표준 과제 6번 + 만들기 커밋 20개, 7일 지나면 '표본 작음'으로 그대로) → `ccusage-lens retro` → 회고 세션(effort xhigh)이 후보 3개·추천 하나 → 사용자가 고름 → 다음 버전. 판정 틀과 근거는 [평가 틀 '실험 기준'](docs/methods/README.md#실험-기준-11-29-밤): 속도·토큰은 표준 과제로, 정확성은 실제 일로, 우선순위 정확성 > 속도 > 토큰.

## 지금 상태 (2026-11-29 밤)
- 저장소 `eunchaipark/claude-method-lab`(옛 SelfAudit), 로컬 `C:\project\claude-method-lab`. 플러그인은 따로 `eunchaipark/claude-method-lab-plugin`(`C:\project\claude-method-lab-plugin`, usage-lens 0.3.0).
- 만든 것: `ccusage-lens` 명령줄(토큰 표, report, commits, version·compare, kind, feedback, analyze, ingest·serve, retro — 세 축 판정), 웹(FastAPI + SQLite + React), Docker(`docker compose up -d --build` → http://127.0.0.1:8765), 플러그인(`/lens`·`/lens-feedback`·`/lens-analyze`, 회고 권장 알림).
- 방법론 버전: v1 분업 · v2 경량화 · v3 세션 하나(~11-29 17:59) · v4 총괄도 교대(11-29 18:00~). project는 `SelfAudit,claude-method-lab`.
- v4 지금: 만들기 커밋 7개(b01 포함), 표준 과제 0번 → **보류**. 지금 숫자로는 후퇴 쪽(다시 손댄 비율 16.7% — [고침] 1개, 요청 하나 16분).

## 다음에 할 것 — v4가 지금 할 순서 ("다음 해"면 맨 위 줄 하나를 새 세션으로)
1. **v4 표준 과제 실제로 돌리기** — b01 끝(8989ddd), 새 세션(보통 깊이, 짧게). **막힘(12-02)**: 이 컴퓨터의 `claude` 명령줄이 로그인 안 됨(`claude auth status` → loggedIn false, 데스크톱 앱 로그인과 따로) — 사용자가 터미널에서 `claude` → `/login` 한 번 해야 한다. 그 전엔 돌림 0번(첫 시도는 모델을 못 불러 숫자 없이 지움, 도구 고침 b671260: 이런 돌림은 적지 않고 멈춤·자식에 데스크톱 환경변수 안 넘김). 로그인 뒤 `claude auth status`가 true면 아래대로. 명령 한 줄:
   `uv run ccusage-lens bench run --version v4 --task all --runs 2`
   브리프: "`NEXT.md`와 bench.md '도구'·'몇 번 돌리나'만 읽고 시작. 위 명령을 배경으로 돌리고(1,600만~3,000만 토큰, 1~3시간 — 주간 한도가 남는 밤에), `bench show`가 '세 번째'를 표시한 과제는 `--task bN --runs 1`로 한 번 더, `bench show --md` 줄을 bench.md '결과' 표에 넣어 `[문서] bench v4 결과` 커밋·push." 먼저 `bench brief --version v4 --task b1`로 브리프를 보고, 작은 과제 하나(`--task b1 --runs 1`)로 길이 뚫렸는지 본 뒤 나머지를 돌리면 헛돌림이 준다.
2. **b02 `retro --adopt` 시각 경계** (작음) — 새 세션. "backlog b02 끝 기준대로, 커밋 `[만들기] b02 …`."
3. **b03 실험 기준을 retro 판정에** (중간) — 새 세션. "backlog b03 끝 기준대로: 보류 조건(bench 6 + 만들기 20, 7일), 다시 손댄 비율 10%p, 할 일 번호로 크기별, bench.json 읽어 섞은 판정(README '같은 잣대'). 커밋 `[만들기] b03 …`." — 이것 전에는 retro가 아직 예전 규칙(만들기 10개·온전한 날 3일)으로 '보류'를 낸다.
4. **b04 → b05 → …** backlog 위에서부터 한 줄에 새 세션 하나. 커밋 제목에 번호, 끝나면 backlog '한 버전·커밋' 칸 채움.
5. **충분한 양이 되면 `retro v4` 두 번째 회고** — 새 세션 **effort xhigh**, 제목에 '회고'. 만들기 커밋은 11-29 18:00부터 센다(지금 6개). 후보를 고르면 `retro v4 --adopt N`(먼저 보여 주고 `--yes`). b02 전이면 새 버전 시작을 `version add --since "YYYY-MM-DD HH:MM"`으로 고쳐 적는다. **retro 자동 후보 번호는 v4.md 번호와 다르다** — 먼저 `retro v4`로 번호를 본다.
6. (선택) **v1 흉내 bench 한 번** — 주간 한도가 남을 때만(1,500만~2,500만). `bench run --version v1 --task all --runs 1`, bench.md '방식' v1 단락으로.
- 미룬 것: 라이선스(사용자가 정함), 플러그인 공개 목록 등록(라이선스 필요).

## 끝난 것 (자세한 것은 git log·v4.md)
- 0-a 웹 화면 다시(4d00091) · 0-b `retro`(b66edd7) · 0-c 플러그인 회고 권장 알림(플러그인 989db3f, v0.3.0) · 0-d 버전 경계 시각(4ecf69f) · 0-e v4 첫 회고(v4.md '첫 회고') · 0-f 세 축 재기 + 총괄 = 다른 세션을 띄운 세션(0395f6f, 고침 4db0e64) · 실험 기준·표준 과제·할 일 목록(0ff883f) · **b01 `ccusage-lens bench`**(8989ddd, 태그 `bench-base-1` = 79cd16e, GitHub에도) — 숨긴 시험 14개가 시작 커밋에서 모두 실패·손으로 만든 정답에서 모두 통과, 가짜 claude 대역으로 끝까지 돌려 봄. 진짜 `claude -p`는 아직 한 번도 안 돌림.
- 알아 둘 것: 명령줄(기록 파일)과 웹(DB, 지워진 기록도 남음) 값은 조금 다르다. Docker 안에는 git이 없어 정확성·토큰 축은 '못 잼'(b11). 되돌림은 제목이 `Revert`로 시작·`[되돌림`·접두어 바로 뒤 첫 낱말이 '되돌림'일 때만 센다. v1·v2의 요청 하나 걸린 시간은 요청 경계가 기록에 없어 뜻이 약하다.

## 지킬 것
- 대화 본문은 옮기지 않는다 — 저장소·출력엔 숫자·이름·시각만.
- 커밋은 경로를 적어서, 제목 앞에 `[만들기]`·`[고침]`·`[정리]`·`[문서]` 접두어(커밋 종류 셈에 쓰임), 할 일 목록 일이면 바로 뒤에 번호(`[만들기] b03 …`). `[고침]`은 앞서 넣은 것을 바로잡는 커밋 — 정확성 축 '다시 손댄 비율'이 이것을 센다.
- 표준 과제는 본 저장소에서 하지 않는다 — `C:\project\cml-bench\…` 복제본에서만(버전 숫자에 섞이지 않게).
- 보고는 한국어, 쉬운 말.
- **버전 바꾸기(회고·구조 다시 짜기·다음 버전 규칙·실험 기준 정하기)를 하는 세션만 effort xhigh** (사용자 11-29). 근거: 구조 결정 하나가 그 버전 내내 토큰을 좌우한다(v3 총괄 몫 92.5%). 만들기·고치기 세션은 지금 깊이 그대로. 결정 세션은 제목에 '회고'를 넣는다.
