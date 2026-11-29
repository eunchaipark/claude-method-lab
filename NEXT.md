# NEXT — 다음 세션이 읽고 시작하는 한 쪽

방법론 **v4 총괄도 교대**(11-29 18:00부터, [docs/methods/v4.md](docs/methods/v4.md)): 세션은 요청 하나(또는 단계 하나)를 끝내면 이 파일을 고쳐 쓰고 닫는다. 새 요청은 새 세션에서, 이 파일과 README 필요한 절만 읽고 시작한다. 문맥 40%를 넘으면 그 자리에서 이 파일을 쓰고 교대.

**고리 (끝없이 반복)**: 버전 진행 → `ccusage-lens retro`(속도·정확성·토큰 세 축) → 회고 세션(effort xhigh)이 후보 3개·추천 하나 → 사용자가 고름 → 다음 버전. 판정 틀은 [docs/methods/README.md](docs/methods/README.md)(축마다 주 지표 하나, 한 점수로 묶지 않음, 우선순위 정확성 > 속도 > 토큰, ±15%는 같음).

## 지금 상태 (2026-11-29 저녁)
- 저장소 `eunchaipark/claude-method-lab`(옛 SelfAudit), 로컬 `C:\project\claude-method-lab`. 플러그인은 따로 `eunchaipark/claude-method-lab-plugin`(`C:\project\claude-method-lab-plugin`, usage-lens 0.3.0).
- 만든 것: `ccusage-lens` 명령줄(에이전트·날짜·프로젝트·세션별 토큰, report, commits, version·compare, kind, feedback, analyze, ingest·serve), 웹(FastAPI + SQLite + React: 요약·에이전트·날짜·결과·버전 비교·피드백·방법론 구조), Docker(`docker compose up -d --build` → http://127.0.0.1:8765, TZ 기본 Asia/Seoul), 플러그인(채팅 옆 칸 `/lens`·`/lens-feedback`·`/lens-analyze`).
- 방법론 버전: v1 분업 · v2 경량화 · v3 세션 하나 · v4 총괄도 교대(`ccusage-lens version list`, project는 `SelfAudit,claude-method-lab` — 폴더 이름을 바꿔 기록이 두 곳).
- 웹 화면(11-29 저녁 다시 그림): 맨 위 한 줄 결론과 큰 숫자 셋 → 버전 비교 → 구조와 병목 → 세부(접어 둠) → 피드백, 위에 기간·프로젝트 고르는 줄. 낱말은 `web/src/words.ts` 한 벌(메인 대화·하위 에이전트·다시 읽은 양·병목), 숫자는 억·만, 빨강은 병목만.

## 다음에 할 것 (위에서부터)
0-a. ~~웹 화면 디자인 다시~~ — **끝 (4d00091)**. 앞 세션이 남긴 기간·프로젝트 고르기는 2ed9c16으로 넣었다. Docker 확인은 0-b 세션이 함께 했다(`docker compose up -d --build` → 8765에서 새 화면·회고 칸).
0-b. ~~버전 회고 자동화 `ccusage-lens retro`~~ — **끝 (b66edd7)**. `uv run ccusage-lens retro v3`: 앞 버전 대비 칸별 몫·병목·하루 토큰·만들기 커밋당 토큰, `docs/methods/vN.md` 성공 기준 표 판정(v3는 표가 없어 '기준 없음', v4는 3줄을 읽음), 처방 규칙표(`~/.ccusage-lens/remedies.json`, 기본 8개)로 개선 후보 3개, 피드백, Mermaid 초안. `--json`·`--out`(있는 파일 안 덮음)·`--adopt N`(바뀔 것 보여 주고 `--yes`로 version add + NEXT.md 규칙 줄)·`--polish`(기본 끔). 웹 '구조와 병목'에 "회고" 단추·칸(Docker 8765에서 확인, 컨테이너에 docs/methods를 넣어 성공 기준도 읽음), Actions 초록. v3 실제 결과: 후보 1 '총괄도 교대'(오래 산 세션 몫 — 메인 대화 혼자 20% 넘은 세션 합 — 명령줄 81%, 웹 DB 68%), 2 '문맥 짧게'(다시 읽은 양 98%), 3 '띄우는 횟수 줄이기'.
   - 알아 둘 것: 명령줄(기록 파일을 읽음)과 웹(DB, 지워진 파일 기록도 남음)의 v3 합이 다르다(1.91억 vs 2.25억) — 원래 그렇다. 웹 버전 비교가 느렸던 것은 git log(한 번에 13초)를 매번 읽어서라 60초 캐시를 넣었다(56초 → 17초).
0-c. ~~플러그인 '성공 기준 넘음 → 회고 권장' 알림~~ — **끝 (플러그인 989db3f, 태그 v0.3.0)**. 세션 시작·`/lens`·`/lens-analyze` 때 `version list`에서 오늘 든 버전으로 `retro <버전> --json`을 하루 한 번(`$.store` 캐시), 기준 모두 참이거나 후보가 있으면 칸 맨 위 "회고 권장: <후보 1> — ccusage-lens retro <버전>"과 세션당 토스트 한 번.
0-d. ~~버전 경계에 시각까지~~ — **끝 (4ecf69f)**. `version add --since/--until`이 `YYYY-MM-DD`와 `"YYYY-MM-DD HH:MM"`(로컬 시간대) 둘 다 받고, 응답·커밋 시각으로 거른다(명령줄·DB·웹 API·compare·retro 같은 경계, 날짜만 쓴 예전 versions.json 그대로). 잘린 날은 시간/24로 센다(v4 첫날 0.25일). 다시 등록: v3 `2026-11-28 ~ 2026-11-29 17:59`, v4 `2026-11-29 18:00 ~`. 이 시점 v4: 명령줄 0.36억 토큰(웹 DB 0.37억), 하위 에이전트 0%, 칸 몫 총괄 38%·단계 62%, 성공 기준 3개 중 1개(만들기 커밋당 토큰).
   - 알아 둘 것: v4.md 성공 기준의 'v3 하루 0.79억'은 날짜 경계로 잰 값이다. 시각 경계로 다시 재면 v3는 0.98억(1.72억 ÷ 1.75일). 기준을 고칠지는 회고 세션이 정한다. 또 v4 첫날은 아직 6시간 안이라 하루 토큰(1.43억)이 부풀어 있다 — 며칠 쌓인 뒤 보는 게 맞다.
0-e. ~~`retro v4` 첫 회고~~ — **끝 (이 커밋, [v4.md '첫 회고'](docs/methods/v4.md))**. 후보 3개 중 **추천 1**. v4는 2시간 일해 3,970만 토큰, 실제 총괄(9cdd8799) 몫 13.2%(기준 30% 이하 달성 — retro는 가장 큰 단계 세션을 총괄로 세어 60%로 잘못 냄), 만들기 커밋 1개당 989만(v3 1,909만의 절반). 하루 토큰은 온전한 날이 없어 아직 판정 안 함. 성공 기준 v3 값을 시각 경계로 고침(0.98억·1,909만).
   - 후보: 1 총괄을 바르게 정의·재기(규칙 문구 + retro가 '세션을 띄운 세션'을 총괄로 셈) · 2 단계 세션 문맥 15만 상한·큰 단계 둘로 · 3 시작 문맥(첫 답 7.4만) 줄이기.
   - **사용자가 정할 것**: 추천 1은 v5가 아니라 v4 안의 만들기 일(버전 그대로) — 하라고 하면 새 세션 하나. v5는 며칠 더 잰 뒤 다음 회고에서. v5로 고를 때는 `retro v4 --adopt N --yes`인데, **retro의 자동 후보 번호는 v4.md 번호와 다르다**(지금 자동 1 '총괄도 교대'는 잘못 잰 숫자에서 나온 것이라 고르지 말 것) — 먼저 `retro v4`로 번호를 보고, 새 버전 시작은 `version add --since "YYYY-MM-DD HH:MM"`으로 시각을 고쳐 적는다.
   - 11-29 밤 더함: 평가를 속도·정확성·토큰 세 축으로 정함([docs/methods/README.md](docs/methods/README.md) — 지표·출처·근거, 판정 규칙, v1~v4 대략 매김). v4.md 성공 기준 표도 세 축으로 다시 씀. v3 → v4는 '보류(교환 쪽)': 정확성 같음, 토큰 좋아짐, 속도 판정 불가.
0-f. **세 축 재기 — 만들기, 새 세션 하나(보통 깊이)**. 지금 `retro`는 토큰만 잰다. 아래를 넣고 시험 통과 → push. 대화 본문은 저장·출력하지 않는다(개수·시각·도구 이름만).
   - 읽기(`reader.py`): `Record`는 그대로. `ScanResult`에 `humans: list[HumanMsg]`를 더한다 — `HumanMsg(session, ts, tagged: bool)`. type=user이고 사이드체인·isMeta·tool_result가 아니며 글이 있는 줄이다. 글이 `<`로 시작하면(세션 사이 메시지·알림) `tagged=True`. 글은 버린다. 후보 1을 함께 고르면 `spawns: dict[session, int]`도 더한다(assistant tool_use 이름이 `start_session`·`hand_off_to_session`으로 끝나는 횟수).
   - DB(`db.py`): 표 `humans(session, ts, tagged)`, (후보 1) `sessions.spawns`. 같은 줄을 두 번 넣지 않게 uuid 열쇠.
   - 커밋 종류(`kinds.py`): `Kind("fix", "고침", r"\[고침")`를 더하고, 제목에 `^Revert|되돌림`이면 `revert`로 센다.
   - Actions(새 `actions.py`): `git remote get-url origin`에서 owner/repo를 읽어 `GET https://api.github.com/repos/{owner}/{repo}/actions/runs?event=push&per_page=100`(토큰 없이, 공개 저장소)을 부른다. `run_attempt == 1`인 실행의 `head_sha → conclusion`. 캐시 `~/.ccusage-lens/actions.json`(1시간). 못 부르면 None → 표에 '못 잼'. `--no-network`면 부르지 않는다. 사용자 정보는 보내지 않는다.
   - 지표(`retro.flat_metrics`·`versions.summarize`, 이름 그대로 JSON 키):
     - 속도 `request_minutes_median`: 메인 대화가 있는 세션마다 (그 세션에 `session_of`로 붙은 마지막 커밋 시각, 없으면 마지막 응답) − (첫 `HumanMsg` 시각). 분 단위, 버전 안 중앙값. `active_hours`: 버전의 모든 응답 시각을 한 줄로 정렬해 30분 이하 틈만 더한 시간. `turns_per_build_commit` = 응답 수(message.id 한 번) ÷ 만들기 커밋. `build_commits_per_active_hour`.
     - 정확성 `rework_ratio` = (fix + revert 커밋) ÷ 만들기 커밋. `first_push_green` = 버전 안 커밋 중 Actions 실행이 있는 것의 success 비율. `followups_per_request` = 세션마다 (`tagged=False`인 HumanMsg 수 − 1)의 평균. `review_first_pass`(v1·v2용) = 제목에 '병합'이 든 커밋 중 '반려 [1-9]'가 없는 비율.
     - 토큰: 지금 것에 더해 `avg_context_per_turn` = (input + cache_write + cache_read) ÷ 응답 수. (후보 1) `lead_share` = spawns ≥ 1인 세션들의 몫.
   - 판정(`retro.py`): `DEFAULT_CRITERIA`에 `{"match": "요청 하나", "metric": "request_minutes_median"}`·`{"match": "다시 손댄", "metric": "rework_ratio"}`·`{"match": "첫 push", "metric": "first_push_green"}`. `parse_target`에 단위 `분`과 비교 `보다 짧게`(<)를 더한다. 새 절 '세 축'의 표: 축 | 주 지표 | 앞 | 지금 | 좋아짐/같음/나빠짐(±15%) → 판정 업그레이드·교환·후퇴·보류(README의 규칙 그대로, 만들기 커밋 10개 미만이거나 온전한 날 3일 미만이면 보류). JSON 키 `axes`·`verdict`.
   - `compare`에 열 `req_min`·`rework%`·`green%`을 더한다. 웹 '버전 비교'에는 세 축 칸 셋(주 지표 큰 숫자 + 판정 한 낱말).
   - 시험: fixture jsonl에 사람 메시지·태그 메시지·tool_result를 넣어 humans 개수를 맞춘다. 커밋 목록으로 rework를 맞춘다. Actions 응답 JSON fixture(네트워크 없이)로 first_push_green을 맞춘다. 판정 4가지는 각각 한 경우씩.
   - 끝 기준: `uv run ccusage-lens retro v4`에 '세 축' 절이 나온다. v4.md 성공 기준의 속도·정확성 줄이 '지표를 모른다'가 아니라 숫자로 판정된다. 시험 통과.
**다음은 0-f(세 축 재기) → 4(며칠 쓰고 다음 회고).** 사용자가 후보 1을 고르면 0-f와 같은 세션에서 같이 한다(같은 `reader.py`를 건드린다).
1. ~~태그 `method-v3`~~ — 끝 (11-29 마지막 커밋에 달고 push).
2. ~~웹 기간 고르기~~ — 끝 (2ed9c16).
3. ~~플러그인 문맥 알림 60% → 40%~~ — **끝 (플러그인 989db3f, 0.3.0)**.
4. 며칠 쓰고 `/lens-analyze`(또는 `ccusage-lens analyze --save`)로 v4 피드백을 쌓고, `ccusage-lens retro v4`로 v3와 견준 회고(성공 기준은 v4.md 표를 규칙으로 판정 — 총괄 몫 30% 이하 등), 후보를 고르면 `retro v4 --adopt N`(먼저 보여 주고 `--yes`). 이 회고·v5 구조 정하기는 새 세션 하나를 **effort xhigh**로(아래 '지킬 것').
- 미룬 것: 라이선스(사용자가 정함), 플러그인 공개 목록 등록(라이선스 필요), Docker 안 '결과'(git 없음).

## 지킬 것
- 대화 본문은 옮기지 않는다 — 저장소·출력엔 숫자·이름·시각만.
- 커밋은 경로를 적어서, 제목 앞에 `[만들기]`·`[고침]`·`[정리]`·`[문서]` 접두어(커밋 종류 셈에 쓰임). `[고침]`은 앞서 넣은 것을 바로잡는 커밋이다 — 정확성 축 '다시 손댄 비율'이 이것을 센다(11-29부터).
- 보고는 한국어, 쉬운 말.
- **버전 바꾸기(회고·구조 다시 짜기·다음 버전 규칙 정하기)를 하는 세션만 생각 깊이 '아주 높음'(effort xhigh)으로 띄운다** (사용자 11-29). 근거: 구조 결정 하나가 그 버전 내내 토큰을 좌우한다(v3 총괄 몫 92.5%). 그래서 결정 세션 한 번에 더 쓰는 편이 싸다. 만들기·고치기 세션은 지금 깊이 그대로. 이 결정 세션의 토큰은 `retro`에서 따로 보이게 세션 제목에 '회고'를 넣는다.
