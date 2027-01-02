# Inventário de Rotas: Família Autenticação (AUTH)

**Objetivo:** Documentar o status da migração de autenticação (auth, login, TOTP, usuários, recuperação) de Python para Rust, com paridade HTTP provada via harness de testes.

**Status geral:** Preparação e testes de paridade — sem liberação de rotas ainda.

**Data:** 2027-01-01  
**Branch:** `feature/rust-auth-paridade`

---

## Critério de Pronto

Uma rota de auth entra em `"liberadas"` apenas quando:
1. **Implementação Rust completa** no módulo `auth_r11_rotas.rs` (teste isolado)
2. **Harness HTTP de paridade** prova que status, corpo e cookies são idênticos ao Python
3. **Fixture gerado** (`tests/fixtures/auth_r11_casos.json`) inclui todos os casos de teste
4. **Sem segredos em log** — código de recuperação, token TOTP e senha de teste não vazam
5. **Rota verdadeiramente pronta** — nenhum mock, nenhum placeholder

---

## Grupo: LOGIN & SESSÃO

Autenticação com usuário/senha, criação de sessão via cookie HttpOnly, bloqueio por tentativas.

| Método | Caminho | Autenticação | Status | Impl. | Teste HTTP | Observações |
|--------|---------|--------------|--------|-------|-----------|-------------|
| POST | /api/auth/login | Nenhuma (público) | ❌ PENDENTE | Rust | ✅ Sim | Credenciais fake; bloqueio por IP após 5 falhas em 5min |
| POST | /api/auth/logout | Sessão | ❌ PENDENTE | Rust | ✅ Sim | Deleta cookie; limpa sessão em `sessions.json` |
| GET | /api/auth/me | Sessão | ✅ LIBERADA | Rust | ✅ Sim | [C105] Retorna username, role, language, must_change_password |

**Dependências:** 
- Arquivo `auth.json` (scrypt, hashed passwords)
- Arquivo `sessions.json` (sha256 de token)
- Arquivo `falhas_login.json` (por IP, sliding window 5min)

**Ordem sugerida:** 1. login 2. me (já liberada) 3. logout

**Rota leve?** SIM (I/O de arquivo com lock)

---

## Grupo: SEGUNDO FATOR (TOTP)

Autenticação de dois fatores via app authenticator (RFC 6238, SHA-1, 6 dígitos, 30s). Códigos de recuperação para quando o celular não estiver disponível.

| Método | Caminho | Autenticação | Status | Impl. | Teste HTTP | Observações |
|--------|---------|--------------|--------|-------|-----------|-------------|
| GET | /api/auth/totp | Sessão | ❌ PENDENTE | Rust | ✅ Sim | Retorna `{"enabled": true/false}` |
| POST | /api/auth/totp/setup | Sessão | ❌ PENDENTE | Rust | ✅ Sim | Gera segredo; retorna URI otpauth:// e secret em base32 |
| POST | /api/auth/totp/enable | Sessão | ❌ PENDENTE | Rust | ✅ Sim | Ativa TOTP após validação do código; retorna 8 códigos de recuperação |
| POST | /api/auth/totp/disable | Sessão (+ senha) | ❌ PENDENTE | Rust | ✅ Sim | Desativa TOTP; exige senha atual para confirmar |
| POST | /api/auth/login/totp | Nenhuma (token pendente) | ❌ PENDENTE | Rust | ✅ Sim | Segunda etapa: código TOTP ou código de recuperação; completa login |

**Dependências:**
- Campo `totp` em `auth.json` (segredo base32, último contador, hashes de recuperação)
- Campo `totp_pending` durante setup (segredo não ativado ainda)
- Arquivo `login_pendente.json` (token da primeira etapa, 5min, máx 5 tentativas)

**Ordem sugerida:** 1. totp (status) 2. setup 3. enable 4. login/totp (segunda etapa) 5. disable

**Rota leve?** SIM (criptografia e verificação HMAC-SHA1, sem I/O externo)

---

## Grupo: USUÁRIOS & PERMISSÕES

Criação, listagem e remoção de contas. Apenas admin pode criar/remover. Idiomas suportados: `en`, `pt-BR`, `es`.

| Método | Caminho | Autenticação | Status | Impl. | Teste HTTP | Observações |
|--------|---------|--------------|--------|-------|-----------|-------------|
| GET | /api/users | Admin | ❌ PENDENTE | Rust | ✅ Sim | Lista todos (nome, role, idioma, must_change_password, criação). Retorna mapa de idiomas disponíveis. |
| POST | /api/users | Admin | ❌ PENDENTE | Rust | ✅ Sim | Cria novo usuário; role padrão `user` se omitido; idioma padrão `en` se vazio |
| DELETE | /api/users/{username} | Admin | ❌ PENDENTE | Rust | ✅ Sim | Remove usuário; limpa sessões dele; remove widgets e papéis de parede do dono |
| GET | /api/users (list idiomas) | Admin | ✅ (parte de GET /api/users) | Rust | ✅ Sim | Retorna `{"en": "English", "pt-BR": "Português (Brasil)", "es": "Español"}` |

