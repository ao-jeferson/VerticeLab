# Inventário de Rotas: Família usuarios-IA

Documento registrando o status completo da migração da família usuarios-IA/credenciais/atalhos/rede/configuracoes/notificações/alertas de Python para Rust.

## Critério de Pronto

Uma rota só entra em `rotas_liberadas` depois que:
1. Implementação Rust está completa
2. Testes comprovam paridade HTTP com Python
3. Status code, headers e corpo são idênticos

## Grupo: CREDENCIAIS

Rotas de gerenciamento de chaves e credenciais salvas. Dados em `setup_config` (Postgres).

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/credentials | Admin | ✅ liberada | Rust | Lista nomes, rótulos, estado. Sem valores. |
| POST | /api/credentials/{name}/reveal | Admin (senha) | ❌ pendente | Rust | Retorna o valor; registra quem viu. NEVER_REVEAL: ia_openai, ia_claude. Impl. Rust mas sem paridade HTTP provada. |
| PUT | /api/credentials/{name} | Admin | ✅ liberada | Rust | Grava ou altera; valor vazio apaga. |
| DELETE | /api/credentials/{name} | Admin | ✅ liberada | Rust | Remove credencial custom (não embutida). |

**Dependências**: setupdb (Postgres), authn (senha admin)
**Rota leve?**: SIM (apenas CRUD simples)
**Ordem sugerida**: Revelar depois de liberadas (GET/PUT/DELETE existem)

---

## Grupo: IA - CONEXÕES

Rotas de cadastro e gerenciamento de conexões com provedores de IA. Dados em arquivos JSON com permissão 600.

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/ai/connections | Admin | ✅ liberada | Rust | Lista conexões, estado, modelos. Chave nunca é retornada. |
| POST | /api/ai/connections | Admin | ❌ pendente | Python | Cria nova conexão; usa api_key do corpo. |
| PUT | /api/ai/connections/{conn_id} | Admin | ❌ pendente | Python | Altera; api_key ausente/null mantém; "" remove; outro valor troca. |
| DELETE | /api/ai/connections/{conn_id} | Admin | ❌ pendente | Python | Remove conexão. |
| POST | /api/ai/connections/{conn_id}/check | Admin | ❌ pendente | Python | Testa conexão (lista modelos, atualiza estado). |

**Dependências**: ai_providers (OpenAI, Anthropic), threading (checagem periódica de fundo)
**Rota leve?**: MÉDIO (envolve I/O externo)
**Ordem sugerida**: POST + PUT + DELETE (escrita), depois check (leitura com efeito colateral)

---

## Grupo: ATALHOS

Rotas de gerenciamento de atalhos/shortcuts. Dados em Vikunja (app de tarefas).

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/shortcuts | Sessão | ✅ liberada | Rust | Lista atalhos. |
| POST | /api/shortcuts | Admin | ✅ liberada | Rust | Cria novo atalho. |
| DELETE | /api/shortcuts/{item_id} | Admin | ✅ liberada | Rust | Remove atalho. |

**Dependências**: Vikunja API
**Rota leve?**: SIM
**Status**: ✅ Já porting pronto. Verificar paridade.

---

## Grupo: GRUPOS

Rotas de gerenciamento de grupos de dispositivos/containers. Dados em Postgres.

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/groups | Sessão | ✅ liberada | Rust | Lista grupos. |
| POST | /api/groups | Admin | ✅ liberada | Rust | Cria novo grupo. |
| DELETE | /api/groups/{name} | Admin | ✅ liberada | Rust | Remove grupo. |

**Dependências**: Postgres
**Rota leve?**: SIM
**Status**: ✅ Já porting pronto. Verificar paridade.

---

## Grupo: NOTIFICAÇÕES

