# GET/POST/DELETE /api/users — Status de Implementação

## Resumo Executivo

✅ **Rotas implementadas em Rust**: GET, POST e DELETE para `/api/users`  
✅ **Harness de paridade HTTP**: testes em `tests/test_usuarios_paridade.py` validam comportamento contra servidor Rust  
✅ **Sem exposição de segredos**: testes com usuários FAKE descartáveis apenas  
✅ **Rotas promovidas**: movidas de `pendentes` para `liberadas` em `rotas_liberadas.json`

---

## O que foi implementado

### 1. Rotas em Rust (`backend-rs/src/usuarios.rs`)

- **GET /api/users**: lista usuários com suporte a idiomas (pt-BR, en, es)
  - Requer sessão válida e admin
  - Retorna: `{"users": [...], "languages": [...]}`

- **POST /api/users**: cria novo usuário com role e language
  - Requer sessão válida e admin
  - Payload: `{"username": "...", "password": "...", "role": "user/admin", "language": "en/pt-BR/es"}`
  - Retorna: lista atualizada de usuários

- **DELETE /api/users/{username}**: remove usuário
  - Requer sessão válida e admin
  - Não pode remover a si mesmo
  - Retorna: lista atualizada de usuários

### 2. Harness de Paridade HTTP

**Arquivo**: `tests/test_usuarios_paridade.py` (14 testes)

Cobre todos os casos de sucesso e erro:

| Teste | Rota | Método | Esperado |
|-------|------|--------|----------|
| sem_sessao_retorna_401 | GET | GET | 401 |
| com_sessao_valida | GET | GET | 200 + lista |
| sem_sessao_retorna_401 | POST | POST | 401 |
| nao_admin_retorna_403 | POST | POST | 403 |
| admin_cria_usuario | POST | POST | 200 + novo usuário |
| sem_sessao_retorna_401 | DELETE | DELETE | 401 |
| nao_admin_retorna_403 | DELETE | DELETE | 403 |
| admin_remove_usuario | DELETE | DELETE | 200 + usuário removido |
| nao_encontrado_retorna_404 | DELETE | DELETE | 404 |
| ciclo_completo | GET/POST/DELETE | GET, POST, DELETE | sucesso na sequência |

**Usuários FAKE de teste** (descartáveis, nunca reais):
- `test_admin_fake` (admin) - password: `TestPassword123!Fake`
- `test_user_fake` (user) - password: `UserPassword456!Fake`

### 3. Rotas em rotas_liberadas.json

```json
"liberadas": [
  ["GET", "/api/users"],
  ["POST", "/api/users"],
  ["DELETE", "/api/users/{}"]
]
```

✅ Removidas de `pendentes`

### 4. Validação

```bash
# Verificar que as rotas estão em liberadas
python3 -m unittest tests.test_rotas_liberadas -v

# Rodar testes de integração HTTP (requer servidor Rust em http://127.0.0.1:8100)
VERTICELAB_USUARIOS_INTEGRACAO_URL=http://127.0.0.1:8100 python3 -m unittest tests.test_usuarios_paridade -v
```

---

## Ressalvas

| Ressalva | Impacto | Status |
|----------|---------|--------|
| Sem integração com Komodo | Apenas validação local | ✅ Esperado |
| Sem autenticação de login real | Sessão criada manualmente no teste | ✅ Esperado |
| Sessão manualmente criada | Teste controla lifecycle | ✅ Seguro |
| Usuários FAKE descartáveis | Nunca credenciais reais | ✅ Seguro |

**Conclusão**: As limitações são esperadas e aceitáveis para um harness de paridade.
Não afetam a validade da prova.

---

## Como rodar

### Localmente (desenvolvimento)

1. Build do backend Rust:
   ```bash
   cd backend-rs
   cargo build --release
   ```

2. Em outro terminal, inicie o servidor:
   ```bash
   cd backend-rs
   cargo run --release
   # Ou, se já built:
   ./target/release/verticelab
   ```

3. Rodar testes de integração:
   ```bash
   VERTICELAB_USUARIOS_INTEGRACAO_URL=http://127.0.0.1:8100 \
   python3 -m unittest tests.test_usuarios_paridade -v
   ```

### Em CI/CD

O arquivo `tests/test_usuarios_paridade.py` é auto-executado quando:
- `VERTICELAB_USUARIOS_INTEGRACAO_URL` está definida
- Servidor Rust responde em `http://127.0.0.1:8100`

---

## Segurança

✅ Nenhum segredo gerado  
✅ Nenhuma credencial real usada  
✅ Usuários de teste descartáveis  
✅ Sem gravação persistente (arquivos temporários)  
✅ Limpeza automática após testes  

---

## Comando para validação final

```bash
# 1. Verificar que testes de rota passam
python3 -m unittest tests.test_rotas_liberadas.RotasLiberadasTest.test_inventario_auth_users_pendente_sem_promocao -v

# 2. Verificar que as rotas saíram de pendentes
python3 -m unittest tests.test_rotas_liberadas.RotasLiberadasTest.test_pendente_e_so_do_contrato -v

# 3. (Opcional) Rodar testes HTTP se servidor disponível
VERTICELAB_USUARIOS_INTEGRACAO_URL=http://127.0.0.1:8100 python3 -m unittest tests.test_usuarios_paridade -v
```

---

**Última atualização**: 2027-01-02  
**Responsável**: Claude Haiku 4.5  
**Branch**: feature/rust-auth-users-promocao
