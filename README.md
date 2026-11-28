# SelfAudit — Claude Code 사용량 분석기

내 PC의 Claude Code 대화 기록을 읽어 **토큰이 어떤 일에 갔고, 그 결과 무엇이 완성됐나**를 보여 준다.
예: "이번 주 토큰의 35%가 코드 만들기, 18%가 검토, 16%가 문서 맞추기 — 커밋 130개 중 60개가 정리 커밋".

왜: 2026-11 앞 판(REA 실험)에서 토큰을 많이 썼는데 무엇이 완성됐는지 보이지 않았다. 그때 손으로 한 분석을 도구로 만든다.
비슷한 도구(ccusage 등)는 일·세션별 합계를 보여 준다. 이 도구는 **에이전트·작업 종류별로 나누고 git 커밋(결과)과 잇는 것**이 다르다.

## 단계
1. **명령줄 도구**: `~/.claude/projects/**/*.jsonl`(하위 에이전트 기록 포함)에서 사용량만 읽어 표로 — 프로젝트·세션·날짜·에이전트별 입력·출력·캐시 쓰기·캐시 읽기 토큰. 같은 `message.id`는 한 번만 센다.
2. **보고서 한 장**: 같은 숫자를 그래프가 든 HTML 한 파일로(서버 없음).
3. **결과와 잇기**: 같은 시간대의 git 커밋 수·바뀐 줄과 나란히 — "토큰 대비 완성된 것".

## 쓰는 법 (1단계)
```
uv run python -m ccusage_lens                       # 프로젝트별, 상위 20개
uv run python -m ccusage_lens --by agent --project SelfAudit --since 2026-11-24 --until 2026-11-28
uv run python -m ccusage_lens --by day --json       # 숫자만 든 JSON
uv run pytest                                       # 가짜 기록으로 시험
```
- `--by project|session|day|agent`, `--top N`(0이면 전부), `--root <폴더>`(기본 `~/.claude/projects`).
- 날짜는 기록의 UTC 시각을 이 PC 시간대로 바꿔 나눈다.
- 에이전트 이름: 부모 기록의 Task/Agent 호출 `subagent_type`(결과 줄의 `agentId`나 `meta.json`의 `toolUseId`로 이음). 못 찾으면 `meta.json`의 `agentType`. 하위 에이전트가 아닌 줄은 `main`.
- 깨진 줄은 건너뛰고 몇 줄인지 표 밑에 적는다. 같은 `message.id`는 처음 본 한 줄만 센다.

## 보고서 (2단계)
```
uv run python -m ccusage_lens report --project SelfAudit --since 2026-11-24 --until 2026-11-28
```
- HTML 한 파일: 맨 위 숫자 셋(총 토큰·하위 에이전트 몫·캐시 읽기 몫), 에이전트별·날짜별 쌓은 막대(SVG, 막대 위에 올리면 숫자), 1단계와 같은 표.
- 기본 저장 위치는 저장소 밖 `~/ccusage-lens-report.html`(`--out`으로 바꿈). 진짜 숫자 보고서는 저장소에 넣지 않는다.
- 외부 스크립트·글꼴 없음. 밝은·어두운 화면을 따르고, 폰 폭(375px)에서도 가로 스크롤이 없다.

## 결과와 잇기 (3단계)
```
uv run python -m ccusage_lens commits --project SelfAudit --since 2026-11-24 --until 2026-11-28
uv run python -m ccusage_lens commits --by session --json
```
- `git log --all --numstat`을 셸 없이 불러 커밋 시각·더한/뺀 줄 수·제목 앞 `[..]` 접두어만 쓴다. 제목 글·본문·diff·파일 경로는 출력하지 않는다.
- 종류: 만들기 `[T..]`, 정리 `[총괄]`, 문서 `[문서]`·`[기록]`, 설계 `[설계]`, 그 밖.
- 지표: 만들기 커밋 1개당 토큰, 바뀐 줄(더한+뺀) 1천 줄당 토큰. 큰 삭제(예: 초기화 커밋)가 있으면 뒤 지표가 낮아진다.
- `--repo`를 안 주면 기록의 작업 폴더(`cwd`)로 짐작한다(프로젝트가 하나로 걸러졌을 때만).
- 세션별: 커밋 바로 앞 60분 안에 응답이 있던 세션에 붙인다(어림). 없으면 `(no session)`.
- `report`도 같은 저장소를 찾으면 '결과' 칸(날짜별 토큰 막대와 커밋 막대를 나란히, 종류별 표)을 넣는다. 빼려면 `--no-commits`.

## 지키는 것
- 대화 본문은 읽어도 옮기지 않는다. 출력·저장소에는 숫자·이름·시각만 남긴다(기록에는 내 코드·경로가 들어 있다).
- 시험은 가짜 기록 파일로만 한다. 진짜 기록은 저장소에 넣지 않는다.
- 표준 라이브러리로 시작한다(Python 3.13, uv).

앞 판 전체는 태그 `archive/before-reset-1128`에 있다. 저장소 밖 `.tools/`(휴대용 Node·REA)는 남아 있다.
