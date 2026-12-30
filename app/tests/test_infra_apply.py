

def test_painel_so_usa_authelia_com_dominio_e_servico_confirmado():
    import infra_apply

    assert infra_apply.panel_middlewares("exemplo.com.br", True) == "authelia@docker"
    assert infra_apply.panel_middlewares("exemplo.com.br", False) == ""
    assert infra_apply.panel_middlewares("exemplo.com.br", None) == ""
    assert infra_apply.panel_middlewares("", True) == ""


def test_segredos_do_authelia_sao_gerados_so_quando_faltam():
    import infra_apply

    novos = infra_apply.authelia_secrets_env({})
    assert set(novos) == set(infra_apply.AUTHELIA_SECRET_KEYS)
    assert all(len(v) > 40 for v in novos.values())
    assert infra_apply.authelia_secrets_env(dict(novos)) == {}


def test_diff_do_authelia_mostra_so_o_que_muda():
    import infra_apply

    diff = infra_apply.authelia_plan_diff("configuration.yml", "a: 1\nb: 2\n", "a: 1\nb: 3\n")
    assert "-b: 2" in diff and "+b: 3" in diff
    assert "a: 1" not in diff.replace(" a: 1", "")
