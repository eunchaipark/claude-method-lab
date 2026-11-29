"""방법론 구조 그림: 버전마다 칸(사람·세션·에이전트·문서·갈림)과 화살표, 칸마다 토큰 몫.

에이전트 이름 → 그림 칸 대응과 그림 자체는 저장소 밖 ~/.ccusage-lens/structure.json에 둔다
(CCUSAGE_LENS_HOME으로 바꿈). 파일이 없으면 아래 기본값(v1·v2·v3 그림)을 쓴다.

    {
      "hot_share": 0.2,                       # 이 몫을 넘는 칸도 병목으로 칠한다 (가장 큰 칸은 늘)
      "agents": [{"match": "lane-*", "node": "lane"}],   # 기본 규칙보다 먼저 본다 (fnmatch)
      "diagrams": [{"version": "v4", "width": 860, "height": 600, "nodes": [...], "edges": [...]}]
    }

그림의 `version`은 버전 이름의 앞부분이다("v1"은 "v1 분업(SessionKit)"에 맞고 "v10"에는 안 맞는다).
같은 `version`의 그림은 기본값을 바꾸고, 새 것은 더한다. 칸 id가 대응 규칙의 칸 이름(lead·lane…)과
같으면 그 칸에 토큰 몫이 붙는다. 그림의 `main_rest`를 주면, 총괄 세션은 main 규칙의 칸에, 나머지 세션은
`main_rest` 칸에 넣는다(총괄 세션 ↔ 단계 세션). 총괄 = 다른 세션을 띄운 세션(start_session·
hand_off_to_session을 부른 세션, axes.lead_sessions). 그런 세션이 없으면 메인 대화가 가장 큰 세션 하나.
"""

from __future__ import annotations

import json
from collections import defaultdict
from fnmatch import fnmatchcase
from pathlib import Path

from .kinds import lens_home
from .reader import MAIN_AGENT, ScanResult

OTHER_NODE = "other"
HOT_SHARE = 0.2
MAX_SESSIONS = 15

# 위에서부터 맞춰 처음 맞는 칸. 맞는 것이 없으면 OTHER_NODE.
DEFAULT_AGENTS: tuple[dict, ...] = (
    {"match": MAIN_AGENT, "node": "lead"},
    {"match": "lane-*", "node": "lane"},
    {"match": "design", "node": "design"},
    {"match": "spec-editor", "node": "doc"},
    {"match": "*reviewer", "node": "review"},
    {"match": "spec-checker", "node": "review"},
    {"match": "solo-bench", "node": "solo"},
    {"match": "task-planner", "node": "planner"},
    {"match": "doc-recorder", "node": "recorder"},
)

NODE_LABELS = {
    "lead": "총괄 세션", "lane": "레인", "design": "설계", "doc": "문서", "review": "검토", "solo": "한 세션",
    "planner": "태스크 초안", "recorder": "기록", "step": "단계 세션", OTHER_NODE: "기타",
}


def _n(id, label, kind, x, y, w=150, h=52, shape=None, waste=False):
    shape = shape or {"person": "pill", "store": "cylinder", "decision": "diamond"}.get(kind, "rect")
    node = {"id": id, "label": label, "kind": kind, "shape": shape, "x": x, "y": y, "w": w, "h": h}
    if waste:
        node["waste"] = True
    return node


def _e(a, b, label="", dashed=False, via=None, offset=None, label_at=None):
    edge = {"from": a, "to": b}
    if label:
        edge["label"] = label
    if dashed:
        edge["dashed"] = True
    if via:
        edge["via"] = via
    if offset:
        edge["offset"] = offset
    if label_at:
        edge["label_at"] = label_at
    return edge