**Dependências:**
- Campo `users` em `auth.json` (password hash, role, language, created_at, must_change_password)
- Campos `widgets` e `wallpapers` em outros arquivos (limpeza ao remover)
- Validação: username 3–32 caracteres, alfanuméricos + `.`, `-`, `_`
- Senha mínima: 3 caracteres (Python MIN_PASSWORD_LEN); o Rust tem 8 internamente, mas aceita do Python

**Ordem sugerida:** 1. GET /api/users 2. POST 3. DELETE

**Rota leve?** SIM (CRUD em memória + JSON)

---

## Grupo: SENHA & RECUPERAÇÃO

Troca de senha (requer senha atual), recuperação de senha (código de 6 dígitos, 15 min, max 5 tentativas, 60s cooldown entre pedidos).

| Método | Caminho | Autenticação | Status | Impl. | Teste HTTP | Observações |
|--------|---------|--------------|--------|-------|-----------|-------------|
| POST | /api/auth/password | Sessão | ❌ PENDENTE | Rust | ✅ Sim | Requer current + new; valida; encerra outras sessões do mesmo usuário |
| POST | /api/auth/recover/request | Nenhuma (público) | ❌ PENDENTE | Rust | ✅ Sim | Não revela se conta existe; código enviado por canal real (fake no teste) |
| POST | /api/auth/recover/confirm | Nenhuma (público) | ❌ PENDENTE | Rust | ✅ Sim | Revalida código; valida nova senha; reseta sessions do usuário |

**Dependências:**
- Campo `password` em `auth.json` (scrypt hash)
- Arquivo `recuperacao.json` (por usuario: hash do código, expira em 15min, tentativas)
- Canais de notificação (SMTP, Telegram, Discord) — no teste, fake
- Código de 6 dígitos gerado e comparado via hash (nunca em texto puro no arquivo)

**Validação de senha nova:**
- Mínimo 3 caracteres
- Não pode ser igual ao usuário
- Não pode ser igual à atual (em troca)

**Ordem sugerida:** 1. password (requer sessão ativa) 2. recover/request 3. recover/confirm

**Rota leve?** SIM (I/O arquivo + hash + geração de código)

---

## Grupo: IDIOMA

Alteração do idioma de UI do usuário.

| Método | Caminho | Autenticação | Status | Impl. | Teste HTTP | Observações |
|--------|---------|--------------|--------|-------|-----------|-------------|
| POST | /api/auth/language | Sessão | ❌ PENDENTE | Rust | ❌ Não | Altera language em auth.json; retorna `{"language": "pt-BR"}` |

**Dependências:**
- Campo `language` em `auth.json`
- Validação: `en`, `pt-BR`, `es` apenas

**Observação:** Rota não está coberta pelo harness de paridade HTTP ainda. Precisa de teste antes de liberar.

**Rota leve?** SIM (update single field)

---

## Sumário de Status

### Rotas em Rust — Não Liberadas (14)
1. ✅ Impl. | ✅ Teste | **POST /api/auth/login**
2. ✅ Impl. | ✅ Teste | **POST /api/auth/login/totp**
3. ✅ Impl. | ✅ Teste | **GET /api/auth/totp**
4. ✅ Impl. | ✅ Teste | **POST /api/auth/totp/setup**
5. ✅ Impl. | ✅ Teste | **POST /api/auth/totp/enable**
6. ✅ Impl. | ✅ Teste | **POST /api/auth/totp/disable**
7. ✅ Impl. | ✅ Teste | **POST /api/auth/logout**
8. ✅ Impl. | ✅ Teste | **POST /api/auth/password**
9. ✅ Impl. | ✅ Teste | **GET /api/users**
10. ✅ Impl. | ✅ Teste | **POST /api/users**
11. ✅ Impl. | ✅ Teste | **DELETE /api/users/{username}**
12. ✅ Impl. | ✅ Teste | **POST /api/auth/recover/request**
13. ✅ Impl. | ✅ Teste | **POST /api/auth/recover/confirm**
14. ✅ Impl. | ❌ Teste | **POST /api/auth/language**

### Rotas Liberadas (1)
- ✅ **GET /api/auth/me** — [C105]

### Totalizador
- **Liberadas:** 1 / 15 (6.7%)
- **Pendentes no contrato:** 14 / 15
- **Teste HTTP completo:** 13 / 15 (language ainda não coberto)

---

## Ordem Recomendada de Liberação

Respeitando dependências, simplicidade e critério de "dados reais ou vazio honesto":

### Fase 1: Sessão (4 rotas)
1. **POST /api/auth/login** — núcleo; bloqueio por IP
2. **GET /api/auth/me** — já liberada; valida sessão
3. **POST /api/auth/logout** — fecha sessão
4. **Teste:** Login comum, login admin, logout, me sem sessão

