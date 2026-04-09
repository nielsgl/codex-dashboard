from codex_dashboard_backend.services.normalize import normalize_cwd, project_id_from_cwd, project_name_from_cwd


def test_normalize_cwd_masks_user_and_keeps_project():
    normalized = normalize_cwd('/Users/alice/code/my-app')
    assert normalized == '/Users/<user>/code/my-app'
    assert project_name_from_cwd(normalized) == 'my-app'
    assert project_id_from_cwd(normalized) == 'Users_user_code_my-app'


def test_normalize_unknown():
    assert normalize_cwd(None) == '<unknown>'