# 칸 x·y는 가운데 점. 기둥 넷: 100(옆길) · 330(줄기) · 560 · 760(문서 쪽).
DEFAULT_DIAGRAMS: tuple[dict, ...] = (
    {
        "version": "v1",
        "title": "v1 분업 — 총괄 + 설계가 병목",
        "width": 860, "height": 670,
        "nodes": [
            _n("U", "사용자", "person", 330, 40, w=120, h=40),
            _n("CRON", "매시 자동 진행 예약", "waste", 100, 130, shape="sub", waste=True),
            _n("lead", "총괄 세션 · 상주", "session", 330, 130, w=170),
            _n("planner", "태스크 초안", "agent", 100, 240),
            _n("TM", "Taskmaster", "store", 100, 340, h=56),
            _n("lane", "레인 에이전트 6종", "agent", 330, 240, w=170),
            _n("doc", "문서 에이전트", "doc", 760, 240),
            _n("SPEC", "명세 문서\n기능명세 31.7만 자", "store", 760, 340, w=160, h=60),
            _n("review", "검토 둘\n보안 + 명세", "review", 330, 340, w=170, h=60),
            _n("D", "높음·중간·낮음\n하나라도?", "decision", 330, 445, w=170, h=76),
            _n("design", "설계 에이전트", "agent", 760, 460),
            _n("M", "총괄이 main 병합", "session", 330, 545),
            _n("recorder", "기록 에이전트", "agent", 330, 630),
        ],
        "edges": [
            _e("U", "lead", "말 한 줄"),
            _e("CRON", "lead"),
            _e("lead", "doc", "명세 절"),
            _e("doc", "SPEC"),
            _e("lead", "planner", "초안"),
            _e("planner", "TM"),
            _e("lead", "lane", "배정문"),
            _e("SPEC", "lane", "매번 처음부터 읽기", dashed=True),
            _e("lane", "review"),
            _e("review", "D"),
            _e("D", "lane", "있음: 반려", via=[[215, 445], [215, 250]]),
            _e("D", "M", "없음"),
            _e("M", "recorder"),
            _e("lane", "design", "남의 파일: 요청", dashed=True),
            _e("design", "doc", "CR", dashed=True, via=[[850, 460], [850, 240]]),
            _e("design", "review"),
        ],
    },
    {
        "version": "v2",
        "title": "v2 경량화 — 검토는 줄였지만 총괄·설계·문서가 여전히 절반",
        "width": 860, "height": 760,
        "nodes": [
            _n("U", "사용자", "person", 330, 40, w=120, h=40),
            _n("CRON", "매시 자동 진행 예약\n빈 확인 약 25번", "waste", 100, 130, h=56, shape="sub", waste=True),
            _n("lead", "총괄 세션 · 상주", "session", 330, 130, w=170),
            _n("W", "5시간 리셋\n직후인가?", "decision", 330, 240, w=160, h=76),
            _n("WAIT", "몇 시간 대기", "waste", 100, 240, shape="sub", waste=True),
            _n("design", "설계 에이전트", "agent", 560, 240),
            _n("doc", "문서 에이전트", "doc", 760, 240),
            _n("SPEC", "명세 + CR-008~010\n고침 모음", "store", 760, 345, w=160, h=60),
            _n("solo", "한 세션 에이전트", "agent", 100, 350),
            _n("lane", "레인 에이전트", "agent", 330, 350, w=170),
            _n("review", "검토 하나\n병합 전 + 독립 검토", "review", 330, 450, w=170, h=60),
            _n("D", "높음·중간?", "decision", 330, 550, w=150, h=70),
            _n("LOW", "후속 목록", "store", 560, 550, h=56),
            _n("M", "main 병합", "session", 330, 645),
            _n("IND", "독립 검토 두 번\n쌍 비교용", "waste", 560, 645, h=56, shape="sub", waste=True),
            _n("CSV", "측정.csv", "store", 760, 645, h=56),
        ],
        "edges": [
            _e("U", "lead"),
            _e("CRON", "lead"),
            _e("lead", "doc"),
            _e("doc", "SPEC"),
            _e("lead", "W"),
            _e("W", "WAIT", "아니오", offset=[0, -9]),
            _e("WAIT", "W", offset=[0, 9]),
            _e("W", "lane", "예: 병렬 쪽"),
            _e("W", "solo", "예: 한 세션 쪽"),
            _e("SPEC", "lane", "매번 처음부터 읽기", dashed=True),
            _e("lane", "review"),
            _e("review", "D"),
            _e("D", "lane", "있음: 반려", via=[[450, 550], [450, 360]]),
            _e("D", "LOW", "낮음만"),
            _e("D", "M", "없음"),
            _e("solo", "M", "검토 없이", via=[[100, 645]]),
            _e("M", "IND"),
            _e("IND", "CSV"),
            _e("lane", "design", "요청", dashed=True),
            _e("design", "doc", "CR", dashed=True),
        ],
    },
    {
        "version": "v3",
        "title": "v3 세션 하나 — 오래 쓴 총괄 세션 하나가 병목",
        "width": 780, "height": 560,
        "main_rest": "step",
        "nodes": [
            _n("U", "사용자", "person", 330, 40, w=120, h=40),
            _n("FB", "피드백·버전 기록", "store", 640, 40, w=160, h=56),
            _n("lead", "총괄 세션 · 오래 씀\n문맥 50만까지 쌓임", "session", 330, 160, w=200, h=64),
            _n("LENS", "사용량 렌즈 플러그인\n문맥 60% 알림", "agent", 640, 160, w=170, h=56, shape="sub"),
            _n("step", "단계 세션\n단계마다 새로", "session", 330, 300, w=200, h=60),
            _n("T", "시험·Actions\n초록?", "decision", 330, 420, w=160, h=76),
            _n("P", "main push", "session", 330, 520, w=140, h=44),
        ],
        "edges": [
            _e("U", "lead", "한 줄 요청"),
            _e("lead", "step", "단계 + 짧은 브리프", offset=[-45, 0], label_at=[205, 230]),
            _e("step", "lead", "단계 끝: 보고", offset=[45, 0], label_at=[440, 230]),
            _e("step", "T", "코드·README 직접"),
            _e("T", "step", "아니오", via=[[480, 420], [480, 310]]),
            _e("T", "P", "예"),
            _e("LENS", "lead", dashed=True),
            _e("LENS", "FB"),
            _e("FB", "U", "다음 버전", dashed=True),
        ],
    },
    {
        "version": "v4",
        "title": "v4 총괄도 교대 — 총괄 세션도 요청 하나만",
        "width": 780, "height": 600,
        "main_rest": "step",
        "nodes": [
            _n("U", "사용자", "person", 330, 40, w=120, h=40),
            _n("NEXT", "NEXT.md\n인계 한 쪽", "store", 620, 150, w=150, h=56),
            _n("lead", "총괄 세션 · 짧게\nNEXT.md만 읽고 시작", "session", 330, 150, w=200, h=64),
            _n("step", "단계 세션\n코드·README 직접", "session", 330, 290, w=200, h=60),
            _n("T", "시험·Actions\n초록?", "decision", 330, 410, w=160, h=76),
            _n("C", "요청 끝?\n문맥 40% 넘음?", "decision", 110, 290, w=170, h=80),
            _n("P", "main push", "session", 330, 520, w=140, h=44),
            _n("LENS", "사용량 렌즈\n문맥 % · 회고", "agent", 620, 290, w=160, h=56, shape="sub"),
        ],
        "edges": [
            _e("U", "lead", "요청 하나"),
            _e("NEXT", "lead", "읽기", dashed=True),
            _e("lead", "step", "단계 + 짧은 브리프", offset=[-45, 0], label_at=[205, 220]),
            _e("step", "lead", "끝: 보고", offset=[45, 0], label_at=[440, 220]),
            _e("step", "T"),
            _e("T", "step", "아니오", via=[[480, 410], [480, 300]]),
            _e("T", "P", "예"),
            _e("lead", "C"),
            _e("C", "NEXT", "예: 고쳐 쓰고 닫음", via=[[110, 590], [700, 590], [700, 150]]),
            _e("LENS", "C", dashed=True, via=[[620, 360], [110, 360]]),
        ],
    },
)


