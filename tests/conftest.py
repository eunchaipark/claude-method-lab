import pytest


@pytest.fixture(autouse=True)
def lens_home(tmp_path, monkeypatch):
    """버전·종류 규칙 파일은 시험마다 빈 임시 폴더에서. 내 PC의 ~/.ccusage-lens를 건드리지 않는다."""
    home = tmp_path / "lens-home"
    monkeypatch.setenv("CCUSAGE_LENS_HOME", str(home))
    return home


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """시험은 GitHub에 묻지 않는다 — Actions를 부르면 실패(OSError)로 본다."""
    import ccusage_lens.actions as actions

    def refuse(url):
        raise OSError("no network in tests")

    monkeypatch.setattr(actions, "_get", refuse)
