# Auth TOTP+Login Implementation Status

**Branch:** `feature/rust-auth-totp-login`  
**Date:** 2027-01-02  
**Status:** Rotas pendentes com paridade fixture pronta, await Auth methods

---

## Rotas Pendentes (Rust)

| Rota | Método | Status | Fixture | Nota |
|------|--------|--------|---------|------|
| `/api/auth/login` | POST | Teste ✓ Produção ⏳ | `auth_r11_casos.json` | Valida credenciais, cria sessão ou retorna pending para TOTP |
| `/api/auth/login/totp` | POST | Teste ✓ Produção ⏳ | `auth_r11_casos.json` | Completa login com código TOTP |
| `/api/auth/totp` | GET | Teste ✓ Produção ⏳ | `auth_r11_casos.json` | Status do segundo fator |
| `/api/auth/totp/setup` | POST | Teste ✓ Produção ⏳ | `auth_r11_casos.json` | Inicia setup de TOTP (gera segredo) |
| `/api/auth/totp/enable` | POST | Teste ✓ Produção ⏳ | `auth_r11_casos.json` | Ativa TOTP após verificar código |
| `/api/auth/totp/disable` | POST | Teste ✓ Produção ⏳ | `auth_r11_casos.json` | Desativa TOTP (requer senha) |

**Nota:** Outras rotas de auth (`language`, `logout`, `users`, `recover`) estão em branches separadas (#606 e outras).

---

## Artefatos Prontos

### 1. Roteador de Teste com Parity
- **Arquivo:** `backend-rs/src/testes/auth_r11_rotas.rs`
- **O quê:** Handlers HTTP de auth, estado em-memória, integração Axum
- **Parity:** Teste interno (`paridade_http_com_o_python()`) compara Rust vs. Python
- **Fixture:** `tests/fixtures/auth_r11_casos.json` com seção `"http"` (respostas esperadas)

### 2. Fixture HTTP Parity (`auth_r11_casos.json`)
- **Seção:** `"http"` contém:
  - `"estado_inicial"`: usuários test (jef/admin, ana/user)
  - `"senhas_de_teste"`: senhas fake
  - `"segredo"`: chave TOTP test (JBSWY3DPEHPK3PXP)
  - `"contador"`: passo TOTP fixture
  - `"passos"`: sequência de requisições + respostas esperadas
  - `"agora"`: timestamp fixture (1700000000.0)

### 3. Validações (auth_r11.rs)
- `verifica()`: valida código TOTP contra segredo + contador
- `bloqueado()`: taxa-limita por IP (5 falhas em 5 min)
- `tenta_pendente()`: valida token + código, single-use, retry-limit
- `confirma_ativacao()`: ativa TOTP após verificar código
- `gera_recuperacao()`: gera códigos de recuperação

---

## Próximos Passos (Roadmap)

### Fase 1: Auth Methods (Rust)
Adicionar a `auth.rs`:
```rust
pub fn create_session(&self, username: &str) -> Option<String>
pub fn create_pending_login(&self, username: &str) -> String
pub fn take_pending_login(&self, pending: &str, code: &str) -> Option<String>
pub fn totp_begin_setup(&self, username: &str) -> Result<(String, String), String>
pub fn totp_confirm_setup(&self, username: &str, code: &str) -> Result<Vec<String>, String>
pub fn totp_disable(&self, username: &str, password: &str) -> Result<(), String>
pub fn change_password(&self, username: &str, current: &str, new: &str, keep_token: String) -> Result<(), String>
pub fn read_failures() -> Vec<f64>  // para bloqueio por IP
pub fn must_change_password(&self, username: &str) -> bool
```

### Fase 2: Produção (main.rs)
- Montar `auth_r11_rotas.rs` para produção (remover `cfg(test)`)
- Registrar rotas no roteador principal
- Integrar estado (Auth struct) vs. estado test (Estado in-memory)

### Fase 3: CI Parity (GitHub Actions)
- Rodar fixture Python (`scripts/gerar_auth_r11_http.py`)
- Compilar + testar Rust contra fixture
- Bloquear merge se parity falhar

### Fase 4: Rotas Liberadas
Mover de "pendentes" para "liberadas" após parity CI passar:
```json
{
  "GET /api/auth/totp",
  "POST /api/auth/login",
  "POST /api/auth/login/totp",
  "POST /api/auth/totp/setup",
  "POST /api/auth/totp/enable",
  "POST /api/auth/totp/disable"
}
```

---

## i18n & Docs

- **Idiomas:** pt-BR, en, es (no campo `language` de usuários)
- **Swagger:** Atualizar `docs/api-contrato.json` após rotas liberadas
- **Docs:** API.pt-BR.md, API.en.md

---

## Segurança

✓ Tokens aleatórios (32 bytes)  
✓ Senha via scrypt (14 log2_n, r=8, p=1)  
✓ Single-use pending tokens  
✓ Rate-limit por IP (5 falhas / 5 min)  
✓ Sessão HTTPOnly strict SameSite  
✓ Sem segredos reais em fixtures  

---

## Compile Status

```bash
cd backend-rs && cargo check
# OK: sem erros
```

---

## Ref

- `tests/test_auth_r11_parity.py` — parity test Python/Rust
- `docs/AUTH-PROOF-DESIGN.md` — design components
- `backend-rs/src/auth_r11.rs` — utility functions
- `rotas_liberadas.json` — route inventory