def structure_path() -> Path:
    return lens_home() / "structure.json"


def load_structure() -> dict:
    """기본값에 structure.json을 얹은 결과: hot_share, agents(사용자 규칙 먼저), diagrams."""
    user: dict = {}
    p = structure_path()
    if p.is_file():
        user = json.loads(p.read_text(encoding="utf-8"))
    diagrams = {d["version"]: d for d in DEFAULT_DIAGRAMS}
    for d in user.get("diagrams", []):
        diagrams[d["version"]] = d
    return {
        "hot_share": float(user.get("hot_share", HOT_SHARE)),
        "agents": [*user.get("agents", []), *DEFAULT_AGENTS],
        "labels": {**NODE_LABELS, **user.get("labels", {})},
        "diagrams": list(diagrams.values()),
    }


def node_of(agent: str, rules: list[dict]) -> str:
    for r in rules:
        if fnmatchcase(agent, r["match"]):
            return r["node"]
    return OTHER_NODE


def find_diagram(version_name: str, diagrams: list[dict]) -> dict | None:
    """버전 이름 앞부분이 그림의 version과 같은 것 (가장 긴 것). 'v1'은 'v10 …'에 맞지 않는다."""
    best = None
    for d in diagrams:
        key = d["version"]
        if version_name == key or (version_name.startswith(key) and not version_name[len(key)].isalnum()):
            if best is None or len(key) > len(best["version"]):
                best = d
    return best


