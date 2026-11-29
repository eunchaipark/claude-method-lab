# claude-method-lab — Claude Code 사용량 분석기 (`ccusage-lens`)

![tests](https://github.com/eunchaipark/claude-method-lab/actions/workflows/test.yml/badge.svg)

내 PC의 Claude Code 대화 기록을 읽어 **토큰이 어느 에이전트에 갔고, 그동안 git 커밋이 몇 개 나왔나**를 표와 HTML 보고서로 보여 준다. 일하는 방법론을 버전으로 적어 두고 버전끼리 비교하며, 숫자를 규칙에 대 본 자동 분석과 사람이 쓴 피드백을 같은 타임라인에 쌓는다.

| 보고서 (넓은 화면, `--demo`) | 좁은 화면 |
|---|---|
| <img src="docs/images/report-light.png" width="560" alt="요약 숫자, 방법론 버전 비교 막대, 피드백 타임라인"> | <img src="docs/images/report-narrow.png" width="220" alt="폰 폭에서 본 같은 보고서"> |

캡처는 모두 코드 안의 가짜 기록(`--demo`)으로 만든 것이다.

## 무엇이 다른가
[ccusage](https://github.com/ryoppippi/ccusage) 같은 도구는 날짜·세션·모델별 **합계와 비용**을 잘 보여 준다. 이 도구는 두 가지를 더 본다.
- **에이전트별로 나눈다**: 메인 대화와 하위 에이전트(`general-purpose`, `Explore`, 직접 만든 에이전트 …)의 몫을 따로 센다. "검토 에이전트가 토큰의 몇 %를 썼나"에 답한다.
- **결과(git 커밋)와 잇는다**: 같은 날 커밋 수·바뀐 줄·커밋 종류를 토큰 옆에 놓고, 만들기 커밋 1개당 토큰을 낸다.
- **방법론을 고쳐 간다**: 버전(예: "검토 많이" → "직접·작게")마다 숫자를 나란히 놓고, "캐시 읽기 97% — 같은 문맥을 다시 읽는 데 많이 쓴다"처럼 근거 숫자가 붙은 발견과 피드백을 남긴다.

## 빠른 시작
Python 3.13과 [uv](https://docs.astral.sh/uv/)가 있으면 된다. 명령줄은 설치할 외부 패키지가 없다(표준 라이브러리만). 웹 화면만 FastAPI·uvicorn과 Node가 더 든다(아래 '웹 화면').

```
uvx --from git+https://github.com/eunchaipark/claude-method-lab ccusage-lens --demo --by agent
```

저장소를 받아서 돌릴 때:
```
git clone https://github.com/eunchaipark/claude-method-lab && cd claude-method-lab
uv run ccusage-lens --demo --by agent        # 기록이 없어도 가짜 기록으로 표
uv run ccusage-lens report --demo --out demo.html   # 가짜 기록으로 보고서
uv run ccusage-lens --by agent               # 내 기록(~/.claude/projects)
uv run pytest                                # 시험
```

## 웹 화면
같은 숫자를 브라우저 한 화면으로 본다. 서버 하나(FastAPI)가 API와 화면(React)을 같이 낸다.

| 넓은 화면 (밝게, `--demo`) | 좁은 화면 (어둡게) |
|---|---|
| <img src="docs/images/web-light.png" width="560" alt="맨 위 한 줄 결론과 큰 숫자 셋, 방법론 버전 비교 막대, 구조와 병목 그림"> | <img src="docs/images/web-narrow-dark.png" width="220" alt="좁은 폭·어두운 화면에서 본 같은 화면"> |

```
cd web && npm ci && npm run build && cd ..     # 화면 빌드 (ccusage_lens/static에 들어감)
uv run --extra web ccusage-lens serve --demo   # 가짜 기록으로 → http://127.0.0.1:8765
uv run --extra web ccusage-lens serve          # 내 기록: 띄울 때 ingest 한 번 하고 DB에서 읽음
```

- **DB에 쌓기**: `ccusage-lens ingest`가 기록의 숫자만 SQLite(`~/.ccusage-lens/usage.db`)에 넣는다. 같은 `message.id`는 한 번만 들어가 몇 번 돌려도 중복이 없다. Claude Code가 오래된 기록을 지워도(기본 30일) DB의 숫자는 남으니, 방법론 버전을 오래 비교할 수 있다.
- **화면 순서(질문 순)**: ① 결론 — "이 기간에 쓴 토큰은 N. 지금 버전에서는 X%가 ○○에 갔다(병목). 하루 토큰은 앞 버전보다 Y% 적다" 한 문장과 큰 숫자 셋, 토큰이 간 칸 막대 ② 방법론 버전 비교 — 버전마다 무엇을 바꿨나와 하루 토큰·만들기 커밋 1개당 토큰 막대(▼▲는 앞 버전 대비) ③ 구조와 병목 ④ 세부 숫자 — 에이전트별·날짜별·커밋(접어 둠) ⑤ 피드백 — 버전별 타임라인과 쓰기. 맨 아래 낱말 풀이.
- **고르는 줄**: 맨 위에서 최근 7일·30일·전체·버전마다 고르거나, 날짜·프로젝트를 직접 고른다(프로젝트는 쉼표로 여럿). 조건은 주소(`?since=…&until=…&project=…`)에 남아 새로 고쳐도 같다. 목록은 `/api/projects`.
- **보는 규칙**: 낱말은 한 벌(메인 대화·하위 에이전트·다시 읽은 양(캐시 읽기)·병목, 영어 키는 화면에 내지 않음, `web/src/words.ts`), 숫자는 억·만과 %, 빨강은 병목만, 글자 크기 셋. 그래프는 손으로 쓴 SVG다(차트 라이브러리 없음).
- **구조와 병목**: 버전 탭마다 위 '구조와 병목 한눈에'와 같은 그림(손으로 쓴 SVG)에 칸별 토큰 몫을 DB에서 붙이고, 가장 큰 칸·20% 넘는 칸은 빨강 굵게, 낭비 장치는 빨강 점선, 칸을 누르면 에이전트별(v3는 세션별) 숫자. 에이전트 → 칸 대응과 그림(v4부터 더할 것)은 `~/.ccusage-lens/structure.json`(없으면 v1·v2·v3 기본값, 꼴은 `ccusage_lens/structure.py` 맨 위). <img src="docs/images/web-structure.jpg" width="560" alt="구조와 병목 칸: v1 탭, 총괄 세션 칸이 빨강 굵은 테두리(병목), 매시 예약이 빨강 점선(낭비 장치)">
- **API**: `/api/summary`·`/api/results`·`/api/projects`·`/api/versions`·`/api/versions/{이름}/breakdown`·`/api/feedback`(GET·POST)·`/api/analyze`·`/api/analyze/save`. 계산은 명령줄과 같은 함수로 하고, 문서는 `/api/docs`.
- **로컬 전용**: 기본으로 `127.0.0.1`에서만 듣고 로그인이 없다. 바깥에 열지 않는다(`--host`를 바꾸면 경고를 낸다).
- **명령줄은 그대로**: FastAPI·uvicorn은 `web` 선택 의존성이라, 명령줄만 쓰면 지금처럼 표준 라이브러리만 쓴다.
- **개발**: `serve`를 띄운 채 `cd web && npm run dev`면 화면을 고치며 본다(`/api`는 8765로 넘김).

Docker로 (기록 폴더는 읽기 전용으로 붙인다):
```
docker compose up --build    # http://127.0.0.1:8765
```
`compose.yaml`이 `~/.claude/projects`를 읽기 전용으로, `~/.ccusage-lens`를 DB·피드백 자리로 붙이고, 포트는 이 PC(127.0.0.1)에만 연다. 컨테이너 안에는 git이 없어 결과(커밋) 칸은 나오지 않는다. 날짜는 `TZ`(기본 `Asia/Seoul`) 시간대로 센다 — 다른 곳이면 `TZ=Europe/Paris docker compose up --build`처럼 띄운다. 시간대가 달랐던 때 들어간 행도 `ingest`가 매번 시각에서 날짜를 다시 맞춘다(행은 지우지 않음).

## 명령
| 명령 | 하는 일 |
|---|---|
| `ccusage-lens --by project\|session\|day\|agent` | 그 기준으로 묶은 표(입력·출력·캐시 쓰기·캐시 읽기 토큰). `--top N`(0이면 전부) |
| `ccusage-lens report` | 그래프가 든 HTML 한 파일. 기본 위치 `~/ccusage-lens-report.html`, `--out`으로 바꿈. `--no-commits`면 결과 칸을 뺌 |
| `ccusage-lens commits --by day\|session` | 토큰 옆에 커밋 수·종류·더한/뺀 줄, 만들기 커밋 1개당 토큰 |
| `ccusage-lens version add 이름 --since … --until … --note "…"` | 방법론 버전을 적어 둔다(저장소 밖 `~/.ccusage-lens/versions.json`). `version list`·`version remove`. 기간은 `YYYY-MM-DD`(그날 전체, 예전 그대로) 또는 `"YYYY-MM-DD HH:MM"`·`YYYY-MM-DDTHH:MM`(로컬 시간대, Docker는 `TZ`; `--until 17:59`는 17:59:59까지)로, 응답 하나하나와 커밋의 시각으로 거른다(`--since`·`--until`을 받는 다른 명령·웹 API도 같다). 하루 토큰의 일수는 시각 경계로 잘린 날을 **시간/24**로 센다(18:00부터면 그날 0.25일) — 걸친 날 수로 세면 같은 날을 앞뒤 버전이 1일씩 두 번 세어 짧게 걸친 쪽 하루 토큰이 터무니없이 작아지고, 시간/24면 두 버전의 그날 몫이 합쳐 1일이 된다 |
| `ccusage-lens kind add 이름 --match '정규식' --label 보고서이름` | 커밋 종류를 더하거나 기본 종류의 규칙을 바꾼다(저장소 밖 `~/.ccusage-lens/kinds.json`). 표·보고서·버전 비교가 종류 수만큼 칸을 늘린다. `kind list`·`kind remove` |
| `ccusage-lens feedback add "글" --by 사용자\|claude --tag 읽기 --version 이름` | 피드백을 적는다(저장소 밖 `~/.ccusage-lens/feedback.json`). `feedback list`·`feedback remove f3`. 보고서 '피드백' 칸에 버전별 타임라인으로 나온다 |
| `ccusage-lens analyze [--each-version] [--save]` | 숫자를 규칙에 대 보고 발견을 근거 숫자와 함께 낸다(읽기 과다·총괄 문맥·하위 에이전트 몫·에이전트 시작 비용·넘김 비용). `--save`면 Claude 피드백으로 저장(같은 것은 한 번). 규칙은 `rule list`로 보고 `~/.ccusage-lens/rules.json`으로 더하거나 바꾼다 |
| `ccusage-lens compare` | 적어 둔 버전을 나란히: 토큰·하루 평균·하위 에이전트 몫·커밋 종류·만들기 커밋 1개당 토큰, 세 축 열 `req_min`(요청 하나 걸린 분)·`rework%`·`green%`·`verdict`(앞 버전 대비 판정, `--no-network`면 Actions는 캐시만). `report`에도 '방법론 버전 비교' 칸이 들어간다 |
| `ccusage-lens retro v3` | 버전 회고(모델을 부르지 않음): 앞 버전 대비 칸별 몫·병목·하루 토큰·만들기 커밋 1개당 토큰, `docs/methods/<vN>.md` '성공 기준' 표 달성 여부(표가 없으면 '기준 없음'), 처방 규칙이 고른 개선 후보 3개, 그 버전 피드백을 `docs/methods` 꼴 초안(Mermaid 구조 그림 포함)으로 표준출력에. `--json`, `--out 파일`(있는 파일은 `--force` 없이 안 씀), `--adopt N`(후보 N을 다음 버전으로: `version add`와 NEXT.md 규칙 줄 — 바뀔 것을 먼저 보여 주고 `--yes`로 적용), `--polish`(숫자 요약만 `claude -p`에 넘겨 문장 다듬기, 기본 끔). 처방 규칙은 `~/.ccusage-lens/remedies.json`으로 더하거나 바꾼다. **'세 축' 절**: 속도(요청 하나 걸린 시간 — 세션의 첫 사람 메시지부터 그 세션의 마지막 커밋까지 중앙값)·정확성(다시 손댄 비율 = `[고침]`·되돌림 커밋 ÷ 만들기 커밋)·토큰(만들기 커밋 1개당)을 앞 버전과 견줘 업그레이드·교환·후퇴·보류로 판정, 보조 지표(기계 시간·첫 push Actions 초록·덧붙인 메시지 수·턴당 문맥·총괄 몫). 총괄 = 다른 세션을 띄운 세션(`start_session`·`hand_off_to_session` 도구 이름만 셈, 없으면 메인 대화가 가장 큰 세션). Actions 결과는 GitHub API를 토큰 없이 불러 `~/.ccusage-lens/actions.json`에 1시간 둔다(`--no-network`면 캐시만). 웹 '구조와 병목'의 "회고" 단추도 같은 것 |
| `ccusage-lens bench run --version v4 --task all --runs 2` | 표준 과제([bench.md](docs/methods/bench.md))를 본 저장소 옆 `cml-bench\<버전>-<과제>-<n>`(태그 `bench-base-1`까지만 가져온 폴더)에서 `claude -p`로 사람 없이 돌리고, 숨긴 받아들임 시험(`bench/accept/`)·전체 시험을 돌려 걸린 분·받아들임·고침 커밋·토큰·턴·첫 답 문맥을 `~/.ccusage-lens/bench.json`에 적는다(진짜 토큰이 든다). `bench show`(과제별 값·앞 버전 대비 기하평균, `--md`는 bench.md 결과 표 줄)·`bench brief`(넣을 브리프만 보기) |
| `ccusage-lens ingest` | 기록의 숫자만 SQLite(`~/.ccusage-lens/usage.db`)에 쌓는다. 다시 돌려도 중복 없음. `--db`로 위치를 바꿈 |
| `ccusage-lens serve` | 웹 화면과 API (`--extra web` 필요). 기본 `127.0.0.1:8765`, `--demo`, `--no-ingest`, `--repo` |
| `--json` | 표 대신 숫자만 든 JSON (`report` 빼고) |

모든 명령이 받는 것: `--since`·`--until YYYY-MM-DD`(이 PC 시간대 날짜), `--project <이름 일부>`(쉼표로 여럿: 폴더 이름을 바꿔 기록이 두 곳에 나뉘면 `--project SelfAudit,claude-method-lab`처럼), `--root <기록 폴더>`, `--demo`. `report`·`commits`는 `--repo <git 폴더>`도 받는다(안 주면 기록의 작업 폴더로 짐작).

## 어떻게 세나
- **같은 응답은 한 번**: 기록에는 한 응답이 여러 줄로 적힌다. 같은 `message.id`는 처음 본 줄만 센다. 깨진 줄은 건너뛰고 몇 줄인지 적는다.
- **하위 에이전트 이름**: 하위 에이전트 기록(`subagents/agent-*.jsonl`)을 부모 대화의 Task/Agent 호출과 이어 `subagent_type`을 찾는다. 못 찾으면 `meta.json`의 `agentType`, 그래도 없으면 `subagent(unknown)`. 하위 에이전트가 아니면 `main`.
- **커밋 종류**: 제목 앞부분을 규칙(정규식)에 위에서부터 맞춰 처음 맞는 종류로 나눈다. 기본은 만들기 `[T..]`·`[만들기]`·`[구현]`, 정리 `[총괄]`·`[정리]`, 문서 `[문서]`·`[기록]`, 설계 `[설계]`, 나머지는 그 밖. 일하는 방식이 바뀌어 역할이 늘면 `kind add review --match '\[검토' --label 검토`처럼 더한다. '만들기 커밋 1개당 토큰'은 `build` 종류로 센다.
- **자동 분석의 지표**: 캐시 읽기 몫, 메인 대화 몫, 하위 에이전트 몫, 하위 에이전트 1회(같은 agentId)당 캐시 쓰기, 정리 커밋 ÷ 만들기 커밋 등. 기준값(예: 캐시 읽기 90%)은 출발점일 뿐이라 `rules.json`으로 바꾼다.
- **커밋을 세션에 붙이기(어림)**: 커밋 바로 앞 60분 안에 응답이 있던 세션이 만든 것으로 본다. 없으면 `(no session)`. 세션 둘이 겹쳐 일하면 틀릴 수 있다.

## 개인정보
- 대화 본문·도구 결과·커밋 본문·diff·파일 경로는 읽어도 출력하지 않는다. 나오는 것은 숫자·프로젝트 폴더 이름·세션 id·에이전트 이름·날짜뿐이다.
- 보고서 기본 위치가 저장소 밖(홈 폴더)인 것은, 진짜 숫자가 든 파일이 실수로 커밋되지 않게 하려는 것이다.
- 버전·종류 규칙·분석 규칙·피드백도 저장소 밖 `~/.ccusage-lens/`에 둔다. 피드백 글에는 코드나 경로가 들어갈 수 있어서다. 보고서는 피드백 글을 이스케이프해 넣는다.
- DB(`usage.db`)에도 숫자·이름·날짜·시각만 넣는다. 대화 본문은 넣지 않는다(시험이 확인한다). 커밋을 읽을 git 폴더를 짐작하려고 작업 폴더 경로는 함께 적는데, 이 파일은 저장소 밖에 있다.
- 웹 서버는 이 PC 전용이다. 로그인이 없으니 `--host 0.0.0.0` 같은 바깥 열기는 하지 않는다.
- 시험과 캡처는 가짜 기록으로만 한다.

## 한계
- 토큰 수만 센다. 모델별 값이 달라 비용(달러)은 내지 않는다.
- 커밋 종류는 제목 앞부분 규칙에 기대므로, 규칙에 맞지 않는 제목은 '그 밖'이 된다(`kind add`로 규칙을 더해 맞춘다).
- 큰 삭제 커밋(예: 초기화)이 있으면 '바뀐 줄 1천 줄당 토큰'이 낮게 나온다.
- 기록 형식은 Claude Code 내부 형식이라 바뀌면 다시 맞춰야 한다.
- 버전은 날짜 단위라, 방법론을 하루 중간에 바꾸면 그날은 한 버전에만 들어간다.

## 만든 이유
앞 판 프로젝트(여러 에이전트로 보안 점검 실험)에서 토큰을 많이 썼는데 무엇이 완성됐는지 보이지 않았다. 손으로 나눠 보니 토큰의 65%가 코드 만들기 밖(검토·문서 맞추기·정리)에 쓰였다. 그 분석을 도구로 만들었다. 이 도구의 `commits`로 앞 판을 다시 보면 커밋 161개 중 정리가 43%, 만들기가 30%였다.

앞 판 전체는 태그 `archive/before-reset-1128`에 있다.

## 방법론 버전 기록
일하는 방식을 버전으로 바꿔 가며 이 도구로 잰다(`ccusage-lens version list`·`compare`). 버전마다 무엇이었고 무엇이 별로였고 어디서 낭비했는지를 한 장씩 적었다. 끝난 버전은 git 태그로 그때 파일 전체를 볼 수 있다.

**평가 틀**([docs/methods/README.md](docs/methods/README.md)): 버전은 속도(요청 하나 걸린 시간)·정확성(다시 손댄 비율)·토큰(만들기 커밋 1개당 토큰) 세 축으로 나란히 본다. 한 점수로 묶지 않는다. 우선순위는 정확성 > 속도 > 토큰이고, 앞 버전과 ±15% 안이면 같음으로 본다. 판정은 업그레이드·교환·후퇴·보류 넷이다. 버전 진행 → `retro` → 회고 세션이 후보를 냄 → 사용자가 고름 → 다음 버전을 끝없이 되풀이한다.

| 버전 | 기간 | 한 줄 | 하루 토큰 | 커밋 중 정리·만들기 | 기록 · 태그 |
|---|---|---|---|---|---|
| v1 분업 | 11-17 ~ 11-23 | 총괄 + 역할 에이전트, 명세 먼저, 파일 주인, 검토 둘 | 1.12억 | 37% · 28% | [v1](docs/methods/v1.md) · `method-v1` |
| v2 경량화 | 11-24 ~ 11-27 | 검토 하나·높음 중간만 반려, 작업 쌍 측정, 구조는 그대로 | 1.30억 | 42% · 31% | [v2](docs/methods/v2.md) · `method-v2` |
| v3 세션 하나 | 11-28 ~ 11-29 17:59 | 세션 하나가 직접, 단계마다 새 세션, 문서는 README | 0.98억 (시각 경계로 다시 잰 값, 날짜 경계일 때 0.79억) | 13% · 30% | [v3](docs/methods/v3.md) |
| v4 총괄도 교대 | 11-29 18:00 ~ | 총괄 세션도 단계 하나만 맡고 NEXT.md 남기고 닫음, 문맥 40%면 교대 | (진행 중) | – | [v4](docs/methods/v4.md) |

v2는 '가볍게' 하려 했지만 하루 토큰이 오히려 늘었다 — 규칙 몇 개가 아니라 에이전트 수 × 문서 크기 × 넘김 횟수가 비용의 뿌리였다([v2](docs/methods/v2.md) '배운 것').

### 구조와 병목 한눈에

범례: 사람(회색 둥근 칸) · 세션(파랑) · 에이전트(보라) · 검토(주황) · 문서·기록(초록 원통) · 갈림(노랑 마름모) · **빨강 굵은 칸 = 토큰이 가장 많이 간 곳(병목)** · 빨강 점선 = 낭비로 본 장치. 칸의 %는 그 버전 토큰 합에서의 몫(`ccusage-lens --by agent`·`--by session`, 캐시 읽기 포함 — 캐시 읽기가 96~98%라 '다시 읽은 양'에 가깝다).

#### v1 분업 — 총괄 31.6% + 설계 21.5%가 병목

```mermaid
flowchart TD
  U([사용자]):::person -->|"말 한 줄"| L["총괄 세션 · 상주<br/>31.6% · 2.48억"]:::hot
  L -->|"명세 절"| SE["문서 에이전트<br/>6.9%"]:::doc
  SE --> SPEC[("명세 문서<br/>기능명세 31.7만 자")]:::doc
  L -->|"초안"| TP["태스크 초안<br/>0.9%"]:::agent
  TP --> TM[("Taskmaster")]:::doc
  L -->|"배정문"| LANE["레인 에이전트 6종<br/>29.8%"]:::agent
  SPEC -.->|"매번 처음부터 읽기"| LANE
  LANE --> RV["검토 둘<br/>보안 5.2% + 명세 3.4%"]:::review
  RV --> D{"높음·중간·낮음<br/>하나라도?"}:::decision
  D -->|"있음: 반려"| LANE
  D -->|"없음"| M["총괄이 main 병합"]:::session
  M --> DR["기록 에이전트<br/>0.1%"]:::agent
  LANE -.->|"남의 파일: 요청"| DE["설계 에이전트<br/>21.5% · 1.69억"]:::hot
  DE -.->|"CR"| SE
  DE --> RV
  CRON[["매시 자동 진행 예약"]]:::waste --> L
  classDef person fill:#eeeeee,stroke:#777,color:#111
  classDef session fill:#dbeafe,stroke:#2563eb,color:#111
  classDef agent fill:#ede9fe,stroke:#7c3aed,color:#111
  classDef review fill:#ffedd5,stroke:#ea580c,color:#111
  classDef doc fill:#dcfce7,stroke:#16a34a,color:#111
  classDef decision fill:#fef9c3,stroke:#ca8a04,color:#111
  classDef hot fill:#fee2e2,stroke:#dc2626,stroke-width:3px,color:#111
  classDef waste fill:#ffffff,stroke:#dc2626,stroke-dasharray:5 3,color:#b91c1c
```

#### v2 경량화 — 검토는 줄였지만 총괄·설계·문서가 여전히 절반

```mermaid
flowchart TD
  U([사용자]):::person --> L["총괄 세션 · 상주<br/>25.8% · 1.34억"]:::hot
  L --> SE["문서 에이전트<br/>10.0%"]:::doc
  SE --> SPEC[("명세 + CR-008~010<br/>고침 모음")]:::doc
  L --> W{"5시간 리셋<br/>직후인가?"}:::decision
  W -->|"아니오"| WAIT[["몇 시간 대기"]]:::waste
  WAIT --> W
  W -->|"예: 병렬 쪽"| LANE["레인 에이전트<br/>30.4% · 1.58억"]:::hot
  W -->|"예: 한 세션 쪽"| SOLO["한 세션 에이전트<br/>11.3%"]:::agent
  SPEC -.->|"매번 처음부터 읽기"| LANE
  LANE --> RV["검토 하나<br/>병합 전 + 독립 검토 7.2%"]:::review
  RV --> D{"높음·중간?"}:::decision
  D -->|"있음: 반려"| LANE
  D -->|"낮음만"| LOW[("후속 목록")]:::doc
  D -->|"없음"| M["main 병합"]:::session
  SOLO -->|"검토 없이"| M
  M --> IND["독립 검토 두 번<br/>쌍 비교용"]:::waste
  IND --> CSV[("측정.csv")]:::doc
  LANE -.->|"요청"| DE["설계 에이전트<br/>14.6%"]:::hot
  DE -.->|"CR"| SE
  CRON[["매시 자동 진행 예약<br/>빈 확인 약 25번"]]:::waste --> L
  classDef person fill:#eeeeee,stroke:#777,color:#111
  classDef session fill:#dbeafe,stroke:#2563eb,color:#111
  classDef agent fill:#ede9fe,stroke:#7c3aed,color:#111
  classDef review fill:#ffedd5,stroke:#ea580c,color:#111
  classDef doc fill:#dcfce7,stroke:#16a34a,color:#111
  classDef decision fill:#fef9c3,stroke:#ca8a04,color:#111
  classDef hot fill:#fee2e2,stroke:#dc2626,stroke-width:3px,color:#111
  classDef waste fill:#ffffff,stroke:#dc2626,stroke-dasharray:5 3,color:#b91c1c
```

#### v3 세션 하나 — 오래 쓴 총괄 세션 하나가 71%

```mermaid
flowchart TD
  U([사용자]):::person -->|"한 줄 요청"| L["총괄 세션 · 오래 씀<br/>71.1% · 1.12억<br/>문맥 50만까지 쌓임"]:::hot
  L -->|"단계 + 짧은 브리프"| S["단계 세션<br/>1~3단계 5.3% · 다듬기 8.9%<br/>웹앱 8.2% · 이름 정리 5.6%"]:::session
  S -->|"코드·README 직접"| T{"시험·Actions<br/>초록?"}:::decision
  T -->|"아니오"| S
  T -->|"예"| P["main push"]:::session
  S -->|"단계 끝: 보고"| L
  LENS[["사용량 렌즈 플러그인<br/>문맥 60% 알림"]]:::agent -.-> L
  LENS --> FB[("피드백·버전 기록")]:::doc
  FB -.->|"다음 버전"| U
  classDef person fill:#eeeeee,stroke:#777,color:#111
  classDef session fill:#dbeafe,stroke:#2563eb,color:#111
  classDef agent fill:#ede9fe,stroke:#7c3aed,color:#111
  classDef review fill:#ffedd5,stroke:#ea580c,color:#111
  classDef doc fill:#dcfce7,stroke:#16a34a,color:#111
  classDef decision fill:#fef9c3,stroke:#ca8a04,color:#111
  classDef hot fill:#fee2e2,stroke:#dc2626,stroke-width:3px,color:#111
  classDef waste fill:#ffffff,stroke:#dc2626,stroke-dasharray:5 3,color:#b91c1c
```

| 버전 | 병목 (토큰 몫) | 만드는 쪽 몫 | 다음에 바꾼 것 |
|---|---|---|---|
| v1 | 총괄 31.6% · 설계 21.5% | 레인 29.8% | 검토 하나·높음 중간만 반려 → v2 |
| v2 | 총괄 25.8% · 설계 14.6% · 문서 10.0% | 레인 30.4% + 한 세션 11.3% | 역할 에이전트·명세·검토를 없애고 세션 하나로 → v3 |
| v3 | 오래 쓴 총괄 세션 71.1% (11-29까지 총괄 둘 92.5%) | 단계 세션 28.8% | 총괄도 단계마다 교대 → v4 |

라이선스: 미정
