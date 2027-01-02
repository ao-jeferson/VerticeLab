# Harness de Paridade WebDAV Escrita (PUT, DELETE, MKCOL)

## Overview

Este harness prova a paridade HTTP entre o backend Python legado e o Rust para operações de escrita WebDAV:
- **PUT**: Upload/sobrescrita de arquivos
- **DELETE**: Remoção de arquivos e pastas
- **MKCOL**: Criação de pastas

Os testes validam que ambos os backends retornam o mesmo status, headers relevantes e resultado da operação.

## Estrutura de Testes

### Testes Python (paridade)

**Arquivo**: `tests/test_webdav_escrita_parity.py`

Compara comportamento entre Python FastAPI e Rust:
- Autenticação e autorização (401, 403)
- Disco somente-leitura (403)
- Criação de arquivos (201)
- Sobrescrita de arquivos existentes (201)
- Criação de pastas (201)
- Remoção de arquivos (204)
- Remoção de pastas vazias (204)
- Rejeição de operações em raiz do disco (405, 403)

**Rodas**:
```bash
cd /path/to/VerticeLab-webdav-escrita
python3 -m unittest tests.test_webdav_escrita_parity -v
```

### Testes de Integração Rust

**Arquivo**: `tests/test_webdav_escrita_rust_integration.py`

Testa o servidor Rust em execução contra um cliente HTTP:
- Autenticação com credenciais válidas e inválidas
- Disco somente-leitura
- PUT de novo arquivo e sobrescrita
- MKCOL de pasta nova
- DELETE de arquivo e pasta
- Rejeição em raiz do disco

**Roda**:
```bash
cd /path/to/VerticeLab-webdav-escrita
# Antes: inicia o servidor Rust (ex.: cargo run --bin verticelab --release)
VERTICELAB_DAV_ESCRITA_INTEGRACAO_URL=http://127.0.0.1:8100 \
  python3 -m unittest tests.test_webdav_escrita_rust_integration -v
```

### Testes Rust (unitários)

**Arquivo**: `backend-rs/src/main.rs` (módulo `testes_dav_escrita`)

Valida lógica de escrita sem dependência de Docker:
- Proteção: DELETE não pode remover pasta com raiz liberada
- Proteção: DELETE pode remover dentro da raiz
- Prazo de timeout baseado no método e tamanho
- Rejeição de escrita na raiz do disco (/dav/{nome})
- Disco somente-leitura

**Roda**:
```bash
cd /path/to/VerticeLab-webdav-escrita/backend-rs
cargo test testes_dav_escrita -- --nocapture
```

## Configuração de Compartilhamentos para Teste

Os testes usam uma fixture em diretório temporário com a estrutura:

```json
[
  {
    "name": "fotos",
    "kind": "webdav",
    "enabled": true,
    "path": "/tmp/.../fotos",
    "username": "usuario",
    "password_hash": "pbkdf2$...",
    "read_only": false
  },
  {
    "name": "somente_leitura",
    "kind": "webdav",
    "enabled": true,
    "path": "/tmp/.../app",
    "username": "leitor",
    "password_hash": "pbkdf2$...",
    "read_only": true
  }
]
```

**Credenciais de teste**:
- Usuário: `usuario` / Senha: `senha-teste-123`
- Usuário: `leitor` / Senha: `senha-teste-123`

## Status HTTP Esperado

| Operação | Cenário | Status | Detalhes |
|----------|---------|--------|----------|
| PUT/DELETE/MKCOL | Sem autenticação | 401 | WWW-Authenticate: Basic realm="VerticeLab" |
| PUT/DELETE/MKCOL | Credenciais inválidas | 401 | - |
| PUT/DELETE/MKCOL | Disco somente-leitura | 403 | "Este disco é somente leitura." |
| PUT/DELETE | Pasta com raiz liberada (DELETE apenas) | 403 | "Esta pasta contém uma pasta liberada..." |
| PUT | Arquivo novo | 201 | - |
| PUT | Arquivo existente | 201 | (sobrescreve) |
| MKCOL | Pasta nova | 201 | - |
| DELETE | Arquivo existente | 204 | (sem corpo) |
| DELETE | Pasta vazia | 204 | (sem corpo) |
| DELETE | Arquivo inexistente | 404 | - |
| PUT/DELETE/MKCOL | /dav/{nome} (raiz) | 405/403 | - |

## Validações de Paridade

Os testes comparam:

1. **Status HTTP**: Idêntico entre Python e Rust
2. **Headers importantes**:
   - `WWW-Authenticate` em 401
   - `Content-Length` (onde relevante)
3. **Corpo JSON**: Campos `detail` e `code` em erros
4. **Efeito colateral**: Arquivo/pasta criado/deletado no sistema

## Limitações

- Não testa operações concorrentes
- Não testa tamanho de upload > 1 GiB (simulado com timeout)
- Não testa symlink escape (validado por `files_rules::allowed()`)
- Não testa escrita em paths protegidos (.env, .git, etc.) — já coberto por regras de arquivo

## Promover para Liberadas

Após passar nos testes de paridade:

1. Confirmar que `rotas_liberadas.json` lista as rotas de escrita WebDAV:
   ```json
   ["PUT", "/dav/{}/{*}"],
   ["PUT", "/dav/{}"],
   ["DELETE", "/dav/{}/{*}"],
   ["DELETE", "/dav/{}"],
   ["MKCOL", "/dav/{}/{*}"],
   ["MKCOL", "/dav/{}"]
   ```

2. Regenerar contrato Swagger (Python 3.13 + uv):
   ```bash
   cd /path/to/VerticeLab-webdav-escrita
   uv run scripts/gera-swagger-rust.py
   ```

3. Validar que CI passa (GitHub Actions)

4. Mergear com mensagem:
   ```
   [R8c] WebDAV escrita paridade: PUT/DELETE/MKCOL autenticado, revogável, somente-leitura configurável
   ```

## Referências

- **Python legado**: `app/files_api.py::dav_router()` — rotas `/dav/{name}/{rest:path}`
- **Rust implementação**: `backend-rs/src/main.rs::dav_entrada()` e `dav_escrita()`
- **Autenticação**: `backend-rs/src/compartilhamentos.rs` — Basic auth com PBKDF2
- **Regras de arquivo**: `backend-rs/src/files_rules.rs` — validação de caminho, proteção de symlink
