import pytest


@pytest.fixture(autouse=True)
def lens_home(tmp_path, monkeypatch):
    """버전·종류 규칙 파일은 시험마다 빈 임시 폴더에서. 내 PC의 ~/.ccusage-lens를 건드리지 않는다."""
    home = tmp_path / "lens-home"
    monkeypatch.setenv("CCUSAGE_LENS_HOME", str(home))
    return home
