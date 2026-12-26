# VerticeLab — checklist de abertura pública e melhorias

Data: 24/12/2026. Revisado em 25/12/2026. O repositório já é público.
Tese: **“Cosmos-like experience, GitOps-native underneath.”**
Experiência integrada de dashboard e loja, mas o repositório Git é a fonte da verdade.

## 1. Antes de abrir o repositório

### Segurança — bloqueante
- [x] Tirar o `komodo-mongo` da rede `proxy`; banco só na rede interna da stack.
- [x] Eliminar `latest` de cloudflared, Komodo e Kopia (versão exata). Traefik, Postgres e MongoDB seguem uma linha de versão.
- [x] Desligar o dashboard inseguro do Traefik (`insecure: true`).
- [x] Documentar por que o Kopia com `--insecure` só pode rodar atrás de autenticação forte (`SECURITY.md`).
- [ ] Exigir Cloudflare Access, ou autenticação equivalente, nas rotas administrativas: VerticeLab, Komodo, Traefik e Kopia.
- [x] Rodar varredura de segredos no histórico inteiro do Git (25/12/2026, gitleaks e TruffleHog, branches, tags e PRs: nenhum segredo).
- [ ] Confirmar que nenhum `.env`, token, domínio pessoal, IP interno ou dado do homelab real está versionado.
- [ ] Deixar claro também no README (hoje só no `SECURITY.md`) que acesso à UI equivale, na prática, a controle do host.
- [x] Criar `SECURITY.md` com canal privado para reportar vulnerabilidade.
- [ ] Ativar o relato privado de vulnerabilidades no GitHub, que o `SECURITY.md` indica e está desativado.

### Prova de que funciona — bloqueante
- [ ] Subir a infra completa numa máquina limpa, de preferência o Dell 5400, seguindo só o README.
- [x] Validar o deploy pelo Komodo 1.19.5 real: o assistente cadastra o servidor, e a Loja cadastra e instala cada app (25/12/2026, VM). `RunSync` não foi testado.
- [x] Publicar um app descartável pela Loja, do commit ao app aberto pelo IP (25/12/2026, VM).
- [ ] Repetir com domínio: a rota `<app>.dominio` responde, com túnel e com Let's Encrypt.
- [x] Remover esse app pelo painel e confirmar que sai do Git e do Komodo (25/12/2026, VM). Correções na limpeza da remoção estão em andamento.
- [ ] Testar reconstrução: apagar uma stack da máquina, sincronizar do Git e confirmar que ela volta.
- [ ] Testar backup e restauração de pelo menos um volume com o Kopia. Backup sem restore testado é esperança, não backup.
- [ ] Registrar tempo de instalação do zero e os pré-requisitos reais: Debian, domínio, Cloudflare Tunnel, GitHub e recursos mínimos.

### Produto e documentação
- [x] Escolher a licença antes do primeiro post: AGPL-3.0 (copyleft).
- [x] README em inglês, com arquitetura, instalação e prints do assistente.
- [ ] README mais curto na primeira tela, com um print do painel.
- [ ] Diagrama simples: Loja gera compose → commit no Git → Komodo aplica → Traefik publica `<app>.dominio` → Kopia protege os dados.
- [ ] Tabela honesta de comparação com Cosmos, CasaOS, Runtipi, Sencho, Dockhand/Arcane e Komodo puro.
- [ ] Seção “What VerticeLab is not”: não é Kubernetes, não é PaaS para publicar código, não substitui backup externo, não promete suporte 24/7.
- [ ] `CONTRIBUTING.md`: como rodar local, padrão de commit/PR, como propor app para a loja e como reportar bug.
- [ ] `CODE_OF_CONDUCT.md` simples.
- [ ] Templates de issue: bug, feature, novo app e dúvida de instalação.
- [ ] Roadmap público em três horizontes: agora, próximo, depois. Sem prometer data que não vai cumprir.
- [ ] Issues iniciais pequenas e bem descritas, com etiqueta `good first issue` só onde realmente for simples.
- [ ] Changelog com a primeira versão pública claramente marcada como alpha/protótipo validado, conforme o teste no Dell.

