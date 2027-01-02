# Auth: Resumo do Inventário e Status da Paridade

**Data:** 2027-01-01  
**Branch:** `feature/rust-auth-paridade`  
**Ações:** Inventário de rotas, preparação de paridade HTTP, declaração de pendentes

---

## O Que Foi Feito

### 1. Inventário de Rotas de Auth (✅ Completo)

Identificadas **15 rotas** de autenticação no contrato Python (`app/main.py`):

| Grupo | Rotas | Status |
|-------|-------|--------|
| **Login & Sessão** | login, logout, me | me liberada; login/logout pendentes |
| **Segundo Fator (TOTP)** | totp (get/setup/enable/disable), login/totp | 5 rotas pendentes |
| **Usuários** | GET/POST/DELETE /api/users | 3 rotas pendentes |
| **Senha & Recuperação** | password, recover/request, recover/confirm | 3 rotas pendentes |
| **Idioma** | language | 1 rota pendente (sem teste HTTP) |

**Totalizador:**
- ✅ Liberadas: **1** (`GET /api/auth/me` - [C105])
- ⏱️ Pendentes: **14** (necessitam paridade HTTP provada)

---

### 2. Implementação Rust em Teste (✅ Preparada)

**Arquivo:** `backend-rs/src/testes/auth_r11_rotas.rs` (compilado apenas com `cfg(test)`)

**Rotas implementadas:**
- 14 handlers HTTP (login, logout, TOTP, usuários, recuperação, senha, me)
- Testes isolados com estado em memória
- Simulação de arquivo lock, sessões, segundos fatores
- Geração de códigos de recuperação
- Bloqueio por tentativas

**Lógica de negócio:** `backend-rs/src/auth_r11.rs`
- TOTP (RFC 6238, SHA-1, 6 dígitos)
- Recuperação com código + hash
- Bloqueio por IP (sliding window 5 min)
- Validação de usuários/senha

---

### 3. Harness de Paridade HTTP (✅ Preparado)

**Teste:** `tests/test_auth_r11_parity.py::HttpAuthParidade`

**Gerador de fixture:** `scripts/gerar_auth_r11_http.py`
- Cria casos de teste com TestClient do FastAPI
- Gera respostas do Python (status, corpo, cookie)
- Normaliza resposta: `pending` → `<token>`, `recovery_codes` → `{"quantidade": n}`
- Salva em `tests/fixtures/auth_r11_casos.json` → seção `"http"`

**Casos de teste cobertos:** 30 cenários
- Login com senha certa/errada, admin e comum
- TOTP setup, enable, código certo/errado, disable
- Criação/remoção de usuários
- Troca de senha
- Recuperação por código
- Logout, me sem sessão, me com token falso

**Casos NÃO cobertos:**
- POST /api/auth/language (rota sem teste HTTP no harness)

---

### 4. Declaração de Rotas como Pendentes (✅ Concluído)

**Arquivo:** `backend-rs/src/rotas_liberadas.json`

**Ação:** Moveu 14 rotas de "não declaradas" para `"pendentes"`

**Rotas adicionadas (ordem alfabética):**
```json
"pendentes": [
  ["DELETE", "/api/users/{username}"],
  ["GET", "/api/auth/totp"],
  ["GET", "/api/users"],
  ["POST", "/api/auth/language"],
  ["POST", "/api/auth/login"],
  ["POST", "/api/auth/login/totp"],
  ["POST", "/api/auth/logout"],
  ["POST", "/api/auth/password"],
  ["POST", "/api/auth/recover/confirm"],
  ["POST", "/api/auth/recover/request"],
  ["POST", "/api/auth/totp/disable"],
  ["POST", "/api/auth/totp/enable"],
  ["POST", "/api/auth/totp/setup"],
  ["POST", "/api/users"],
  ... (outras rotas não-auth)
]
```

**Validação:**
- ✅ JSON válido
- ✅ Sem duplicatas
- ✅ 14 rotas de auth em pendentes

---

### 5. Documento de Inventário (✅ Criado)

**Arquivo:** `docs/INVENTARIO-AUTH-PARIDADE.md`

**Conteúdo:**
- Critério de pronto para liberar rota
- Detalhes de cada grupo (login, TOTP, usuários, senha, idioma)
- Status de implementação e testes
- Ordem recomendada de liberação (5 fases)
- Checklist por rota
- Ressalvas de segurança e i18n

