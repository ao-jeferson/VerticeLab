# AuthFix8: Merge origin/feat/extincao-python (2027-01-02)

## Status

- Branch: `feature/rust-auth-promocao2` PR #606
- Base anterior (após #605): 181 liberadas / 16 pendentes
- Ação: Merge `origin/feat/extincao-python` sem rebaixar liberadas

## Mudanças de Rota

Rotas movidas de **pendentes** → **liberadas**:
- `GET /api/komodo/status`
- `POST /api/servidores`
- `DELETE /api/servidores/{}`

Rotas em **pendentes** (sem paridade HTTP provada):
- `POST /api/auth/language`
- `POST /api/auth/logout`
- `POST /api/publish`
- (+ 13 outras)

## Contagens Verificadas

```
liberadas: 181 ✓
pendentes: 16 ✓
soNoRust:  11

Total (liberadas + soNoRust): 192
```

**Esperado após #605**: 181/16  
**Atual (após merge)**: 181/16  
✓ **MATCH**

## Arquivos Regenerados (Python 3.13)

- `docs/API.en.md` — nenhuma alteração (já atualizado pelo merge)
- `docs/API.pt-BR.md` — nenhuma alteração (já atualizado pelo merge)
- `docs/api-contrato.json` — nenhuma alteração (já atualizado pelo merge)

## CI Status

Compose falhou em paridade HTTP:
- `KeyError: 'widgets'` — widget ausente
- `FALHA POST /api/auth/language, /api/auth/logout` — sem paridade HTTP provada (esperado)
- `FALHA POST reveal` — várias divergências (esperado, sem paridade)

Esses pendentes são rastreados em pendentes.json e aguardam prova de paridade HTTP no Compose real.

## Próximo Passo

Sem PR/merge: backend Rust promovido apenas com prova real de Compose (CI verde com --rust-na-frente).
