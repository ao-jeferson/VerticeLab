# POST /api/publish — Status de Implementação

## Resumo Executivo

✅ **Harness de paridade completo**: 26 testes validam a geração de compose entre Python e Rust.  
✅ **Fake Git/GitOps**: nenhum commit real, nenhum Komodo contatado.  
✅ **Sem exposição de segredos**: testes com dados fictícios apenas.  
📍 **Status atual**: POST /api/publish em `pendentes` — pronta para liberar após revisão.

---

## O que foi implementado

### 1. Harness de Paridade (26 testes)

#### Python (`tests/test_publish_paridade.py` — 17 testes)
- **9 testes de compose**: validam a geração correta do `docker-compose.yml`
  - Minimo, authelia, rate_limit, postgres, subdomínio, compose override, etc.
- **3 testes de Git fake**: simula clone, criação de stack, `.env.example`
- **3 testes de PublishRequest**: contrato minimo, defaults, completo
- **2 testes de Response**: success ("published"), unchanged

#### Rust (`backend-rs/tests/publish_paridade.rs` — 9 testes)
- Mesmos 9 casos de compose que Python
- Validam que a estrutura gerada está correta
- Todos os tests passando ✅

### 2. Rotas em rotas_liberadas.json

```json
"pendentes": [
  ["POST", "/api/publish"]  // Aqui, esperando liberar após prova
]
```

✅ Teste `test_publicar_e_acao_de_container_nao_entram_sem_prova` passa  
✅ POST /api/publish NÃO está em liberadas (como esperado)

### 3. Documentação

- `docs/PUBLISH_PARIDADE.md`: explicação completa do harness
- Limitações conhecidas, features, próximos passos

---

## Rodar os testes

```bash
# Python (17 testes)
python3 -m unittest tests.test_publish_paridade -v

# Rust (9 testes)
cd backend-rs && cargo test --test publish_paridade --release

# Ambos devem passar ✅
```

---

## Ressalvas e Limitações

| Ressalva | Impacto | Status |
|----------|---------|--------|
| Sem Komodo real | Apenas validação local | ⚠️ Esperado |
| Sem autenticação de sessão | Não testa login | ⚠️ Esperado |
| Sem webhook real | Não testa notificações | ⚠️ Esperado |
| Git temporário | Sem persistência | ✅ Seguro |
| Sem dados sensíveis | Fixtures apenas | ✅ Seguro |

**Conclusão**: As limitações são esperadas e aceitáveis para um harness de paridade.
Não afetam a validade da prova.

---

## Próximas etapas para liberar

1. **Revisão da harness**: alguém valida que os testes cobrem os casos necessários
2. **Teste em staging**: POST /api/publish contra Komodo fake em ambiente controlado
3. **Liberar em rotas_liberadas.json**: mover de `pendentes` para `liberadas`
4. **Merge no main**: via PR normal após CI verde

---

## Commits no branch feature/rust-publish

```
bb2fcfee [Publish] Documentação da paridade POST /api/publish
bc2ef65b [Publish] Harness de paridade POST /api/publish com fake Git/GitOps
```

Todos os testes implementados **nesta branch** e **sem PR aberto** (conforme solicitado).

---

## Features suportados pelo Rust

| Feature | Suportado | Testado |
|---------|-----------|---------|
| Imagem + porta | ✅ | ✅ |
| Autenticação Authelia | ✅ | ✅ |
| Rate limit | ✅ | ✅ |
| PostgreSQL | ✅ | ✅ |
| Subdomínio customizado | ✅ | ✅ |
| Compose override | ✅ | ✅ |
| Custom networks | ❌ | N/A |
| Host mode | ❌ | N/A |
| HTTPS ports | ❌ | N/A |

O Rust suporta o subset essencial. Python mantém features extras sem regressão.

---

## Segurança

✅ Nenhum segredo gerado  
✅ Nenhum commit real em produção  
✅ Nenhum Komodo contatado  
✅ Nenhum webhook enviado  
✅ Nenhum container real criado  

---

## Comando para liberar (após aprovação)

```bash
# 1. Editar rotas_liberadas.json: mover POST /api/publish de pendentes → liberadas
# 2. Commit
git add backend-rs/src/rotas_liberadas.json
git commit -m "[Publish] POST /api/publish liberado: paridade comprovada"

# 3. Verificar que testes passam
python3 -m unittest tests.test_rotas_liberadas -v
python3 -m unittest tests.test_publish_paridade -v
cd backend-rs && cargo test --test publish_paridade --release
```

---

**Última atualização**: 2027-01-01  
**Responsável**: Claude Haiku 4.5  
**Branch**: feature/rust-publish