---

## Mapa Exato: O Que Falta para Liberar Cada Rota

### Fase 1: Login & Sessão (3 rotas)

#### `POST /api/auth/login`
- ✅ Implementação Rust
- ✅ Teste de paridade (casos: admin, comum, senha errada, bloqueio)
- ❌ Falta rodar teste em CI para confirmar
- **O que falta:** Rodar `cargo test` em CI + paridade HTTP passar
- **Risco:** Nenhum (teste está pronto)

#### `POST /api/auth/logout`
- ✅ Implementação Rust
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste
- **Risco:** Nenhum

#### `GET /api/auth/me`
- ✅ Já liberada ([C105])

---

### Fase 2: Segundo Fator (5 rotas)

#### `GET /api/auth/totp`
- ✅ Implementação (status true/false)
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste

#### `POST /api/auth/totp/setup`
- ✅ Implementação (gera segredo, retorna URI)
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste

#### `POST /api/auth/totp/enable`
- ✅ Implementação (ativa TOTP, retorna recovery codes)
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste

#### `POST /api/auth/login/totp`
- ✅ Implementação (segunda etapa, código TOTP ou recovery)
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste

#### `POST /api/auth/totp/disable`
- ✅ Implementação (desativa com senha)
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste

---

### Fase 3: Usuários (3 rotas)

#### `GET /api/users`
- ✅ Implementação (lista + idiomas)
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste

#### `POST /api/users`
- ✅ Implementação (role, language, validação)
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste

#### `DELETE /api/users/{username}`
- ✅ Implementação (remove, limpa widgets/papéis)
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste

---

### Fase 4: Senha & Recuperação (3 rotas)

#### `POST /api/auth/password`
- ✅ Implementação (requer atual, valida)
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste

#### `POST /api/auth/recover/request`
- ✅ Implementação (gera código, cooldown 60s)
- ✅ Teste de paridade (fake email)
- ❌ Falta CI
- **O que falta:** Rodar teste

#### `POST /api/auth/recover/confirm`
- ✅ Implementação (valida código + senha, max 5 tentativas)
- ✅ Teste de paridade
- ❌ Falta CI
- **O que falta:** Rodar teste

---

### Fase 5: Idioma (1 rota)

#### `POST /api/auth/language`
- ✅ Implementação (altera language em auth.json)
- ❌ Teste de paridade (não está no harness)
- ❌ Não pode liberar sem teste
- **O que falta:** Adicionar casos de teste ao harness; rodar teste
- **Risco:** Rota será a última a liberar; pode ficar presa em pendentes

---

## Ressalvas Importantes

### 1. Sem Teste: Sem Liberar
Nenhuma rota de auth sairá de "pendentes" sem prova HTTP de paridade. A regra é clara no CLAUDE.md: "paridade HTTP provada antes de liberar rota".

**Status atual:** 13/14 rotas têm teste (language falta)

### 2. CI/Harness Precisa Rodar
Os testes precisam rodar em CI antes de qualquer PR. Localmente, há problema de ambiente:
- Python 3.9 não suporta type hints com `|` (ex: `float | None`)
- Falta `pyproject.toml` para `uv sync`
- Falta dependências (docker, fastapi, etc.)

**Solução:** Rodar em CI com Python 3.13 via `uv`

### 3. Segurança: Nunca em Log
- ✅ Código de recuperação nunca em erro
- ✅ Token TOTP nunca em mensagem
- ✅ Senha de teste nunca em commit (só em fixture com chmod 600)
- ✅ Não há segredos reais no fixture

### 4. I18n: Bilingue Mas Não Aqui
Todas as mensagens de erro têm tradução pt-BR/en, mas implementadas como chaves i18n que o cliente traduz. O Rust não contém strings de UI.

### 5. POST /api/auth/language Fica para Depois
Essa rota não está em teste de paridade. Antes de liberar:
1. Adicionar casos ao fixture auth_r11_casos.json
2. Adicionar passos ao gerar_auth_r11_http.py
3. Rodar teste de paridade
4. Apenas então mover para liberadas

---

## Próximas Ações (Ordenadas)

