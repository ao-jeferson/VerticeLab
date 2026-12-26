# Testes de ponta a ponta

Usam o painel pelo navegador, com o Playwright, em um servidor descartável: um container com o próprio Docker dentro. Nada roda em servidores reais, e o `infra/.env` local não é lido.

Precisa de Docker local e Node 22.

```bash
cd e2e
npm ci
npx playwright install chromium

npm test              # todos os fluxos, na ordem da tabela
npm run test:backup   # um fluxo só, em um servidor novo
npm run relatorio     # abre o relatório da última execução
```

Rodar um fluxo só também instala o painel e um app antes dele, pelos testes `assistente` e `loja`.

| Comando | O que confere |
|---|---|
| `test:assistente` | Primeira instalação só com o IP: administrador, repositório, token e login |
| `test:loja` | Achar, revisar e publicar um app |
| `test:app` | Abrir, parar e iniciar |
| `test:terminal` | Logs e terminal do app |
| `test:atalhos` | Atalho para um endereço de fora |
| `test:busca` | Busca geral (Ctrl+K) |
| `test:widgets` | Previsão do tempo e bloco de notas |
| `test:versoes` | Reaplicar o que está no Git, comparar, voltar e avançar |
| `test:arquivos` | Pastas liberadas, editar, enviar, renomear, apagar e itens protegidos |
| `test:usuarios` | Usuário comum e o que ele não alcança, recuperação de senha e encerrar a sessão |
| `test:alertas` | ntfy, Telegram, aviso de app parado e silêncio |
| `test:historico` | Gráficos do servidor e do app, consumo por app e atividades |
| `test:aparencia` | Tema, cor, imagem de fundo e idioma |
| `test:ajustes` | Variáveis, recriar serviço, ocultar e agrupar apps, agenda de backup |
| `test:operacao` | Visão geral, nome, fuso, atualizações, serviços, disco e reinício do servidor |
| `test:celular` | Abas, botão voltar e largura das telas |
| `test:backup` | Backup e restauração dos dados |
| `test:atualizar` | Versão nova do app, ignorar, atualizar e a volta automática |
| `test:remover` | Remover o app e os dados |
| `test:senha` | Troca de senha, também no Komodo e no Kopia |
| `test:reset` | Voltar ao estado inicial |

## Para escrever testes

| Variável | Para quê |
|---|---|
| `E2E_MANTER=1` | Não apaga o servidor no fim. Para apagar: `npm run derrubar` |
| `E2E_REUSAR=1` | Usa o servidor mantido. Junte com `--no-deps`: `E2E_REUSAR=1 npm run test:busca -- --no-deps` |
| `E2E_IMAGEM_PAINEL` | Usa uma imagem do painel já construída |
| `E2E_PORTA`, `E2E_PORTA_APP` | Trocam as portas 18000 e 18081 |

Um fluxo novo é um arquivo em `testes/`, uma entrada em `playwright.config.js` e um comando em `package.json`.

## O que é simulado

O painel, o Postgres, o Kopia, o registro de imagens e o app instalado são reais. São simulados:
- em `servidor/simulado.py`: Komodo, GitHub, Docker Hub, previsão do tempo, IP público, ntfy e Telegram;
- em `servidor/host.sh`: systemd e apt do servidor. Os pedidos de atualizar e reiniciar são só anotados.

Por isso, estes testes não substituem a [conferência](../docs/RELEASE.md) em um servidor de verdade. Também ficam de fora: domínio e HTTPS (aba Acesso), notificações por MQTT e push, sensores e SMART.