Rotas de configuração e teste de canais de notificação. Dados em Postgres.

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/notifications/channels | Sessão | ✅ liberada | Rust | Lista canais (Telegram, SMTP, Discord, etc.). |
| PUT | /api/notifications/channels/{channel} | Admin | ✅ liberada | Rust | Altera configuração do canal (sem expor tokens). |
| POST | /api/notifications/test/{channel} | Admin | ✅ liberada | Rust | Envia teste pelo canal. |
| GET | /api/notifications/push/key | Sessão | ❌ pendente | Rust | Retorna chave VAPID para push notifications. Impl. Rust mas sem paridade HTTP provada. ⚠️ SOBREPOSIÇÃO: feature/rust-push também porta. |
| POST | /api/notifications/push/subscribe | Sessão | ❌ pendente | Rust | Registra subscription de push. Impl. Rust mas sem paridade HTTP provada. ⚠️ SOBREPOSIÇÃO: feature/rust-push também porta. |

**Dependências**: Postgres, provedores de notificação (Telegram, Discord, SMTP)
**Rota leve?**: SIM (push/key e push/subscribe são leves)
**Ordem sugerida**: GET/PUT/POST test primeiro (já em Rust). Push depois.
**⚠️ ATENÇÃO - SOBREPOSIÇÃO DETECTADA**: feature/rust-push (commit 8e46d09e) também porta as rotas GET /api/notifications/push/key e POST /api/notifications/push/subscribe. Ambas as branches têm implementações similares. Coordenar merge: manter implementação que passar em paridade HTTP provada, descartar duplicata.

---

## Grupo: ALERTAS

Rotas de configuração e histórico de alertas. Dados em Postgres.

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/alerts | Sessão | ❌ pendente | Python | Lista alertas ativos (?). Falta clareza na implementação Python. |
| POST | /api/alerts/delete | Admin | ❌ pendente | Python | Marca alerta como resolvido/ignorado. |
| GET | /api/alerts/history | Sessão | ✅ liberada | Rust | Histórico de alertas fechados. |
| GET | /api/alerts/settings | Admin | ✅ liberada | Rust | Configurações (limites, habilitados). |
| PUT | /api/alerts/settings | Admin | ✅ liberada | Rust | Altera configurações. |
| PUT | /api/alerts/mute | Admin | ✅ liberada | Rust | Silencia alerta por tempo. |

**Dependências**: Postgres, thread de verificação periódica de saúde
**Rota leve?**: SIM
**Ordem sugerida**: GET /api/alerts (se necessário), depois POST delete.

---

## Grupo: WALLPAPERS

Rotas de gerenciamento de papéis de parede. Arquivos em disco, metadados em Postgres.

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/wallpapers | Sessão | ✅ liberada | Rust | Lista papéis de parede (nome, tamanho, URL). |
| POST | /api/wallpapers | Admin | ✅ liberada | Rust | Faz upload novo. |
| GET | /api/wallpapers/{key} | Sessão | ✅ liberada | Rust | Serve o arquivo (imagen). |
| DELETE | /api/wallpapers/{key} | Admin | ✅ liberada | Rust | Remove papel. |

**Dependências**: Sistema de arquivos
**Rota leve?**: SIM
**Status**: ✅ Já porting pronto. Verificar paridade.

---

## Grupo: CONFIGURAÇÃO - LAYOUT

Rotas de configuração de layout da tela inicial (home). Dados em Postgres (setup_config).

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/home-layout | Sessão | ✅ liberada | Rust | Retorna layout salvo. |
| PUT | /api/home-layout | Admin | ✅ liberada | Rust | Grava layout novo (widgets, ordem, tamanho). |

**Dependências**: Postgres
**Rota leve?**: SIM
**Status**: ✅ Já porting pronto. Verificar paridade.

---

## Grupo: CONFIGURAÇÃO - REDE

Rotas de configuração e diagrama de rede. Dados em Postgres e integrações (Tailscale, AdGuard).

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/settings/network | Sessão | ✅ liberada | Rust | Retorna portas, IPs (LAN, Tailscale). |
| GET | /api/network/diagram | Sessão | ✅ liberada | Rust | Retorna diagrama de dispositivos da rede. |
| PUT | /api/network/diagram | Admin | ✅ liberada | Rust | Altera diagrama (positions, labels, tipos). |

**Dependências**: Postgres, Tailscale, network inspection
**Rota leve?**: SIM
**Status**: ✅ Já porting pronto. Verificar paridade.

