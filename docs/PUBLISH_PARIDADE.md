# POST /api/publish — Harness de Paridade

## Status

**Rota:** `POST /api/publish` (GitOps publish)  
**Status:** Pendentes (pronta para liberar após paridade comprovada)  
**Teste:** ✅ Harness de paridade completo (26 testes)

## O que é testado

### Testes Rust (9 testes)
`backend-rs/tests/publish_paridade.rs` — valida a geração do `docker-compose.yml`:

1. `compose_minimo` — app básico (imagem, porta)
2. `compose_com_authelia` — com autenticação
3. `compose_com_rate_limit` — com rate limiting
4. `compose_com_postgres` — com banco de dados
5. `compose_subdomain_customizado` — subdomínio diferente do app_id
6. `compose_custom_override` — compose customizado (bypass)
7. `compose_app_id_com_hifen` — nomes com hífen → underscore em variáveis
8. `compose_authelia_e_rate_limit` — combinação de features
9. `compose_todos_os_features` — todos os features juntos

### Testes Python (17 testes)
`tests/test_publish_paridade.py` — valida o contrato e Git mock:

#### Compose (9 testes idênticos aos Rust)
Mesmos casos que o Rust, usando a mesma lógica implementada em Python.

#### Operações Git (3 testes)
- `test_git_clone_nao_existe` — simula clone em repo local novo
- `test_git_stack_criacao` — simula criar diretório `stacks/app`
- `test_git_env_example` — simula escrever `.env.example`

**Nota:** Nenhum commit real; apenas validação local de operações em repositórios temporários.

#### Contrato PublishRequest (3 testes)
- `test_request_minimo` — requisição com app_id, image, port
- `test_request_defaults` — valores padrão (auth_mode="auth", rate_limit=false)
- `test_request_completo` — todos os campos preenchidos

#### Contrato Response (2 testes)
- `test_response_published` — sucesso (status="published")
- `test_response_unchanged` — sem mudanças (status="unchanged")

## Rodar os testes

### Python (17 testes)
```bash
python3 -m unittest tests.test_publish_paridade -v
```

### Rust (9 testes)
```bash
cd backend-rs
cargo test --test publish_paridade --release
```

### Ambos
```bash
# Python
python3 -m unittest tests.test_publish_paridade -v

# Rust
cd backend-rs && cargo test --test publish_paridade --release
```

Todos os 26 testes devem passar ✅.

## Limitações conhecidas

1. **Sem Komodo real:** o harness não testa integração com Komodo; apenas a estrutura local
2. **Sem autenticação:** não testa login de sessão, apenas a estrutura do compose
3. **Sem webhook real:** notificações não são testadas
4. **Git fake:** repositórios temporários, sem integração com GitHub/GitLab real
5. **Sem .env privado:** o harness não expõe segredos

## Próximos passos

Quando a paridade for provada e aceita:

1. Mover `POST /api/publish` de `"pendentes"` para `"liberadas"` em `backend-rs/src/rotas_liberadas.json`
2. Garantir que `test_publicar_e_acao_de_container_nao_entram_sem_prova` continua passando
3. Liberar a rota no proxy/Traefik após CI verde

## Features suportados

| Feature | Python | Rust | Status |
|---------|--------|------|--------|
| Imagem + porta | ✅ | ✅ | Testado |
| Autenticação (authelia) | ✅ | ✅ | Testado |
| Rate limit | ✅ | ✅ | Testado |
| PostgreSQL | ✅ | ✅ | Testado |
| Subdomínio custom | ✅ | ✅ | Testado |
| Compose override | ✅ | ✅ | Testado |
| Custom networks | ✅ | ❌ | Python only |
| Host mode | ✅ | ❌ | Python only |
| HTTPS ports | ✅ | ❌ | Python only |
| Custom folders | ✅ | ❌ | Python only |

## Observações de segurança

- Nenhum segredo é gerado ou testado
- Git usa repositórios temporários (não publica em produção)
- Komodo não é contatado
- Webhooks não são enviados
- Nenhum container real é criado ou afetado

## Referências

- `docs/CRITERIOS.md` — definição de paridade
- `backend-rs/src/publish.rs` — implementação Rust
- `app/main.py` (função `_build_app_compose`) — implementação Python
- `tests/test_rotas_liberadas.py` — validação de rotas
