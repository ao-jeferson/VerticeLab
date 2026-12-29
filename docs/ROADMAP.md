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

O detalhe de cada item está na v4.0.0, no `CHANGELOG.md`. "Conferido" quer dizer testado em uma VM Debian com o Komodo real.

- [x] **Assistente só com IP:** domínio opcional, endereços para salvar, serviços verificados e Komodo pronto ao concluir. Conferido.
- [x] **Loja no painel novo:** sugestões, descrições, cerca de 140 apps com imagem e porta verificadas, e dados nas pastas certas. Conferido.
- [x] **Versões dos apps:** voltar, avançar ou aplicar pelo painel. Conferido.
- [x] **Remover app:** com os dados preservados por padrão. Conferido.
- [x] **Administração do servidor:** nome, fuso, atualizações, serviços, logs e espaço. Conferido, menos instalar atualizações, reiniciar e desligar.
- [x] **Sensores, discos e SMART:** falta conferir sensores e SMART em um servidor físico.
- [x] **Aparência:** contraste automático e papel de parede próprio. Conferido. (UI Kit removido em feature/organizar-modulos.)
- [x] **Painel inteiro no celular:** conferido no navegador; falta um aparelho real.
- [x] **Abrir e controlar apps:** iniciar, parar, reiniciar, uso, logs e terminal no painel lateral. Conferido.
- [x] **Busca com Ctrl+K** e atalhos externos. Conferido.
- [x] **Opções de instalação na Loja:** com as avançadas separadas e o endereço do app como link. Falta conferir na VM.
- [x] **Carregamento novo, favicon e ícones.** Falta conferir na VM e em um celular real.
- [x] **Loja revisada:** formulário e YAML em abas, validação antes de publicar, imagens conferidas no registro e volta ao mesmo ponto da lista. Falta conferir com o Komodo real.
- [x] **Gerenciador de arquivos:** navegar, editar, enviar, baixar, renomear e apagar, só para administradores. Conferida a edição; falta o envio.
- [x] **Histórico e alertas:** atividades gravadas, limites ajustáveis, silêncio por app e canal ntfy. Falta conferir na VM.
- [x] **Gráficos:** 24 horas e 7 dias, do servidor e por app. Falta conferir na VM.
- [x] **Mesma senha no VerticeLab, no Komodo e no Kopia.** Falta conferir em um painel em uso.
- [x] **Permissões:** toda rota exige login, e o usuário comum só acessa o que é liberado para ele. Conferido.
- [x] **Layout revisto tela a tela.** Falta conferir na VM.
- [x] **Catálogo de apps em repositório próprio**, atualizado todo dia e só consumido pelo VerticeLab. Falta conferir na VM.
- [x] **Grupos com rede compartilhada.** Conferido.
- [x] **Canais Telegram, MQTT e Push:** falta testar o envio real.

---

## Próximas Versões

### v4.0.0 — Versão estável (pré-lançamento em 26/12/2026)
- [x] **Widgets na tela inicial:** tempo e bloco de notas.
- [x] **Backup por app:** agenda e restauração. Conferido na VM, com o Komodo e o Kopia reais.
- [x] **Trocar a própria senha** pelo painel novo, e as funções que ainda só existem em `/legado`.
- [x] **Loja com domínio:** oferecer o Authelia só quando ele existir.
- [x] **Busca no celular:** botão no topo.
- [x] **Testes sem falhas intermitentes.**
- [ ] **Conferência final em uma VM:** atualização, backup e restauração passaram. Faltam a instalação limpa pelo `install.sh`, a tela do Calibre e os itens abertos da [lista](RELEASE.md#conferência-da-400).
- [x] **Domínio com HTTPS** marcado como experimental. Falta testar com um domínio real.
- [x] **Pré-lançamento** `v4.0.0` publicado no GitHub.
- [ ] **Versão estável:** terminar a [conferência](RELEASE.md#conferência-da-400). Se algo no código mudar até lá, ela sai como 4.0.1.

### Na `main`, depois do pré-lançamento
- [x] **Atualização dos apps:** aviso de versão nova, backup antes e volta automática se o app não subir. Conferida na VM, com o Komodo real.
- [x] **Testes automáticos dos fluxos** com Playwright, em `e2e/`. Usam Komodo, GitHub e Docker Hub simulados.
- [ ] **Arquivos docker-compose** anexados às releases: o fluxo do GitHub está pronto, falta rodar pela primeira vez.
- [x] **Loja só com apps verificados:** imagem confirmada e compose pronto. Falta conferir na VM.
- [x] **Assistente com a Cloudflare:** o túnel conecta ao salvar o token, e cada etapa tem Voltar. Falta testar com a Cloudflare real.
- [x] **Alertas excluíveis, itens por página e senha do banco** criada no formulário da Loja. Falta conferir na VM.
- [ ] **Endereço do app testado** antes de dar a instalação como pronta, e desinstalar pela Loja.
- [ ] **Várias lojas de apps:** ativar, desativar e excluir fontes, com instalação e exclusão em lote.
- [ ] **Versões detalhadas** no painel do app, com data, hora e origem.

### Depois da versão estável — Atualização, Gerenciamento & Imutabilidade (pedido em 25/12/2026)
- [ ] **Rotina de atualização do VerticeLab:** checar nova versão, mostrar o que muda, fazer backup do estado, recriar a UI, checar a saúde e permitir voltar à versão anterior.
- [ ] **Configuração em dois modos:** formulário e YAML do compose, com validação antes de aplicar.
- [ ] **Comparar versões da configuração:** nos apps, a diferença já aparece antes de aplicar; falta fazer o mesmo com as variáveis.
- [ ] **Backup em destino externo.**
- [ ] **Imagem no Docker Hub:** publicar a imagem do VerticeLab a cada versão (pedido em 26/12/2026).
- [ ] **Site do catálogo de apps:** ver e procurar os apps do [verticelab-catalogo](https://github.com/ao-jeferson/verticelab-catalogo) pelo navegador (pedido em 26/12/2026).

### Rede & Segurança
- [ ] **Segundo fator (TOTP) e login único (SSO):** o Komodo aceita OIDC; o Kopia não.
- [ ] **Tailscale:** instalar e conectar pelo painel, ainda a decidir.
- [ ] **Kopia:** TLS até o Traefik e senha própria para o repositório de backup.
- [ ] **Tradução completa e permissões por papel.**

### Produto Final (Multi-Nó)
- [ ] **Multi-Servidor:** gerenciar vários servidores a partir de um único VerticeLab (via Komodo Periphery).
- [ ] **Lojas adicionais em Configurações > Lojas:** desativar ou excluir cada uma, sem repetir apps entre elas e com a origem em cada card (pedido em 26/12/2026). Fontes, licenças e adaptações em [FONTES_DA_LOJA.md](FONTES_DA_LOJA.md).
- [ ] **Templates Multi-Container:** apps completos (App + Postgres + Redis) com 1 clique na Loja GitOps. Começar pelos 47 apps do catálogo que precisam de outro serviço.
- [ ] **Activity Feed Unificado:** linha do tempo única de deploys, alertas, backups (Kopia) e atualizações (Renovate).