---

## Grupo: CONFIGURAÇÃO - VARIÁVEIS (ENV)

Rotas de gerenciamento de variáveis de ambiente (infra/.env). Dados em arquivo e Postgres (histórico).

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/env | Admin | ✅ liberada | Rust | Lista variáveis (chave, tipo, valor sem segredo). |
| PUT | /api/env/{key} | Admin | ❌ pendente | Python | Altera variável; se segredo e vazio, mantém. |
| GET | /api/env/history | Admin | ✅ liberada | Rust | Histórico de versões do infra/.env. |
| GET | /api/env/history/compare | Admin | ✅ liberada | Rust | Diferença entre duas versões (segredos sem valor). |
| POST | /api/env/history/{direction} | Admin | ❌ pendente | Python | Volta (back) ou avança (forward) para versão anterior/posterior. |
| POST | /api/env/recreate | Admin (senha) | ❌ pendente | Python | Recria serviço com infra/.env atual (Limpeza). |

**Dependências**: Arquivo infra/.env, Postgres (histórico), Docker (recreate), git (mirror)
**Rota leve?**: SIM (GET/PUT leves). POST/recreate medium.
**Ordem sugerida**: PUT /api/env/{key} (dependência do recreate), depois history/back-forward, depois recreate.

---

## Grupo: WIDGETS e TODOS

Rotas de widgets e lista de tarefas. Dados em Vikunja.

| Método | Caminho | Autenticação | Status em rotas_liberadas | Impl. | Observações |
|--------|---------|--------------|--------------------------|-------|-------------|
| GET | /api/todos | Sessão | ✅ liberada | Rust | Lista tarefas. |
| POST | /api/todos | Admin | ✅ liberada | Rust | Cria tarefa. |

**Dependências**: Vikunja API
**Rota leve?**: SIM
**Status**: ✅ Já porting pronto. Verificar paridade.

---

## RESUMO EXECUTIVO

### Rotas já em rotas_liberadas (32):
- ✅ GET /api/credentials
- ✅ PUT /api/credentials/{name}
- ✅ DELETE /api/credentials/{name}
- ✅ GET /api/ai/connections
- ✅ GET /api/shortcuts
- ✅ POST /api/shortcuts
- ✅ DELETE /api/shortcuts/{item_id}
- ✅ GET /api/groups
- ✅ POST /api/groups
- ✅ DELETE /api/groups/{name}
- ✅ GET /api/notifications/channels
- ✅ PUT /api/notifications/channels/{channel}
- ✅ POST /api/notifications/test/{channel}
- ✅ GET /api/alerts/history
- ✅ GET /api/alerts/settings
- ✅ PUT /api/alerts/settings
- ✅ PUT /api/alerts/mute
- ✅ GET /api/wallpapers
- ✅ POST /api/wallpapers
- ✅ GET /api/wallpapers/{key}
- ✅ DELETE /api/wallpapers/{key}
- ✅ GET /api/home-layout
- ✅ PUT /api/home-layout
- ✅ GET /api/settings/network
- ✅ GET /api/network/diagram
- ✅ PUT /api/network/diagram
- ✅ GET /api/env
- ✅ GET /api/env/history
- ✅ GET /api/env/history/compare
- ✅ GET /api/todos
- ✅ POST /api/todos

### Rotas pendentes (12):

#### CREDENCIAIS (1):
1. POST /api/credentials/{name}/reveal ← Requer confirmação de senha

#### IA - CONEXÕES (4):
2. POST /api/ai/connections
3. PUT /api/ai/connections/{conn_id}
4. DELETE /api/ai/connections/{conn_id}
5. POST /api/ai/connections/{conn_id}/check

#### NOTIFICAÇÕES (2):
6. GET /api/notifications/push/key
7. POST /api/notifications/push/subscribe

#### ALERTAS (2):
8. GET /api/alerts
9. POST /api/alerts/delete

#### ENV (3):
10. PUT /api/env/{key}
11. POST /api/env/history/{direction}
12. POST /api/env/recreate

### Ordem recomendada de porting (rotas mais leves primeiro):

