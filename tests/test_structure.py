"""방법론 구조 그림: 칸별 토큰 몫, 규칙 파일이 없을 때 기본값, 규칙 파일로 바꾸기."""

import json

import pytest

from ccusage_lens.reader import Record, ScanResult
from ccusage_lens.structure import (
    DEFAULT_DIAGRAMS,
    breakdown,
    find_diagram,
    load_structure,
    node_of,
    structure_path,
)


def rec(agent: str, total: int, session: str = "s1") -> Record:
    return Record(project="p", session=session, day="2026-11-20", agent=agent, tokens=(0, 0, 0, total))


def fake(*rows) -> ScanResult:
    return ScanResult(records=[rec(*r) for r in rows])


def test_defaults_without_file():
    assert not structure_path().exists()
    st = load_structure()
    assert st["hot_share"] == 0.2
    assert [d["version"] for d in st["diagrams"]] == ["v1", "v2", "v3", "v4"]
    rules = st["agents"]
    want = {
        "main": "lead", "lane-bench": "lane", "lane-run": "lane", "design": "design", "spec-editor": "doc",
        "security-reviewer": "review", "task-reviewer": "review", "spec-checker": "review",
        "solo-bench": "solo", "task-planner": "planner", "doc-recorder": "recorder",
        "general-purpose": "other", "Explore": "other",
    }
    assert {a: node_of(a, rules) for a in want} == want


def test_diagram_edges_point_at_nodes():
    for d in DEFAULT_DIAGRAMS:
        ids = {n["id"] for n in d["nodes"]}
        assert len(ids) == len(d["nodes"])
        for e in d["edges"]:
            assert e["from"] in ids and e["to"] in ids, (d["version"], e)


def test_find_diagram_by_name_prefix():
    ds = load_structure()["diagrams"]
    assert find_diagram("v1 분업(SessionKit)", ds)["version"] == "v1"
    assert find_diagram("v3", ds)["version"] == "v3"
    assert find_diagram("v10 다른 것", ds) is None
    assert find_diagram("새 방법", ds) is None


def test_breakdown_numbers_v1():
    result = fake(("main", 316), ("design", 215), ("lane-bench", 107), ("lane-run", 191),
                  ("spec-editor", 69), ("security-reviewer", 52), ("spec-checker", 34),
                  ("task-planner", 9), ("doc-recorder", 1), ("web-fetch", 6))
    b = breakdown("v1 분업", result)
    assert b["tokens"] == 1000
    n = b["nodes"]
    assert n["lead"]["total"] == 316 and n["lead"]["share"] == pytest.approx(0.316)
    assert n["lane"]["total"] == 298
    assert [a["key"] for a in n["lane"]["agents"]] == ["lane-run", "lane-bench"]
    assert n["review"]["total"] == 86
    assert n["other"]["in_diagram"] is False and n["other"]["agents"][0]["key"] == "web-fetch"
    # 가장 큰 칸(총괄)과 20%를 넘는 칸(레인 29.8%·설계 21.5%)이 병목
    assert b["hot"] == ["lead", "lane", "design"]
    assert sum(v["total"] for v in n.values()) == b["tokens"]


def test_breakdown_v3_splits_main_by_session():
    result = fake(("main", 700, "long"), ("main", 100, "a"), ("main", 50, "b"), ("lane-run", 50, "a"))
    b = breakdown("v3 세션 하나", result)
    n = b["nodes"]
    assert n["lead"]["total"] == 700 and [s["key"] for s in n["lead"]["sessions"]] == ["long"]
    assert n["step"]["total"] == 150 and [s["key"] for s in n["step"]["sessions"]] == ["a", "b"]
    assert n["lane"]["in_diagram"] is False
    assert b["hot"] == ["lead"]
    assert [(s["key"], s["total"], s["node"]) for s in b["sessions"]] == [
        ("long", 700, "lead"), ("a", 150, "step"), ("b", 50, "step")]


def test_version_without_diagram_still_counts():
    b = breakdown("v9 새 방법", fake(("main", 10), ("lane-x", 30)))
    assert b["diagram"] is None
    assert b["nodes"]["lane"]["total"] == 30 and b["hot"] == []


def test_rules_file_adds_agents_and_diagrams():
    p = structure_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    v4 = {"version": "v4", "width": 400, "height": 200,
          "nodes": [{"id": "lead", "label": "총괄", "kind": "session", "x": 100, "y": 50},
                    {"id": "pair", "label": "짝", "kind": "agent", "x": 300, "y": 50}],
          "edges": [{"from": "lead", "to": "pair"}]}
    p.write_text(json.dumps({"hot_share": 0.5, "agents": [{"match": "pair-*", "node": "pair"}],
                             "labels": {"pair": "짝 에이전트"}, "diagrams": [v4]}), encoding="utf-8")
    st = load_structure()
    assert [d["version"] for d in st["diagrams"]] == ["v1", "v2", "v3", "v4"]
    b = breakdown("v4 짝", fake(("main", 40), ("pair-a", 35), ("pair-b", 25)))
    assert b["diagram"]["version"] == "v4"
    assert b["nodes"]["pair"]["total"] == 60 and b["nodes"]["pair"]["label"] == "짝 에이전트"
    assert b["hot"] == ["pair"]  # 가장 큰 칸만 (40%는 0.5를 넘지 않음)