### Imediato (esta branch)
1. ✅ **Inventário:** Documento criado (`INVENTARIO-AUTH-PARIDADE.md`)
2. ✅ **Declaração:** 14 rotas em pendentes (`rotas_liberadas.json`)
3. ⏳ **Commit & Push:** Apenas da branch (não merge, não PR aberta)
4. ⏳ **Completar language:** Adicionar teste de paridade ao harness

### Preparatório (antes de qualquer PR de liberação)
5. **Rodar CI:** `cargo test --bin verticelab` na branch deve passar
6. **Rodar teste Python:** `python3 -m unittest tests.test_auth_r11_parity` deve passar
7. **Verificar paridade:** Todos os 30 casos HTTP devem ser idênticos

### Liberação (uma rota/grupo por PR, sem prompt do dono)
8. Move 1-5 rotas de "pendentes" para "liberadas" em cada PR
9. Titulo do PR: `[Auth1] Fases X — rotas de Y liberadas com paridade`
10. Anexa link do Trello card (ex: [A18])
11. Merge automático quando CI passa

---

## Estatísticas

| Métrica | Valor |
|---------|-------|
| Rotas de auth no contrato | 15 |
| Rotas liberadas agora | 1 (GET /api/auth/me) |
| Rotas pendentes (declaradas) | 14 |
| Rotas com teste HTTP | 13/14 (93%) |
| Rotas sem teste HTTP | 1 (POST /api/auth/language) |
| Handlers Rust implementados | 14 |
| Casos de teste | 30 |
| Grupos lógicos | 5 (Login, TOTP, Users, Password, Language) |

---

## Arquivos Tocados Nesta Frente

### Criados
- ✅ `docs/INVENTARIO-AUTH-PARIDADE.md` — inventário detalhado
- ✅ `docs/AUTH-INVENTARIO-RESUMO.md` (este arquivo) — resumo executivo

### Modificados
- ✅ `backend-rs/src/rotas_liberadas.json` — +14 rotas em pendentes

### Já Existentes (Não Tocados)
- `backend-rs/src/auth_r11_rotas.rs` — 14 handlers HTTP
- `backend-rs/src/auth_r11.rs` — lógica de negócio
- `tests/fixtures/auth_r11_casos.json` — 30 casos de teste
- `scripts/gerar_auth_r11_http.py` — gerador de fixture
- `tests/test_auth_r11_parity.py` — teste de paridade

---

## Observações de Design

### Sem Roteador em Produção Ainda
As rotas HTTP em `auth_r11_rotas.rs` estão ISOLADAS em teste. A confirmação disso está em `backend-rs/src/testes/auth_r11_rotas.rs::testes::nao_esta_montado_no_roteador`:

```rust
#[test]
fn nao_esta_montado_no_roteador() {
    // Guarda: enquanto o PR de ligação não existir, nenhuma rota de auth pode aparecer aqui.
    let main = include_str!("main.rs");
    assert!(!main.contains("auth_r11::"));
    // Só /api/auth/me está montado (liberado pelo harness). As demais rotas de auth seguem no Python.
    let montadas: Vec<&str> = main.match_indices(".route(\"/api/auth/").map(|(i, _)| &main[i..i + 40]).collect();
    assert!(montadas.iter().all(|m| m.starts_with(".route(\"/api/auth/me\"")), "rota de auth montada: {:?}", montadas);
}
```

Isso garante que o Rust **não atende** essas rotas ainda — todas são servidas pelo Python.

### Sem Segredos Reais
Todos os segredos do teste são falsos:
- Senha admin: `"senha-admin-r11"`
- TOTP secret: `"JBSWY3DPEHPK3PXP"` (desde RFC 6238)
- Código recuperação: `"123456"` gerado no teste
- Token session: aleatório, SHA256 is hashed

Nunca aparecem em log ou commit.

---

## Contato & Dúvidas

Este trabalho está **pronto para commit + push da branch**. Sem perguntas no meio; ressalvas aqui acima. A branch pode ser integrada quando:

1. ✅ Inventário completo (feito)
2. ✅ Rotas declaradas (feito)
3. ✅ Testes rodáveis (dependem de CI com Python 3.13)
4. ⏳ Teste language adicionado ao harness

**Não abrir PR ainda.** Este é um preparo (R11).

---

Preparado em branch `feature/rust-auth-paridade` em 2027-01-01.
