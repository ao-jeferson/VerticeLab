# Status: Prova HTTP de Paridade POST /api/publish

## Situação Atual (2027-01-02)

A rota **POST /api/publish** permanece em **pendentes** aguardando prova HTTP real de paridade.

### Implementação do Rust ✅
- `backend-rs/src/publish.rs`: Implementação completa
  - `build_compose()`: Gera docker-compose.yml
  - `git_publish()`: Git clone/pull/commit/push (Git real)
  - `komodo_sync_and_deploy()`: Chama RunSync e DeployStack no Komodo
  - `publish_app()`: Handler HTTP

### Implementação do Python ✅
- `app/main.py` linhas 2925+: Implementação completa
  - `publish_app()`: Handler HTTP
  - `_sync_apps_repo()`: Git clone/pull
  - `_commit_and_push()`: Git commit/push
  - `_komodo_sync_and_deploy()`: Chama Komodo

### Prova HTTP de Paridade (Parcial) ✅
- `scripts/paridade-http.py`: Função `confere_publish()` adicionada
  - Testa **GIT_REPO_URL não configurada**: ambos retornam 400
  - Testa validação de entrada (app_id vazio, campo obrigatório faltante)
  - Testa autenticação (sem sessão = 401)
  - **Limitação**: Não testa Git push real (GIT_REPO_URL vazio no CI)

## O que Bloqueia a Promoção

### Bloqueio 1: Git Real Necessário
A prova HTTP só testa casos de erro com **GIT_REPO_URL vazio**. Para validar que o Git push funciona, precisa:
- Um repositório Git **compartilhado no volume** do Compose (como o CI faz para /api/apps/{}/gitops)
- `GIT_REPO_URL` apontando para esse repositório (URL `file://` ou clone bare)
- Ambos Python e Rust usando o **mesmo clone** no volume

**Próxima iteração**: Configurar no CI (`infra/ci-paridade.yml`):
```yaml
environment:
  GIT_REPO_URL: file:///ci-git-stack  # URL apontando ao clone compartilhado
  VERTICELAB_CLONE_APPS: /ci-clone  # Clone existente no CI
volumes:
  - ${VERTICELAB_CI_APPS}:/ci-git-stack:ro  # Repositório compartilhado
```

### Bloqueio 2: Komodo Fake sem RunSync/DeployStack
O Komodo fake (`tests/komodo_falso.py`) precisa de respostas fake para:
- `POST /execute/RunSync` com `{"sync": ...}`
- `POST /execute/DeployStack` com `{"stack": ...}`

**Próxima iteração**: Adicionar a `tests/fixtures/komodo_falso_respostas.json`:
```json
{
  "RunSync": {"status": "ok", "synced": true},
  "DeployStack": {"status": "ok", "stack": "app_id", "deployed": true}
}
```

## Estratégia de Liberação

1. **Agora (2027-01-02)**: Prova parcial com validação de erro (GIT_REPO_URL vazio)
   - CI roda `confere_publish()` que testa 400/422/401
   - Se passar: rota segue em pendentes com prova parcial + explicação
   - Se falhar: corrige conforme erro do CI

2. **Próxima iteração**: Adicionar Git e Komodo fake
   - Configurar `GIT_REPO_URL` apontando a repositório compartilhado
   - Adicionar RunSync/DeployStack ao Komodo fake
   - Expandir `confere_publish()` para testar sucesso (200) com Git/Komodo fake
   - Promover para liberadas após prova HTTP passar no CI

## Contagem de Rotas

- **liberadas**: 177 rotas ✅
- **pendentes**: 14 rotas (POST /api/publish ainda aqui)
  - POST /api/auth/language
  - DELETE /api/users/{}
  - POST /api/auth/login / /totp / /logout / /password / /recover/* 
  - POST /api/auth/totp/disable / /enable / /setup
  - POST /api/users
  - DELETE /api/servidores/{}
  - **POST /api/publish** ← Prova HTTP em andamento
  - POST /api/servidores
  - GET /api/komodo/status
- **soNoRust**: 11 rotas (sem paridade necessária)

## Como Rodar o Harness Atual

```bash
cd /Users/jao/workspace/HomeLab/VerticeLab-publish-prova2

# No CI (docker-rust.yml) já roda automaticamente:
# python3 scripts/paridade-http.py --python http://127.0.0.1:8000 --rust http://127.0.0.1:8100

# Para testar localmente (requer Compose rodando):
python3 scripts/paridade-http.py \
  --python http://127.0.0.1:8000 \
  --rust http://127.0.0.1:8100
```

## Próximas Ações

1. Rodar CI com prova parcial (confere_publish com validação de erro)
2. Se passar: deixar pendente com documentação
3. Se falhar: diagnosticar via `gh pr checks` e corrigir
4. Depois: implementar Git fake + Komodo fake + prova completa

---

**Commit**: `1c08ebbb` - Adiciona prova HTTP real de POST /api/publish no harness de paridade
**Branch**: `feature/rust-publish-prova2`
**Status**: Aguardando CI para validar prova parcial