### Fase 2: Segundo Fator (5 rotas)
5. **GET /api/auth/totp** — status simples
6. **POST /api/auth/totp/setup** — gera segredo
7. **POST /api/auth/totp/enable** — ativa; retorna recovery codes
8. **POST /api/auth/login/totp** — segunda etapa
9. **POST /api/auth/totp/disable** — desativa
10. **Teste:** Setup, enable, login 2FA, código certo/errado, disable

### Fase 3: Usuários (3 rotas)
11. **GET /api/users** — lista
12. **POST /api/users** — cria; role e language
13. **DELETE /api/users/{username}** — remove + limpeza
14. **Teste:** Create, list, delete, validação de papel

### Fase 4: Senha & Recuperação (3 rotas)
15. **POST /api/auth/password** — troca; requer atual
16. **POST /api/auth/recover/request** — pede código; cooldown 60s
17. **POST /api/auth/recover/confirm** — valida + nova senha; max 5 tentativas
18. **Teste:** Recuperação com código certo/errado, reuso, timeout

### Fase 5: Idioma (1 rota)
19. **POST /api/auth/language** — altera idioma
20. **Teste:** Incluir no harness de paridade antes de liberar

---

## Checklist para Liberar

Para cada rota de auth, antes de mover de "pendentes" para "liberadas" em `rotas_liberadas.json`:

- [ ] **Impl. Rust:** Handler em `backend-rs/src/testes/auth_r11_rotas.rs` (ou roteador de produção)
- [ ] **Fixture:** Casos de teste em `tests/fixtures/auth_r11_casos.json` → seção `"http"` → `"passos"`
- [ ] **Teste de paridade:** Script `scripts/gerar_auth_r11_http.py` gera fixture; `tests/test_auth_r11_parity.py::HttpAuthParidade` passa
- [ ] **Status code:** 200/201/204 em sucesso, 400/401/403/404 em erro (sem 500 ou 429 inesperado)
- [ ] **Corpo JSON:** Mesmo que Python (ou normalizado: `pending` → `<token>`, recovery_codes → count)
- [ ] **Cookie:** Set-cookie com Max-Age, HttpOnly, Path, SameSite (ou delete em logout)
- [ ] **Sem segredos em log:** Código, token, senha de teste nunca aparecem no erro
- [ ] **I18n pronto:** Mensagens em pt-BR com chaves i18n se houver plural/lista
- [ ] **No main.rs:** Rota NÃO está montada ainda (aguarda PR de ligação)

---

## Arquivos Relevantes

**Implementação:**
- `backend-rs/src/auth.rs` — hash_password, verify_password, arquivo_travado
- `backend-rs/src/auth_r11.rs` — lógica de negócio (TOTP, recuperação, validação)
- `backend-rs/src/testes/auth_r11_rotas.rs` — handlers HTTP (teste isolado)

**Testes:**
- `tests/test_auth_r11_parity.py` — parity com Python
- `scripts/gerar_auth_r11_http.py` — gera fixture HTTP
- `tests/fixtures/auth_r11_casos.json` — casos compartilhados

**Contrato Python:**
- `app/main.py` — todas as rotas (linhas ~1972–4755)
- `app/auth.py` — lógica de sessão, TOTP, recuperação

**Documentação:**
- `docs/AUTH-PROOF-DESIGN.md` — design de componentes atômicos
- `backend-rs/src/rotas_liberadas.json` — manifesto de rotas

---

## Ressalvas

### Sem Liberar Rota de Auth Sem Prova HTTP Completa
Cada rota precisa de teste de paridade antes de entrar em `"liberadas"`. Sem teste, fica em `"pendentes"` indefinidamente. Não é "quase pronto" ou "pronto amanhã" — é **pronto quando o teste passa**.

### Segurança: Nunca em Log
- Código de recuperação (6 dígitos) — nunca em erro ou log
- Token TOTP — nunca em mensagem
- Senha de teste — nunca em fixture públicoposte-commit; só em arquivo com chmod 600

### Compatibilidade Backward
Rotas de auth podem ser usadas pelo frontend, mobile e API pública. Mudança de contrato = versão nova de cliente necessária. Coordenar com produto.

### I18n Bilingue
Todas as mensagens de erro precisam de chave i18n em pt-BR e en. Exemplo: `{"detail": "auth.login.invalid"}` é traduzido no cliente.

---

## Próximas Ações

1. **Adicionar rotas pendentes** em `rotas_liberadas.json` (14 rotas)
2. **Completar harness** para POST /api/auth/language
3. **Rodar testes:** `cargo test` (auth_r11_rotas) + `python -m pytest tests/test_auth_r11_parity.py`
4. **PR de declaração:** Adiciona 14 rotas em `"pendentes"` + este documento
5. **PRs de liberação:** Uma rota ou grupo de rotas por PR, paridade provada, sem prompt do dono

---

Documento gerado em 2027-01-01 por inventário de branch `feature/rust-auth-paridade`.
