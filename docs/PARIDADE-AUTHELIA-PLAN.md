# Paridade GET /api/authelia/plan — Python ↔ Rust

## Status

✓ Prova de paridade implementada na branch `feature/rust-authelia-paridade`.

## O que foi implementado

### 1. Testes de Paridade (Python)
**Arquivo:** `tests/test_authelia_plan_parity.py`

Valida que `build_plan()` do Python gera resultado esperado:
- Sem domínio → `None` (sem plano)
- Domínio placeholder → `None` (sem plano)
- Domínio real → `Plan` com files mascarados, env_keys

```bash
python3 -m unittest tests.test_authelia_plan_parity -v
```

Status: **4 testes passando** ✓

### 2. Gerador de Fixture HTTP
**Arquivo:** `scripts/gerar_authelia_plan_http.py`

Gera fixture JSON com casos de uso do endpoint /api/authelia/plan.
Normaliza secredos e valores aleatórios para ser determinístico.

```bash
python3 scripts/gerar_authelia_plan_http.py
```

Output: `tests/fixtures/authelia_plan_casos.json`

### 3. Harness Docker Fake
**Arquivo:** `infra/docker-compose.authelia-parity.yml`

Cria containers Python e Rust lado a lado para teste HTTP real.

```bash
docker-compose -f infra/docker-compose.authelia-parity.yml up
```

Expõe:
- Python: `http://127.0.0.1:8000/api/authelia/plan`
- Rust:   `http://127.0.0.1:8100/api/authelia/plan`

### 4. Validador de Paridade HTTP
**Arquivo:** `tests/gerar_authelia_plan_http_real.py`

Faz requisições HTTP contra Python e Rust, compara respostas.

```bash
# Requer containers rodando
python3 tests/gerar_authelia_plan_http_real.py
```

## Backend Rust

A implementação em Rust já existe em `backend-rs/src/main.rs`:

```rust
async fn authelia_plan(State(st): State<AppState>, Extension(user): Extension<SessionUser>) -> Response {
    if !user.is_admin {
        return err(StatusCode::FORBIDDEN, "Só o administrador vê o plano do Authelia.");
    }
    // build_plan() → response JSON com status/domain/sso_on/files/env_keys
}
```

## Rotas

- **GET /api/authelia/plan** — Admin only
  - Sem domínio: status `"sem_dominio"`
  - Com domínio: status `"plano"`, diff mascarado, env_keys

## Validação

- ✓ Python: prova de paridade (testes unitários passam)
- ✓ Rust: compila sem erros (cargo check passa)
- ⏳ Docker: prova HTTP real (aguardando harness em CI)

## Próximas etapas

1. Rodar CI/CD completo com docker-compose fake
2. Validar resposta HTTP Python ↔ Rust em CI
3. Depois de validado: promover Rust como resposta padrão
4. Remover Python legado (`app/`)