**Fase 1 — Leves, sem efeitos colaterais (Push buttons)**:
1. POST /api/credentials/{name}/reveal (requer senha admin: preto do branco)
2. GET /api/notifications/push/key (chave VAPID, leitura)
3. POST /api/notifications/push/subscribe (registra subscription simples)

**Fase 2 — CRUD de IA (dependência do laço de fundo)**:
4. POST /api/ai/connections (criar)
5. PUT /api/ai/connections/{conn_id} (alterar)
6. DELETE /api/ai/connections/{conn_id} (remover)
7. POST /api/ai/connections/{conn_id}/check (teste, com estado)

**Fase 3 — Alertas (falta clareza no Python)**:
8. GET /api/alerts (necessário entender o que o Python retorna)
9. POST /api/alerts/delete

**Fase 4 — ENV (dependências múltiplas)**:
10. PUT /api/env/{key}
11. POST /api/env/history/{direction}
12. POST /api/env/recreate (requer Docker, Git, shell)

---

## Prova de Paridade

Antes de liberar cada rota:

1. **Rust implementada**: Endpoint responde com mesmo status code, headers, corpo
2. **Teste HTTP**: `curl` ou harness compara resposta Rust vs Python com dados idênticos
3. **Segredos**: Nunca expor em logs; dados falsos em testes
4. **Cadastro**: Rota vai para `rotas_liberadas` JSON só depois da prova

Exemplo de teste:
```bash
# Python
curl -s -X GET http://localhost:8001/api/env \
  -H "Authorization: Bearer <token>" | jq . > /tmp/python.json

# Rust
curl -s -X GET http://localhost:5000/api/env \
  -H "Authorization: Bearer <token>" | jq . > /tmp/rust.json

# Comparação
diff /tmp/python.json /tmp/rust.json
```

---

## Status de Implementação

**Rodada 1 — Porting em Andamento (branch feature/rust-usuarios-ia)**:
- [x] GET /api/notifications/push/key (implementado, em teste de compilação)
- [x] POST /api/notifications/push/subscribe (implementado, em teste de compilação)
- [x] POST /api/credentials/{name}/reveal (implementado, em teste de compilação)

**Rodada 2 — Próximas (planejadas)**:
- [ ] POST /api/ai/connections
- [ ] PUT /api/ai/connections/{conn_id}
- [ ] DELETE /api/ai/connections/{conn_id}
- [ ] POST /api/ai/connections/{conn_id}/check

---

## Teste de Paridade HTTP

Antes de liberar qualquer rota de "pendentes", execute:

```bash
# Gera fixtures de teste
python3 tests/gerar_usuarios_ia_casos.py

# Roda testes de paridade HTTP (requer Python em 8001 e Rust em 5000)
VERTICELAB_PYTHON_URL=http://localhost:8001 \
VERTICELAB_RUST_URL=http://localhost:5000 \
python3 -m pytest tests/test_usuarios_ia_parity.py -v
```

Ou com unittest:
```bash
python3 -m unittest discover tests test_usuarios_ia_parity -v
```

### Status de Paridade (Rodada 2 — usuarios-IA2)

3 rotas foram marcadas como "liberadas" SEM paridade HTTP provada:
- GET /api/notifications/push/key (movida para pendentes)
- POST /api/notifications/push/subscribe (movida para pendentes)
- POST /api/credentials/{name}/reveal (movida para pendentes)

Motivo: Compilação funcionou, testes unitários passaram, mas HTTP parity com Python ainda não foi testada em ambiente real.

Ação necessária: Rodar ambiente completo (Python em 8001, Rust em 5000) com dados de teste reais e validar respostas HTTP idênticas antes de mover de volta para "liberadas".

## Notas

- Todas as credenciais/tokens/senhas usam dados FALSOS em testes; nunca legam reais.
- I18n (pt-BR/en/es) será aplicado só se houver mudança em rotas com mensagens.
- Swagger será atualizado com bilíngue (EN+PT) conforme rotas forem portadas.
- Rotas sem paridade HTTP provada voltam SEMPRE para "pendentes" até que a prova seja feita.
