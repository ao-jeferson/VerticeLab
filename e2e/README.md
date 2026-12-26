# Testes de ponta a ponta

**Em andamento:** veja "Situação" abaixo antes de usar.

Usam o painel pelo navegador, com o Playwright, em um servidor descartável: um container com o próprio Docker dentro. Nada roda em servidores reais, e o `infra/.env` local não é lido.

```bash
cd e2e
npm ci
npx playwright install chromium
npm test
```

Precisa de Docker local e Node 22. Um fluxo só, com o que ele exige antes: `npm test -- --project=backup`.

| Variável | Para quê |
|---|---|
| `E2E_MANTER=1` | Não apaga o servidor no fim. Para apagar: `npm run derrubar` |
| `E2E_REUSAR=1` | Usa o servidor mantido. Junte com `--no-deps` |
| `E2E_IMAGEM_PAINEL` | Usa uma imagem do painel já construída |
| `E2E_PORTA`, `E2E_PORTA_APP` | Trocam as portas 18000 e 18081 |

O painel, o Postgres, o Kopia e o app instalado são reais. O Komodo, o Git, a previsão do tempo e o IP público são simulados em `servidor/simulado.py`: estes testes não substituem a conferência com o Komodo real.

## Situação

- Passaram: assistente, Loja, abrir o app, widgets e busca.
- `app.spec.js`, parar e iniciar: falha por um defeito do painel. Um app com healthcheck, depois de parado, aparece como "Não responde" e sem o botão Iniciar (`containerState`, em `frontend/src/lib/apps.js`, olha a saúde antes do estado).
- `backup.spec.js`: o backup termina, mas o Flatnotes grava dentro do container e o resultado é "Com aviso", não "Feito". Falta ajustar a espera; a restauração ainda não foi exercitada.
- `senha.spec.js`: escrito, nunca rodou.
- A construção da imagem do painel por `npm test` ainda não foi exercitada; os testes usaram `E2E_IMAGEM_PAINEL`.
