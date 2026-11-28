# ccusage-lens — Claude Code 사용량 분석기

![tests](https://github.com/eunchaipark/SelfAudit/actions/workflows/test.yml/badge.svg)

내 PC의 Claude Code 대화 기록을 읽어 **토큰이 어느 에이전트에 갔고, 그동안 git 커밋이 몇 개 나왔나**를 표와 HTML 보고서로 보여 준다.

| 보고서 (넓은 화면, `--demo`) | 좁은 화면 |
|---|---|
| <img src="docs/images/report-light.png" width="560" alt="에이전트별 토큰 막대와 날짜별 토큰·커밋 막대"> | <img src="docs/images/report-narrow.png" width="220" alt="폰 폭에서 본 같은 보고서"> |

캡처는 모두 코드 안의 가짜 기록(`--demo`)으로 만든 것이다.

## 무엇이 다른가
[ccusage](https://github.com/ryoppippi/ccusage) 같은 도구는 날짜·세션·모델별 **합계와 비용**을 잘 보여 준다. 이 도구는 두 가지를 더 본다.
- **에이전트별로 나눈다**: 메인 대화와 하위 에이전트(`general-purpose`, `Explore`, 직접 만든 에이전트 …)의 몫을 따로 센다. "검토 에이전트가 토큰의 몇 %를 썼나"에 답한다.
- **결과(git 커밋)와 잇는다**: 같은 날 커밋 수·바뀐 줄·커밋 종류를 토큰 옆에 놓고, 만들기 커밋 1개당 토큰을 낸다.

## 빠른 시작
Python 3.13과 [uv](https://docs.astral.sh/uv/)가 있으면 된다. 설치할 외부 패키지는 없다(표준 라이브러리만).

```
uvx --from git+https://github.com/eunchaipark/SelfAudit ccusage-lens --demo --by agent
```

저장소를 받아서 돌릴 때:
```
git clone https://github.com/eunchaipark/SelfAudit && cd SelfAudit
uv run ccusage-lens --demo --by agent        # 기록이 없어도 가짜 기록으로 표
uv run ccusage-lens report --demo --out demo.html   # 가짜 기록으로 보고서
uv run ccusage-lens --by agent               # 내 기록(~/.claude/projects)
uv run pytest                                # 시험
```

## 명령
| 명령 | 하는 일 |
|---|---|
| `ccusage-lens --by project\|session\|day\|agent` | 그 기준으로 묶은 표(입력·출력·캐시 쓰기·캐시 읽기 토큰). `--top N`(0이면 전부) |
| `ccusage-lens report` | 그래프가 든 HTML 한 파일. 기본 위치 `~/ccusage-lens-report.html`, `--out`으로 바꿈. `--no-commits`면 결과 칸을 뺌 |
| `ccusage-lens commits --by day\|session` | 토큰 옆에 커밋 수·종류·더한/뺀 줄, 만들기 커밋 1개당 토큰 |
| `ccusage-lens version add 이름 --since … --until … --note "…"` | 방법론 버전을 적어 둔다(저장소 밖 `~/.ccusage-lens/versions.json`). `version list`·`version remove` |
| `ccusage-lens kind add 이름 --match '정규식' --label 보고서이름` | 커밋 종류를 더하거나 기본 종류의 규칙을 바꾼다(저장소 밖 `~/.ccusage-lens/kinds.json`). 표·보고서·버전 비교가 종류 수만큼 칸을 늘린다. `kind list`·`kind remove` |
| `ccusage-lens compare` | 적어 둔 버전을 나란히: 토큰·하루 평균·하위 에이전트 몫·커밋 종류·만들기 커밋 1개당 토큰. `report`에도 '방법론 버전 비교' 칸이 들어간다 |
| `--json` | 표 대신 숫자만 든 JSON (`report` 빼고) |

모든 명령이 받는 것: `--since`·`--until YYYY-MM-DD`(이 PC 시간대 날짜), `--project <이름 일부>`, `--root <기록 폴더>`, `--demo`. `report`·`commits`는 `--repo <git 폴더>`도 받는다(안 주면 기록의 작업 폴더로 짐작).

## 어떻게 세나
- **같은 응답은 한 번**: 기록에는 한 응답이 여러 줄로 적힌다. 같은 `message.id`는 처음 본 줄만 센다. 깨진 줄은 건너뛰고 몇 줄인지 적는다.
- **하위 에이전트 이름**: 하위 에이전트 기록(`subagents/agent-*.jsonl`)을 부모 대화의 Task/Agent 호출과 이어 `subagent_type`을 찾는다. 못 찾으면 `meta.json`의 `agentType`, 그래도 없으면 `subagent(unknown)`. 하위 에이전트가 아니면 `main`.
- **커밋 종류**: 제목 앞부분을 규칙(정규식)에 위에서부터 맞춰 처음 맞는 종류로 나눈다. 기본은 만들기 `[T..]`·`[만들기]`·`[구현]`, 정리 `[총괄]`·`[정리]`, 문서 `[문서]`·`[기록]`, 설계 `[설계]`, 나머지는 그 밖. 일하는 방식이 바뀌어 역할이 늘면 `kind add review --match '\[검토' --label 검토`처럼 더한다. '만들기 커밋 1개당 토큰'은 `build` 종류로 센다.
- **커밋을 세션에 붙이기(어림)**: 커밋 바로 앞 60분 안에 응답이 있던 세션이 만든 것으로 본다. 없으면 `(no session)`. 세션 둘이 겹쳐 일하면 틀릴 수 있다.

## 개인정보
- 대화 본문·도구 결과·커밋 본문·diff·파일 경로는 읽어도 출력하지 않는다. 나오는 것은 숫자·프로젝트 폴더 이름·세션 id·에이전트 이름·날짜뿐이다.
- 보고서 기본 위치가 저장소 밖(홈 폴더)인 것은, 진짜 숫자가 든 파일이 실수로 커밋되지 않게 하려는 것이다.
- 시험과 캡처는 가짜 기록으로만 한다.

## 한계
- 토큰 수만 센다. 모델별 값이 달라 비용(달러)은 내지 않는다.
- 커밋 종류는 제목 앞부분 규칙에 기대므로, 규칙에 맞지 않는 제목은 '그 밖'이 된다(`kind add`로 규칙을 더해 맞춘다).
- 큰 삭제 커밋(예: 초기화)이 있으면 '바뀐 줄 1천 줄당 토큰'이 낮게 나온다.
- 기록 형식은 Claude Code 내부 형식이라 바뀌면 다시 맞춰야 한다.

## 만든 이유
앞 판 프로젝트(여러 에이전트로 보안 점검 실험)에서 토큰을 많이 썼는데 무엇이 완성됐는지 보이지 않았다. 손으로 나눠 보니 토큰의 65%가 코드 만들기 밖(검토·문서 맞추기·정리)에 쓰였다. 그 분석을 도구로 만들었다. 이 도구의 `commits`로 앞 판을 다시 보면 커밋 161개 중 정리가 43%, 만들기가 30%였다.

앞 판 전체는 태그 `archive/before-reset-1128`에 있다.

라이선스: 미정