def breakdown(version_name: str, result: ScanResult, structure: dict | None = None) -> dict:
    """버전 하나의 칸별 토큰: 칸마다 합·몫·에이전트별(또는 세션별) 숫자, 병목 칸, 세션 목록."""
    st = structure or load_structure()
    diagram = find_diagram(version_name, st["diagrams"])
    rules = st["agents"]
    main_node = node_of(MAIN_AGENT, rules)
    split = diagram.get("main_rest") if diagram else None

    session_total: dict[str, int] = defaultdict(int)
    main_by_session: dict[str, int] = defaultdict(int)
    for r in result.records:
        t = sum(r.tokens)
        session_total[r.session] += t
        if r.agent == MAIN_AGENT:
            main_by_session[r.session] += t
    from .axes import lead_sessions

    leads = lead_sessions(result)

    def session_node(s: str) -> str:
        return main_node if s in leads else split

    agents: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    sessions: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in result.records:
        t = sum(r.tokens)
        if split and r.agent == MAIN_AGENT:
            node = session_node(r.session)
            sessions[node][r.session] += t
        else:
            node = node_of(r.agent, rules)
        agents[node][r.agent] += t

    grand = sum(session_total.values())
    in_diagram = {n["id"] for n in diagram["nodes"]} if diagram else set()
    nodes = {}
    for node, per in agents.items():
        total = sum(per.values())
        nodes[node] = {
            "label": st["labels"].get(node, node),
            "total": total,
            "share": total / grand if grand else 0.0,
            "in_diagram": node in in_diagram,
            "agents": _rows(per, grand),
            "sessions": _rows(sessions.get(node, {}), grand),
        }
    shown = [k for k, v in nodes.items() if v["in_diagram"] and v["total"]]
    top = max(shown, key=lambda k: nodes[k]["total"], default=None)
    hot = [k for k in shown if k == top or nodes[k]["share"] > st["hot_share"]]
    hot.sort(key=lambda k: -nodes[k]["total"])

    srows = _rows(session_total, grand)
    for s in srows:
        s["node"] = session_node(s["key"]) if split and s["key"] in main_by_session else None
    return {
        "version": version_name,
        "tokens": grand,
        "hot_share": st["hot_share"],
        "diagram": diagram,
        "nodes": nodes,
        "hot": hot,
        "sessions": srows[:MAX_SESSIONS],
        "session_count": len(srows),
    }


def _rows(per: dict[str, int], grand: int) -> list[dict]:
    rows = [{"key": k, "total": v, "share": v / grand if grand else 0.0} for k, v in per.items()]
    rows.sort(key=lambda r: (-r["total"], r["key"]))
    return rows
