

def test_painel_so_usa_authelia_com_dominio_e_servico_confirmado():
    import infra_apply

    assert infra_apply.panel_middlewares("exemplo.com.br", True) == "authelia@docker"
    assert infra_apply.panel_middlewares("exemplo.com.br", False) == ""
    assert infra_apply.panel_middlewares("exemplo.com.br", None) == ""
    assert infra_apply.panel_middlewares("", True) == ""