## 2. Melhorias de arquitetura

### Prioridade alta
1. **Contrato de stack versionado**
   - Definir um schema mínimo para cada app: nome, imagem, porta interna, volumes, variáveis, healthcheck, backup e exposição.
   - A Loja gera compose a partir desse contrato; o usuário pode editar o compose depois sem a UI sobrescrever tudo.

2. **Drift visível**
   - Mostrar quando o que roda difere do Git: stack alterada na mão, container parado, imagem divergente ou rota sem stack correspondente.
   - Botão “reconciliar” deve mostrar diff antes de aplicar. Nada de mágica silenciosa.

3. **Atualizações por PR**
   - Renovate abre PR de imagem; merge dispara deploy.
   - Para apps críticos, permitir janela de atualização e rollback pelo commit anterior.

4. **Segredos fora do Git, mas com caminho claro**
   - Começar com `.env` local e `.env.example`.
   - Depois avaliar SOPS/age ou OpenBao para quem quiser GitOps mais sério.
   - A UI nunca deve exibir segredo inteiro depois de salvo.

5. **Backup por app**
   - Cada stack declara volumes e bancos que entram no backup.
   - Mostrar último backup, último restore testado e destino.
   - Separar backup local de cópia fora da máquina.

6. **Healthchecks obrigatórios**
   - App sem healthcheck entra como “não verificado”.
   - Deploy só é sucesso quando o container está saudável ou quando o app declara que não tem healthcheck.

### Prioridade média
7. **Catálogo de apps curado, não infinito**
   - Começar com poucos apps bem testados: Immich, Nextcloud, Paperless, Jellyfin, Vaultwarden, Homepage e Uptime Kuma.
   - Cada app do catálogo precisa de compose testado, volumes, backup e notas de exposição.

8. **Multi-host sem complicar o começo**
   - Primeiro um host excelente.
   - Depois usar Komodo Periphery para Dell, IdeaPad e desktop, com stacks por host no repositório.

9. **Autenticação em camadas**
   - Cloudflare Access na borda para administração.
   - Autenticação própria do VerticeLab para uso local.
   - Futuro: OIDC para apps que suportam, sem tentar virar provedor de identidade completo no início.

10. **Observabilidade simples**
    - CPU, RAM, disco, temperatura, containers parados e último deploy.
    - Alertas só para o que exige ação: disco cheio, backup falhou, stack caiu, certificado/túnel quebrou.

11. **Modo somente leitura**
    - Permitir abrir o dashboard para ver estado sem poder deployar, apagar ou abrir terminal.
    - Terminal web deve ser recurso administrativo, desligável.

12. **Importação do homelab existente**
    - Ferramenta para ler compose existente e gerar stack no padrão VerticeLab.
    - Isso ajuda quem já tem Caronte bagunçado, começando por você.

### Evitar por enquanto
- Kubernetes.
- Loja com centenas de apps não testados.
- Provedor de identidade próprio completo.
- Cluster, alta disponibilidade e promessas enterprise.
- Reescrever tudo em Rust antes de provar o fluxo. A migração pode esperar o produto andar.

## 3. Post no Reddit

### Antes de postar
- [ ] Repositório público, README com screenshot e instalação testada.
- [ ] Pelo menos uma issue boa para contribuidor e uma discussão aberta para feedback.
- [ ] Ler as regras do subreddit escolhido, especialmente autopromoção.
- [ ] Preparar respostas honestas para: “por que não Cosmos?”, “por que não Sencho?”, “por que não só Komodo?”, “qual a licença?” e “isso roda em Raspberry Pi?”.

### Ângulo recomendado
Não vender como produto pronto. Postar como construção pública:

> I wanted a Cosmos/CasaOS-like homelab dashboard, but with Git as the source of truth. So I built VerticeLab: an app store generates Compose stacks, commits them to Git, Komodo deploys them, Traefik exposes `<app>.domain` behind a Cloudflare Tunnel, and Kopia handles backups. It is early and I am looking for criticism and contributors, especially around the Komodo sync flow and stack contract.

