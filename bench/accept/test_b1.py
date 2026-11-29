"""숨긴 받아들임 시험 B1 — 커밋 종류 보기 (`kind test`). docs/methods/bench.md 'B1' 목록 그대로.

과제를 하는 세션은 이 파일을 보지 못한다. `ccusage-lens bench run`이 과제가 끝난 복제 폴더에
넣어 돌린다. 본 저장소의 `uv run pytest`는 tests/만 줍기 때문에 이 파일을 돌리지 않는다.
"""

import json

import pytest

from ccusage_lens.cli import main


@pytest.fixture(autouse=True)
def empty_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CCUSAGE_LENS_HOME", str(tmp_path / "lens-home"))


def call(capsys, *argv):
    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:
        code = e.code
    return code or 0, capsys.readouterr().out


def test_fix(capsys):
    code, out = call(capsys, "kind", "test", "[고침] x")
    assert code == 0
    assert out.strip() == "고침 (fix)"


def test_build_json(capsys):
    code, out = call(capsys, "kind", "test", "[만들기] y", "--json")
    assert code == 0
    data = json.loads(out)
    assert data["kind"] == "build"
    assert data["label"] == "만들기"
    assert data["subject"] == "[만들기] y"


def test_revert(capsys):
    code, out = call(capsys, "kind", "test", 'Revert "z"')
    assert code == 0
    assert out.strip() == "되돌림 (revert)"


def test_other(capsys):
    code, out = call(capsys, "kind", "test", "그냥 제목")
    assert code == 0
    assert out.strip() == "그 밖 (other)"


def test_user_kind(capsys):
    code, _ = call(capsys, "kind", "add", "review", "--match", r"\[검토", "--label", "검토")
    assert code == 0
    code, out = call(capsys, "kind", "test", "[검토] a")
    assert code == 0
    assert out.strip() == "검토 (review)"
