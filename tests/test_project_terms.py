from ccusage_lens.reader import matches_project, project_terms


def test_쉼표로_여러_프로젝트():
    assert project_terms(" SelfAudit, claude-method-lab ,") == ["selfaudit", "claude-method-lab"]


def test_하나라도_들어_있으면_맞음():
    assert matches_project("C--project-SelfAudit", "SelfAudit,claude-method-lab")
    assert matches_project("C--project-claude-method-lab", "SelfAudit,claude-method-lab")
    assert not matches_project("C--project-other", "SelfAudit,claude-method-lab")


def test_비우면_전부():
    assert matches_project("anything", None)
    assert matches_project("anything", " , ")