### O que pedir no post
- Crítica da arquitetura.
- Teste de instalação em hardware diferente.
- Apps que deveriam entrar no catálogo inicial.
- Colaboradores para documentação, catálogo e validação do Komodo.
- Comparações que você pode ter perdido.

### Depois do post
- [ ] Responder rápido e sem defensiva nas primeiras horas.
- [ ] Transformar críticas válidas em issues públicas.
- [ ] Agradecer quem testar e registrar hardware/resultado.
- [ ] Não prometer feature para ganhar upvote.
- [ ] Publicar um follow-up só quando houver progresso real: primeiro app publicado, restore testado ou primeira contribuição externa.

## 4. Ordem prática sugerida

1. Dell limpo + VerticeLab em paralelo ao Caronte.
2. Corrigir segurança bloqueante.
3. Provar um app descartável ponta a ponta.
4. Testar restore de um volume.
5. Licença, README em inglês, screenshot e diagrama.
6. Issues iniciais e roadmap.
7. Abrir o repositório.
8. Post no Reddit pedindo crítica e colaboradores.
9. Migrar serviços reais do Caronte um por vez, só depois da prova.

## 4. Front novo — estado após a branch `feat/front-casa-gitops` (24/12/2026)

> Para o Claude continuar: leia `docs/design/CLAUDE_THEME_GUIDE.md`, `docs/design/FRONT_API_INVENTORY.md` e o plano de implementação do front antes de mexer. Esta seção registra o que foi provado nesta branch e o que continua aberto. **Desde 25/12/2026, o Jeferson autorizou o merge dos PRs prontos sem perguntar. Não invente dado na tela. Sem termos de Kubernetes.**

### Implementado e provado nesta branch
- [x] Fase 0: inventário de APIs e telas em `docs/design/FRONT_API_INVENTORY.md` (rotas reais de `app/main.py`, funções de `app/static/index.html`, estado de `frontend/`).
- [x] Fundação Svelte em `frontend/` sem Tailwind via CDN: rotas Início/Apps/Loja/Alertas/Mais e detalhe de app em `#/app/<nome>`, navegação lateral no desktop e inferior no mobile.
- [x] Tela inicial Casa com AppCard, busca, cartões de saúde/armazenamento em linguagem simples e alertas acionáveis derivados de containers, rotas e disco reais.
- [x] Login pela API real (`/api/auth/me`, `/api/auth/login`); dados reais de containers, rotas, sistema, catálogo, Komodo, SMART e histórico onde a API entrega.
- [x] Motor de temas encapsulados: manifesto `theme.json`, validação contra lista permitida de tokens, recusa de JavaScript/valores inseguros, importar/exportar tema na interface (Mais → Temas prontos).
- [x] Temas dos prints prontos como pacotes em `themes/packages/`: `casa-escuro` (01), `gitops-escuro` (02), `operacao-escuro` (03), `claro-carro` (04), `aparencia-papel-de-parede` (05), `mobile-claro-carro` (06) e `mobile-gitops-claro` (07), cada um com `theme.json`, `tokens.css`, `preview.svg` e `README.md`.
- [x] Papel de parede trocável: presets genéricos em `themes/wallpapers/` e `frontend/public/wallpapers/` (carro/estrada/céu, nenhuma foto pessoal), upload local só no dispositivo, desfoque, escurecimento/clareamento e transparência dos cartões persistidos por dispositivo.
- [x] Correção do build preexistente: `@sveltejs/vite-plugin-svelte` alinhado à linha 3 (Svelte 4 + Vite 5); `npm test` e `npm run build` passam.
- [x] Front atual `app/static/index.html` preservado e acessível; nada foi apagado.

