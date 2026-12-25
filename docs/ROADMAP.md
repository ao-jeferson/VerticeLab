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

---

## Próximas Versões

### v2.8 — Operação & Controle
- **Ações de Container via API do Komodo:** Start, Stop, Restart e Update direto pelo menu `⋮` mantendo o GitOps sincronizado.
- **Terminal Web:** Console rápido por container/host integrado ao painel (inspirado no HexCasa).
- **Edição no File Manager:** Editar arquivos de configuração em `/srv/stacks` direto pelo navegador.

### v2.8.1 — Containers, Stacks & Notificações (pedido em 25/12/2026)
- **Stacks com rede compartilhada:** agrupar containers em Configurações cria uma stack (ex.: `arr`) com uma rede Docker própria; os containers da stack se comunicam pelo nome.
- **Canais de notificação:** Telegram (bot + chat), MQTT (broker, tópico) e Push (Web Push no navegador), com teste de envio por canal.

### v2.8.2 — Atualização, Gerenciamento & Imutabilidade (pedido em 25/12/2026)

- **Rotina de atualização do VerticeLab:** checar nova versão, mostrar o que muda, backup do estado, recriar a UI, checar saúde e permitir voltar à versão anterior.
- **Gerenciamento de containers criados pela loja:** na página de detalhes, atualizar, parar, pausar, reiniciar, desinstalar e demais ações úteis.
- **Configuração em dois modos:** formulário e YAML do compose, com validação antes de aplicar.
- **Grupos integrados (roadmap):** um grupo reúne apps (ex.: a stack arr) em uma rede compartilhada, com comunicação entre eles, sem deixar de ser um conjunto de apps individuais.
- **Imutabilidade:** cada mudança de configuração vira uma versão nova (YAML e variáveis versionados no Git), sem alterar o estado em execução. Permite comparar, aplicar e voltar a uma versão anterior.

### v2.9 — Hardware, Rede & Segurança (HexCasa + Cosmos)
- **Saúde de Discos (SMART):** Temperatura e status de HDs/NVMe/MergerFS no Monitoramento.
- **Middlewares Traefik (estilo Cosmos):** Ativar/desativar Rate Limit e GeoBlock por rota direto na interface.

### v3.0 — Produto Final (Multi-Nó)
- **Multi-Servidor:** Gerenciar `caronte` e novos servidores a partir de um único VerticeLab (via Komodo Periphery).
- **Templates Multi-Container:** Apps completos (App + Postgres + Redis) com 1 clique na Loja GitOps.
- **Activity Feed Unificado:** Linha do tempo única de deploys, alertas, backups (Kopia) e atualizações (Renovate).
