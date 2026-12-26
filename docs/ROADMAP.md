# Roadmap Curado — VerticeLab (HexCasa + Atrio + Cosmos Cloud)

## Curadoria: O que entra vs. O que fica fora
- **Fica fora (anti-bagunça):** Instalação local fora do Git, proxy próprio (usamos **Traefik**), autenticação própria pesada (usamos **Cloudflare Access / Authelia**).
- **Entra (melhor dos 3 mundos):** Visual limpo e *Command Deck* (**Atrio / HexCasa**), métricas por container e file manager (**HexCasa**), segurança de rotas e marketplace curado (**Cosmos Cloud**), tudo 100% **GitOps** via **Komodo**.

---

## Entregue (v1.0 → v2.7)
- **Dashboard & UX:** Cards quadrados estilo Atrio com ícones `selfh.st`, menu `⋮` (Settings com CPU/RAM, Logs), Widgets (Tempo, Tarefas, Komodo) e detecção automática PC/Mobile.
- **Monitoramento:** CPU, Temperatura, RAM, Partições, Redes (WAN/LAN/Tailscale), DNS (AdGuard/Pi-hole), Rotas Traefik clicáveis com health-check HTTP e Histórico GitOps.
- **Loja GitOps:** Catálogo `selfh.st` com categorizador persistente, paginação, sinalização de instalados, preview YAML, `.env` e notificações Webhook.
- **Admin & Arquivos:** Explorador de arquivos `/srv/stacks` e Configuração Form/YAML.

## Entregue na main, ainda sem versão lançada (25/12/2026)

O detalhe de cada item está em "Não lançado", no `CHANGELOG.md`. "Conferido" quer dizer testado em uma VM Debian com o Komodo real.

- [x] **Assistente só com IP:** domínio opcional, endereços para salvar, serviços verificados e Komodo pronto ao concluir. Conferido.
- [x] **Loja no painel novo:** sugestões, descrições, cerca de 140 apps com imagem e porta verificadas, e dados nas pastas certas. Conferido.
- [x] **Versões dos apps:** voltar, avançar ou aplicar pelo painel. Conferido.
- [x] **Remover app:** com os dados preservados por padrão. Conferido.
- [x] **Administração do servidor:** nome, fuso, atualizações, serviços, logs e espaço. Conferido, menos instalar atualizações, reiniciar e desligar.
- [x] **Sensores, discos e SMART:** falta conferir sensores e SMART em um servidor físico.
- [x] **Aparência e UI Kit:** contraste automático, papel de parede próprio e componentes para copiar. Conferido.
- [x] **Painel inteiro no celular:** conferido no navegador; falta um aparelho real.
- [x] **Abrir e controlar apps:** iniciar, parar, reiniciar, uso, logs e terminal no painel lateral. Falta conferir na VM.
- [x] **Busca com Ctrl+K** e atalhos externos. Falta conferir na VM.
- [x] **Opções de instalação na Loja:** com as avançadas separadas e o endereço do app como link. Falta conferir na VM.
- [x] **Carregamento novo, favicon e ícones.** Falta conferir na VM e em um celular real.
- [x] **Grupos com rede compartilhada.** Conferido.
- [x] **Canais Telegram, MQTT e Push:** falta testar o envio real.

---

## Próximas Versões

### Em andamento
- **Backup por app:** agenda, restauração e destino externo.
- **Atualização dos apps:** aviso de versão nova, backup antes e volta automática se o app não subir.
- **Gerenciador de arquivos:** navegar, editar e enviar arquivos.
- **Histórico e alertas:** atividades gravadas, limites ajustáveis, silêncio por app e canal ntfy.
- **Gráficos:** 24 horas e 7 dias, consumo por app e acesso por Tailscale.
- **Loja:** detalhes e formulário melhores, YAML em aba própria com validação, volta ao mesmo ponto da lista e imagens do catálogo conferidas no registro.
- **Visual:** revisão do layout tela por tela.

### v2.8.2 — Atualização, Gerenciamento & Imutabilidade (pedido em 25/12/2026)
- [ ] **Rotina de atualização do VerticeLab:** checar nova versão, mostrar o que muda, fazer backup do estado, recriar a UI, checar a saúde e permitir voltar à versão anterior.
- [ ] **Configuração em dois modos:** formulário e YAML do compose, com validação antes de aplicar.
- [ ] **Busca no celular:** falta o botão no topo.
- [ ] **Comparar versões na tela:** a configuração e o compose já são versionados e dá para voltar; falta mostrar a diferença.
- [ ] **Widgets:** avaliar widgets na tela inicial, como relógio e bloco de notas.

### v2.9 — Rede & Segurança
- [ ] **Segundo fator (TOTP) e login único (SSO):** o Komodo aceita OIDC; o Kopia não.
- [ ] **Middlewares do Traefik:** ligar e desligar limite de taxa e geoblock por rota no painel novo. Hoje só existem em `/legado`.
- [ ] **Trocar a própria senha** pelo painel novo.
- [x] **Loja com domínio:** oferecer o Authelia só quando ele existir.
- [ ] **Kopia:** senha fora da linha de comando, TLS até o Traefik e senha própria para o repositório de backup.
- [ ] **Tradução completa e permissões por papel.**

### v3.0 — Produto Final (Multi-Nó)
- [ ] **Multi-Servidor:** gerenciar vários servidores a partir de um único VerticeLab (via Komodo Periphery).
- [ ] **Templates Multi-Container:** apps completos (App + Postgres + Redis) com 1 clique na Loja GitOps.
- [ ] **Activity Feed Unificado:** linha do tempo única de deploys, alertas, backups (Kopia) e atualizações (Renovate).