### Lacunas de API encontradas (não inventar dado para cobrir)
- [ ] (em andamento) Backup/Kopia: nenhuma API de último backup, próximo backup ou restore testado, nem por app. A tela mostra "não configurado".
- [x] Drift/commit/deploy/rollback por app: API e tela em Apps & GitOps (PRs 15, 17, 36 e 38).
- [ ] (em andamento) Alertas com idade/origem: nenhuma API; alertas atuais são derivados no front de containers/rotas/disco.
- [ ] Ícone e descrição curta por app instalado: `/api/containers` não entrega; catálogo entrega para a loja.
- [ ] Troca de senha obrigatória (`must_change_password`) ainda não tem tela no front novo.
- [x] Ações de container (start/stop/restart) no painel lateral do app (PR 44).

### Próximas fases (plano de implementação do front)
- [ ] Fase 3 — detalhe GitOps completo: versões, drift e linha do tempo prontos. Faltam a diferença entre versões na tela e o backup por app.
- [ ] Fase 4 — operação: dados do host prontos (PRs 28 e 35). Faltam alertas com idade e próxima ação, e backup/restore com confirmação.
- [x] Fase 5 — loja e instalação GitOps nesta interface, com revisão do compose antes de publicar, provada com app descartável na VM (PRs 18, 24, 31 e 43).
- [ ] Fase 6 — polimento e prova: contraste WCAG AA nos dois temas sobre papel de parede, teclado/foco, prints desktop/mobile claro/escuro para aprovação do Jeferson antes de merge.
- [x] Servir o front novo pelo FastAPI: raiz `/` entrega o Svelte compilado (build multi-estágio no `app/Dockerfile`, contexto na raiz do repo) e o front antigo segue acessível em `/legado`, sem apagar `app/static/index.html`. Lacunas do front novo em relação ao legado continuam listadas acima (troca de senha obrigatória, ações de container, abas Rede/Sistema/Backups do legado).
- [x] Fidelidade visual à tela Casa dos mockups (correção após print real em 24/12/2026): papel de parede padrão aplicado nos temas escuros (`noite-generica.svg`) e claro, cartões em vidro fosco, barra superior com busca/estado/ações, faixa de métricas (CPU, memória, temperatura com atenção textual a partir de 80 °C, armazenamento), apps como protagonistas em grade generosa com cartão de instalar, navegação lateral enxuta com ícones e cartão do usuário/host.
- [x] Alertas agrupados por estado/tipo: a tela inicial mostra um resumo acionável em uma linha e o contador da navegação conta grupos, não containers; a tela Alertas lista grupos com itens expansíveis.
- [x] Troca de tema aplica fundo, papel de parede, acento, véu e transparência juntos; migração de aparência (`vl-appearance-v2`) desfaz o papel de parede vazio salvo pela primeira versão. Tema Casa Escuro usa acento romã, como no mockup 01.
- [x] `GET /api/komodo/stacks` degrada com `available: false` e mensagem honesta quando o Komodo está sem credenciais ou inacessível, em vez de 503; o front só consulta o Komodo na tela Mais, não na carga da tela Casa. Deploy e status do Komodo seguem estritos.
- [ ] Prova visual final pelo Jeferson no ambiente real (desktop e mobile, claro e escuro) antes de considerar a Fase 6 concluída.

### Critérios de aceite para continuar
1. Usuário de CasaOS entende a tela inicial em poucos segundos.
2. Usuário técnico encontra commit, drift e rollback sem caçar menu — quando a API existir.
3. Alerta diz o que quebrou, desde quando e qual é a próxima ação.
4. Tema claro com papel de parede continua legível no desktop e no mobile.
5. Nenhum estado importante depende só de cor.
6. `npm test` e `npm run build` verdes em `frontend/` antes de qualquer PR.

### O que não fazer
- Sem commit direto na `main`: trabalho em branch e PR.
- Sem postar em lugar nenhum sem autorização nova.
- Sem inventar métrica, commit, backup, drift ou app para deixar a tela bonita.
- Sem termos de Kubernetes; o produto é Docker Compose, Komodo, Traefik e Git.
- Sem JavaScript arbitrário dentro de tema; tema é manifesto + tokens validados.
- Sem versionar foto pessoal como papel de parede; só imagem genérica permitida ou referência substituível.
- Sem reescrever backend em Rust nem trocar a arquitetura GitOps/Komodo/Traefik neste escopo.
