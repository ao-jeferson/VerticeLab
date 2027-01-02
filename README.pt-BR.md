<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/verticelab-logo-dark.svg">
    <img src="docs/brand/verticelab-logo-light.svg" alt="VerticeLab, um produto Hades Tech" width="440">
  </picture>
</p>

# VerticeLab

**Idioma:** [English](README.md) · Português (Brasil)

**Site do projeto:** https://www.hadestech.com.br/verticelab · produto open source da [HadesTech](https://www.hadestech.com.br)

**Versão atual:** [v4.23.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.23.0)

Plataforma de homelab inspirada na experiência do **Cosmos OS / HexCasa**, mas **100% orientada a GitOps**: cada app instalado vira um `docker-compose.yml` commitado no seu repositório Git, revisável, versionado e reconstruível quando você precisar.




As capturas da Visão Geral nova (computador e celular) acompanham as notas da v4.11.0; as capturas do assistente de primeiro uso abaixo estão em `docs/img/`. No painel real, host, sensor ou serviço que não existe fica vazio, sem valor de exemplo.

## O que ele faz

- **Visão Geral operacional por padrão:** hosts, contêineres, rede, alertas agrupados, implantações recentes e estado de backup numa tela escura e densa, com histórico 24h/7d/30d, temperatura, ventoinha, SMART e carga quando o host informa.
- **Loja GitOps:** instala apps gerando `docker-compose.yml` num repositório Git, com pré-visualização e confirmação antes de publicar, escolha de volumes, favoritos, stacks prontas e atualização de todos os apps com prévia.
- **Motor GitOps (Komodo):** único componente com acesso `rw` ao Docker socket; sincroniza o repositório e sobe/atualiza as stacks, em mais de um host.
- **Proxy, túnel e DNS (Traefik + `cloudflared` + Cloudflare):** roteamento automático via *labels* Docker para `*.seudominio.com`, com o registro DNS criado pelo painel quando é seguro.
- **Backup (Kopia):** backup criptografado e deduplicado, com UI web e, no painel, agenda, fila e restauração por app.
- **Alertas que chegam em você:** agrupados por assunto com contagem, histórico e canais de envio incluindo Telegram e web push, além de resumo semanal.
- **Importação de outro servidor:** lê os contêineres de outra máquina (por SSH, só leitura, ou da saída do `docker inspect`) e publica como apps.
- **Drift e diagnóstico:** quando um app rodando diverge do Git, o painel mostra o drift com ações; app que não responde mostra o porquê.
- **Arquivos, terminal e cuidado do host:** navegador de arquivos, terminal do host, uso de disco e SMART, candidatos a unir discos, portas em escuta, energia e limpeza de restos.
- **Início que você organiza:** widgets arrastáveis (tarefas do Vikunja, clima, relógio, contagem regressiva, RSS, Trello, Uptime Kuma, Minecraft, cotações), salvos por conta.
- **Contas e segurança:** login com segundo fator (TOTP), login único com Authelia tendo domínio, uma senha sincronizada com Komodo e Kopia, e gravação com confirmação e segredos mascarados no diff.
- **Atualização do painel com volta automática:** atualiza em Configurações > Servidor com progresso na tela e rollback automático em caso de falha; alterações pendentes do GitOps são salvas antes, nunca apagadas.
- **Atualizações (Renovate):** Pull Requests automáticos no GitHub para novas versões de imagens.
- **Conexões de IA:** testa conexões de provedores, lista modelos e acompanha o estado pelo painel.
- **Idiomas e celular:** português (Brasil), inglês e espanhol no painel, PWA instalável e app mobile em Flutter para alertas, contêineres, logs e Loja.
- **Backend em Rust, crescendo em paridade:** avaliação de alertas e leitura do host estão sendo portadas para Rust com testes de paridade por fixture contra o Python; o Python segue padrão até o laço em Rust estar provado ao vivo.

## Novidades na 4.23.0

Versão atual: [v4.23.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.23.0). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.23.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.23.0).

- **Painel traduzido por dentro (PT/EN/ES):** navegação do shell (topo, lateral, módulos e conta), busca Ctrl+K, notificações e banner de alertas, Visão Geral e Operação, detalhe do app, Configurações inteiras, Apps, Loja e Início, Arquivos, histórico, setup, aparência, recuperar senha/PWA e backup. Datas e horas seguem o idioma da conta. Textos crus vindos da API, do backend ou do catálogo continuam como vêm — a tradução cobre a interface, não o que cada serviço devolve.
- **Segundo fator com QR code:** o QR do endereço otpauth é gerado no próprio navegador (o segredo não sai do aparelho), com fundo branco e margem de leitura. Chave manual e link de configuração ficam recolhidos, fora da tela e de capturas.
- **Telegram e ntfy melhores:** Telegram com tópico, envio silencioso e erro legível; ntfy com prioridade, link e erro detalhado — nos backends Python e Rust, em paridade.
- **Conexões de IA na tela:** o menu IA lista as conexões configuradas, além do estado do gateway e do teste de conexão.

Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.

![Assistente de setup em português, v4.23.0](docs/img/setup-i18n-pt.png)

## Novidades na 4.22.0

Versão atual: [v4.22.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.22.0). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.22.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.22.0).

- **Layout opcional Módulos, mantendo o atual:** em Aparência > Layout do painel, escolha **Atual** (padrão, como hoje) ou **Módulos** — opções principais no topo (Home, Visão Geral, Hosts, Apps, Loja, Arquivos, Sistema) com glyphicon à esquerda do rótulo e a lateral trocando com o módulo aberto: clicou Hosts no topo, a lateral mostra as opções do host. A escolha fica neste navegador; nada muda para quem não trocar.
- **Tema claro de primeira classe:** tokens próprios de estado com contraste no claro, borda visível, superfície sólida, seletor nativo herdando o esquema de cor e teto de radius de 10px em todo o painel.
- **Menu IA próprio:** item IA na lateral e seção própria em Configurações, com estado do gateway do Hades, teste de conexão e apelidos rapido/geral/codigo.
- **Pin e grupos de apps:** fixe apps no topo e organize em grupos com nome e cor pelo menu do app, salvos na conta.
- **Logo VerticeLab:** V ciano e romã com nós nos vértices, "um produto Hades Tech", no painel, no login, no PWA e nos READMEs.

Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.

![Layout Módulos](docs/img/layout-modulos.png)

## Novidades na 4.21.0

Versão atual: [v4.21.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.21.0). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.21.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.21.0).

- **Login único (SSO) com Authelia, ponta a ponta:** Configurações > Segurança > Login único (SSO) mostra o estado (sem domínio, Authelia desligado, pronto, ligado), o próximo passo e o plano com segredos e hashes mascarados; aplicar pede confirmação e não liga o SSO sozinho.
- **Authelia pela Loja:** com domínio, nasce em `auth.<domínio>`, na rede `proxy`, monta a configuração gerada em `/etc/authelia` e cria o middleware `authelia@docker` que protege os apps. Sem domínio, nada é forçado.
- **Hash das contas:** cada conta ganha o hash no formato do Authelia no login local, na criação e na troca de senha; a senha em texto nunca é guardada. Pelo IP local, a senha local continua valendo sempre. Guia completo em `docs/sso-authelia.md`.

Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.

![Login único](docs/img/sso-authelia.png)

## Novidades na 4.20.0

Versão atual: [v4.20.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.20.0). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.20.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.20.0).

- **IA na instalação e no detalhe do app:** apps homologados com integração OpenAI-compatível ganham o bloco "Integração com IA" no formulário da Loja e na aba Configuração do app instalado (ligar/desligar, modelo rapido/geral/codigo, endereço do ai-gateway e chave como segredo no Komodo). O metadado fica no catálogo (campo `ai`) e o estado salvo nas etiquetas do compose publicado.
- **Banco obrigatório do Nextcloud e do Paperless-ngx:** o catálogo marca `defaults.with_postgres`/`with_redis`; a instalação inclui PostgreSQL (e Redis no Paperless) na rede interna, com healthcheck, `depends_on` saudável e as variáveis do banco já apontando para o serviço. Variável de banco em localhost passa a ser recusada.

Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.

## Novidades na 4.19.0

Versão atual: [v4.19.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.19.0). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.19.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.19.0).

- **Menu de contexto próprio:** o botão direito em todo o painel abre o menu do VerticeLab, nunca o do sistema operacional, com opções coerentes com onde o clique caiu — campo editável (recortar, copiar, colar, selecionar tudo), link (abrir, nova aba, copiar endereço), imagem (abrir, copiar endereço, salvar), texto selecionado (copiar), terminal (copiar/colar) e página (voltar, avançar, recarregar, copiar endereço, buscar no painel e aparência). Menus específicos existentes (app no Início, widget) continuam vencendo. Teclado, vidro do tema, animação discreta com `prefers-reduced-motion`, pt-BR/en/es.

Atualize em Configurações > Servidor e baixe a nova versão no Agamemnon.

![Menu de contexto](docs/img/menu-contexto.png)

## Novidades na 4.18.0

Versão atual: [v4.18.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.18.0). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.18.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.18.0).

- **Home v4, separada da Visão Geral:** quadros Casa, Mídia, Monitoramento e Jogos (crie os seus), apps e widgets lado a lado em grade redimensionável, arrastar/redimensionar/pastas mantidos, estado no tile, layout mobile próprio com Home na primeira aba e busca universal (Ctrl+K) alcançando quadros e integrações.
- **Integrações, uma vez para muitos widgets:** Jellyfin, Sonarr, Radarr, qBittorrent, Home Assistant, Pi-hole/AdGuard, Uptime Kuma, Immich e Calendário/RSS. Login separado do widget, segredo só no servidor e nunca devolvido, parâmetros por integração e teste antes de salvar. Apps instalados são descobertos e sugeridos para integrar.
- Vidro/transparência e animações discretas seguem sua configuração no desktop e no celular (`prefers-reduced-motion` respeitado). Backend novo em Rust (`/api/home-integrations*`), Swagger bilíngue.

Atualize em Configurações > Servidor e baixe a nova versão no host principal (Agamemnon). Capturas com dados simulados limpos sobre a tela real.

![Home v4 desktop](docs/img/home-v4-desktop.png)
![Home v4 integrações](docs/img/home-v4-integracoes.png)
![Home v4 mobile](docs/img/home-v4-mobile.png)

## Novidades na 4.17.0

Versão atual: [v4.17.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.17.0). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.17.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.17.0).

- **Host remoto pela tailnet:** cadastre outro host (exemplo: Orfeu junto do Agamemnon) só com nome e endereço da tailnet. **Configurações > Hosts e terminal** mostra estado, apps, contêineres, CPU/RAM e versão e saúde do agente Komodo Periphery; leitura ausente fica vazia. A passkey do agente fica no host remoto, e a porta dele escuta só no IP da tailnet (`infra/periphery/`).
- **Atualização do agente com volta automática:** senha do painel e comando SSH fixo pela tailnet; só o contêiner do Periphery é recriado, a saúde é conferida naquele host e ele volta sozinho se não responder. O resultado fica registrado junto do host.
- **Quantidade de hosts versionada (GitOps):** `verticelab/hosts.json` no repositório de apps registra quantos hosts existem, a identidade não secreta deles, plano e limites — sem segredos, com prévia do diff antes de aplicar.
- **Licença de hosts:** gratuito até 3 hosts (contando o principal), pago acima com limite configurável (vazio é sem limite). Quem já está acima do limite continua usando tudo; só cadastro novo fica bloqueado.
- **Menus agrupados:** hosts, terminal SSH e rede/domínio ficam perto no menu lateral, nas Configurações e no Mais do celular v3 (layout aprovado preservado), com animações discretas que respeitam `prefers-reduced-motion` e vidro obedecendo à transparência configurada.

Guia: [docs/HOSTS.md](docs/HOSTS.md). Atualize em Configurações > Servidor e baixe a nova versão no host principal. As capturas abaixo usam dados simulados limpos sobre a tela real; a prova ao vivo ainda pede o agente rodando no host remoto.

![Hosts e licença no computador](docs/img/hosts-licenca-desktop.png)
![Hosts e licença no celular](docs/img/hosts-licenca-mobile.png)

## Novidades na 4.16.0

Versão atual: [v4.16.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.16.0). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.16.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.16.0).

- **Mobile v3:** telas próprias compactas no celular — Visão com resumo, favoritos editáveis e maior consumo; Apps em lista densa agrupada (grade compacta alternável, salva); Loja com catálogo cedo, busca, chips de categoria e grade; Operação com detalhe do host; Mais agrupado. Navegação inferior compacta com safe-area, tema escuro sólido, romã só em ação/seleção e verde só operacional.
- **Português (Brasil) é o idioma padrão** da interface, com strings do mobile em chaves pt-BR/en/es e teste de regressão.

![Mobile v3 — Visão](docs/img/mobile-v3-visao.png)
![Mobile v3 — Apps](docs/img/mobile-v3-apps.png)
![Mobile v3 — Loja](docs/img/mobile-v3-loja.png)

## Novidades na 4.15.1

Versão atual: [v4.15.1](https://github.com/verticelab/VerticeLab/releases/tag/v4.15.1). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.15.1](https://github.com/verticelab/VerticeLab/releases/tag/v4.15.1).

- **Transparência/vidro obedecendo à sua escolha [C14]:** o shell opaco cobria o papel de parede, então painel translúcido ficava sobre fundo sólido da mesma cor e o vidro não aparecia. Agora o shell é transparente, o desfoque vale para o papel de parede e o slider de Transparência anda no sentido certo (5–65%, padrão operacional quase sólido).
- **Containers acessórios fora da lista principal [C15]:** banco/cache/fila de outro app (Postgres e companhia) não é mais app principal. A classificação é por evidência e nunca esconde quem tem domínio próprio; o chip "Acessórios (N)" revela, com selo "Acessório de X". Diagnóstico e alertas intactos.
- **Esconder containers manualmente [C16]:** esconder/mostrar em cada card de Apps e em cada linha de containers da Operação, persistido, com chip "Escondidos (N)", desfazer imediato e busca revelando.
- **Collapse e expandir nas listas longas de todo o sistema [C17]:** containers por host na Operação, grupo Sem grupo em Apps, GitOps, catálogo da Loja, Arquivos, Visão Geral, listas de Configurações, Histórico e categorias de notificações — contador visível recolhida, estado lembrado, busca reabre e alerta força aberta.

Atualize pela tela Configurações > Servidor, como nas versões anteriores. Confira o vidro e os chips de acessórios/escondidos no painel real depois de atualizar.

## Novidades na 4.15.0

Versão atual: [v4.15.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.15.0). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.15.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.15.0).

- **Explorador de arquivos completo [C8]:** todas as unidades reais com capacidade e uso, renomear com confirmação, detalhes ricos com SHA-256 sob demanda, volumes e mounts do Docker só para administrador, **Samba** gerenciado só na rede local e **disco WebDAV** autenticado e revogável na URL do domínio.
- **Configurações do app instalado (PWA) [C6]:** estado de instalação, verificar atualização, limpar cache sem apagar dados do servidor e como abrir container/app — automático, painel, nova aba, navegador do sistema ou perguntar.
- **Apps, Loja, Arquivos e Operação visíveis de novo [C13]** na navegação do desktop, com cards completos.
- **O que este app faz [C10]** no topo do detalhe — manual, catálogo ou rótulos da imagem, sem inventar — e ícones nos contêineres.
- **Collapse e expandir [C12]** nas seções longas, lembrado por aparelho; alerta ativo e ação crítica continuam abertos.
- **Limpar o log apresentado [C5]**, **diagnóstico com evidência e ações por risco [C7]**, **banner de alerta que some em 10 segundos [C9]** e **portas identificadas em lista [C11]**, sem dono inventado.

Atualize pela tela Configurações > Servidor, como nas versões anteriores. Samba e WebDAV pedem conferência na sua rede; o Samba fica só na rede local.

## Novidades na 4.14.0

Versão atual: [v4.14.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.14.0). As notas completas estão no [CHANGELOG](CHANGELOG.md) e na [release v4.14.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.14.0).

- **Copiar log no detalhe do container:** botão **Copiar log** junto da área de log, no detalhe e na janela expandida, copiando no gesto do clique com retorno “Copiado” e plano B quando o navegador não oferece a área de transferência. Antes o botão buscava o log antes de copiar e o navegador — principalmente no celular — bloqueava a cópia sem avisar.
- **Notificações agrupadas, com detalhe e atalho:** repetição do mesmo assunto vira um grupo só com contagem ×N, primeira e última ocorrência, em seções por categoria. Expandir mostra o estado atual do app, usuário e IP de origem. O atalho leva direto a onde resolve: app parado abre o detalhe na aba de log, login falhado abre Usuários, publicar abre o GitOps do app. Marcar, excluir e silenciar valem pelo grupo inteiro.
- **Apps em cards estilo Átrio:** grade de cards limpos como padrão, também no celular — ícone protagonista, nome inteiro, estado e domínio sem reticências. Alternância **Cards/Lista** lembrada, e os controles de grupo e ordem só aparecem no modo **Organizar**, sem poluir a tela normal.
- **PWA instalável pelo navegador:** o painel agora instala como app — manifest e ícones completos, service worker com o shell abrindo offline sem fingir dado fresco da API, área segura respeitada na navegação inferior e convite discreto de instalação que some depois de instalada. Atualização nova avisa em vez de prender em versão velha.

Como instalar como app:

- **Android (Chrome/Edge):** abra o painel, toque no convite **Instalar app** quando aparecer, ou no menu ⋮ do navegador escolha **Instalar aplicativo** / **Adicionar à tela inicial**.
- **iPhone/iPad (Safari):** abra o painel, toque em **Compartilhar** e depois em **Adicionar à Tela de Início**.

Atualize pela tela Configurações > Servidor, como nas versões anteriores. Nenhuma mudança de configuração ou de dados.

## Novidades na 4.11.0

As notas completas estão no [CHANGELOG](CHANGELOG.md).

- **Visão Geral operacional por padrão:** layout escuro e denso com abas no topo, banner de alertas, barra lateral, cartões de host, atividade de rede, contêineres por host, implantações recentes e estado de backup.
- **Dado real ou vazio honesto:** host, sensor, SMART, VM, implantação ou agenda de backup que não existe fica vazio, sem valor de exemplo.
- **Nada removido:** Apps, Loja, Operação, Mais e o Início antigo de apps e widgets continuam acessíveis.

Limite conhecido: confira o layout novo no computador e no celular depois de atualizar; serviço sem fonte de dados no painel continua vazio.

## Novidades na 4.10.0

As notas completas estão no [CHANGELOG](CHANGELOG.md) e na release no GitHub.

- **Login único (com domínio):** o painel e os apps publicados podem pedir o login do Authelia. Sem domínio nada muda e segue a senha local.
- **Senha do Authelia:** o hash no formato do Authelia é gravado ao trocar a senha e no primeiro login depois desta versão.
- **Configuração do Authelia:** o painel gera a configuração e o arquivo de usuários; os segredos são criados uma vez no `infra/.env`.
- **Gravação com confirmação:** o plano mostra o diff com os segredos escondidos. A gravação só roda se o servidor habilitar e você confirmar. Vem desligada por padrão.

Atualize em Configurações > Servidor. Limite conhecido: ainda não testado com um Authelia real, Traefik ou domínio. O painel e o Authelia ainda pedem duas senhas.

## Novidades na 4.9.0

As notas completas estão no [CHANGELOG](CHANGELOG.md) e na release no GitHub.

- **Configurações do Servidor:** energia e atualização do VerticeLab em blocos com título, no mesmo padrão das outras seções.
- **Início:** os atalhos passam a ser entregues pelo backend em Rust.
- **Barra lateral:** a versão não mostra mais um valor antigo quando o host não responde.
- **Apps:** o diagnóstico de app volta a funcionar.
- **Widgets:** endereços informados passam por uma busca segura antes do uso.

Atualize em Configurações > Servidor. Nada muda nos apps nem nos dados. Limite conhecido: ainda não foi conferida de ponta a ponta numa VM.

## Novidades na 4.8.0

As notas completas estão no [CHANGELOG](CHANGELOG.md) e na seção **Notas de versão** de Configurações > Servidor.

- **Início:** widget de tarefas de um projeto do Vikunja; altura do widget salva por conta; toque longo para mover, lixeira e menu do botão direito.
- **Loja:** detalhes e instalação em uma página só; ícones nas stacks; a estrela fica dentro do cartão.
- **Apps:** seção de drift no painel do app, com três ações; ícones quadrados e maiores, com opção Discreto; ordenação clicável na tabela de pastas.
- **Configurações:** menu agrupado por tema; seção de credenciais; ferramentas integradas opcionais; visão geral com o layout do print.
- **Login:** pgAdmin com o e-mail do VerticeLab; Vikunja com conta pela API; o Authelia não bloqueia mais a instalação.

Limites conhecidos na 4.8.0: a versão ainda não foi conferida numa VM, e o Vikunja e as cotações foram testados só com APIs simuladas.

## Novidades na 4.7.1

As notas completas estão no [CHANGELOG](CHANGELOG.md) e na seção **Notas de versão** de Configurações > Servidor.

- **A atualização do painel não trava mais a tela:** ao confirmar, a tela mostra o progresso e só libera quando o painel novo responde. Se a troca falhar, mostra o erro e volta sozinha.
- **Alterações pendentes do GitOps não bloqueiam a atualização:** o atualizador salva antes de avançar. A cópia do diff fica em `gitops-pendente/` no volume de dados, e o commit vai para uma branch local `feature/salvar-gitops-<data>`, sem envio. Nada é apagado.

Limites conhecidos na 4.7.1: a versão ainda não foi conferida numa VM.

## Novidades na 4.7.0

Candidata 4.7.0-rc.1. As notas completas estão no [CHANGELOG](CHANGELOG.md) e na seção **Notas de versão** de Configurações > Servidor.

- **Início que você organiza:** arraste os widgets com o botão Arrastar e escolha se cada um ocupa a linha inteira ou uma coluna. A ordem e a largura ficam salvas na conta.
- **Widgets novos:** relógio, contagem regressiva, feed RSS, cartões de uma lista do Trello, status do Uptime Kuma e servidor Minecraft.
- **Loja:** escolha dos volumes de instalação e de dados, socket do Docker quando o app pedir, favoritos, instalação de stacks integradas de uma vez e atualização de todos os apps com prévia.
- **Idiomas:** português (Brasil), inglês e espanhol. Contas novas começam em inglês.
- **Conexões com provedores de IA:** teste, lista de modelos e estado de cada conexão.
- **Diagnóstico:** um app que não responde mostra o motivo.

Limites conhecidos na 4.7.0-rc.1: a candidata ainda não foi conferida numa VM, e o widget da última versão do GitHub não entrou.

## Fluxo de uma mudança

```mermaid
flowchart LR
    A[Instala ou edita uma stack] --> B[Gera docker-compose.yml]
    B --> C[Commit no repositório Git]
    C --> D[Komodo sincroniza e aplica a stack]
    D --> E[Traefik publica o app em nome.seudominio.com]
    D --> F[Kopia protege os dados]
```

## Comparação com projetos parecidos

| Projeto | O que é | Como o VerticeLab se diferencia |
| Komodo (sozinho) | Motor GitOps e gerenciador de deploys Docker | O VerticeLab usa o Komodo como motor e acrescenta a loja, o assistente e o painel |
| Cosmos, CasaOS, Runtipi | Painéis que instalam e gerenciam apps para homelab | O VerticeLab guarda a configuração no Git, então cada mudança pode ser revisada, revertida ou recriada |
| Sencho, Dockhand, Arcane | Painéis de gerenciamento Docker | O VerticeLab foca no fluxo GitOps, com backup por app e volta de atualização |

Cada projeto atende a uma necessidade diferente. Escolha o que tem os compromissos que você precisa.

## Estrutura do Projeto
```text
VerticeLab/
├── app/                   # Backend FastAPI, assistente de primeiro uso e sync de senhas
├── backend-rs/            # Backend em Rust (em desenvolvimento)
├── frontend/              # Painel Svelte (template, loja GitOps e assistente)
├── mobile/                # App Android (Flutter), que usa a mesma API do painel
├── infra/                 # Stack base: Traefik, cloudflared, Komodo, Kopia, Postgres e UI
├── themes/                # Temas e papéis de parede do painel
├── docs/                  # Documentação técnica, arquitetura e roadmap
├── e2e/                   # Testes de ponta a ponta com Playwright
├── tests/                 # Testes automatizados do backend
├── scripts/               # Scripts de apoio, como o empacotamento de releases
└── install.sh             # Bootstrap para Debian
```

## Requisitos
- Debian 13 (trixie) ou Debian minimal, com acesso à internet.
- Acesso root (`sudo`).
- Na rede local, a porta `8000` da máquina precisa estar acessível a partir do seu computador, para abrir o assistente.
- Opcional, para acesso externo: um domínio no Cloudflare e um token de *Cloudflare Tunnel*.

## Instalação

Na máquina nova, instale o `git` e clone o repositório:

```bash
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/<seu-usuario>/VerticeLab.git
cd VerticeLab
sudo bash install.sh
```

O `install.sh`:
1. Instala as dependências do host (`curl`, `ufw`, `fail2ban`, `openssl`) e o Docker Engine, se ainda não existir.
2. Cria a rede `proxy` e as pastas `/srv/stacks` e `/srv/backups`.
3. Gera `infra/.env` com segredos aleatórios (`openssl rand`) e permissão `600`. Domínio e token do túnel **não** são pedidos aqui.
4. Sobe só a base: o banco Postgres e o painel VerticeLab, na porta `8000`.

Ao final, o script mostra a mensagem `Base instalada`.

> O `install.sh` não abre portas no firewall. O `ufw` é instalado, mas não é habilitado automaticamente.

## Primeiro uso (assistente)

Abra `http://IP-DA-VM:8000` no navegador.

O assistente abre automaticamente, em cinco etapas. Não é preciso fazer login antes.

### 1. Administrador
Escolha o usuário e a senha do administrador do painel. A senha precisa de pelo menos 3 caracteres; use uma longa, porque o acesso ao painel equivale a controle do host.

![Etapa do administrador](docs/img/assistente-2-senha.png)

### 2. Acesso
O domínio é opcional:
- **Em branco:** o acesso é pelo IP do servidor. O painel abre na porta `8000`, o Komodo na `9120`, e cada app publicado recebe uma porta própria. O Kopia sobe, mas não abre pelo IP (veja o [SECURITY.md](SECURITY.md)). O tráfego é HTTP, então use na rede local ou por VPN.
- **Com domínio e Cloudflare Tunnel:** cole o token do túnel ou o comando inteiro do Docker que a Cloudflare mostra. Ao salvar, o servidor conecta e o assistente mostra o estado da conexão. Na Cloudflare, publique `vertice`, `komodo` e `kopia` do seu domínio com o serviço `http://verticelab-traefik:80`. Sem o token, o `cloudflared` não sobe e só o painel abre, na rede local.
- **Com domínio e acesso direto:** as portas `80` e `443` precisam chegar ao servidor. O HTTPS é automático.

![Etapa de acesso](docs/img/assistente-3-dominio.png)

### 3. Repositório
Informe a URL HTTPS do repositório Git que vai guardar as stacks publicadas, a branch (padrão `main`) e um e-mail opcional para os commits.

![Etapa de repositório](docs/img/assistente-4-repositorio.png)

### 4. Token
Token do GitHub para o VerticeLab fazer `push` no repositório. Pode ser deixado em branco e informado depois. O assistente consulta o repositório e avisa se o token for recusado.

![Etapa de token](docs/img/assistente-5-token.png)

### 5. Concluir
Revise o resumo e clique em **Concluir configuração**. Ao concluir, o assistente grava a configuração no `infra/.env`, sobe os serviços e reinicia o painel:
- **Kopia** sempre;
- **Traefik** somente se houver domínio;
- **Komodo** (MongoDB, core e periphery) sempre;
- **cloudflared** somente se houver token do túnel.

![Etapa de conclusão](docs/img/assistente-6-concluir.png)

No fim, o assistente mostra os endereços de acesso local e público, para copiar ou baixar em `.txt`. Com domínio, o painel abre em `https://vertice.seudominio.com` assim que o endereço responder, sempre na tela de login. O acesso pelo IP continua na rede local.

Para corrigir uma etapa anterior, use **Voltar** ou clique no nome dela.

Se você sair no meio, entre com o administrador criado na etapa 1 para continuar. Perdeu a senha antes de concluir? Recomece pelo servidor:

```bash
docker exec verticelab-ui python -c "import auth; auth.reset_store()" && docker restart verticelab-ui
```

## Credenciais e sincronização

Os segredos ficam em `infra/.env`, com permissão `600`. Esse arquivo é a fonte única das senhas das dependências:

| Chave | Uso |
| `VERTICELAB_PG_PASSWORD` | Banco Postgres do painel |
| `KOMODO_PASSKEY`, `KOMODO_INIT_ADMIN_PASSWORD` | Komodo (só a primeira subida, antes da sincronização) |
| `KOMODO_API_KEY`, `KOMODO_API_SECRET` | API key criada pelo VerticeLab no Komodo |

**Uma senha para os três painéis.** O Komodo e o Kopia usam a senha do administrador principal do VerticeLab, que é o criado no assistente, com o usuário `admin` em cada um. A senha é aplicada quando você a digita no VerticeLab:
- ao entrar no painel, inclusive no primeiro login depois do assistente;
- ao trocar a senha em Configurações → Geral;
- ao recuperar a senha com o código.

Se um dos dois estiver fora do ar, o aviso aparece nos registros e o próximo login tenta de novo. Uma senha trocada direto no Komodo volta a ser a do VerticeLab no próximo login. As outras contas do VerticeLab não alteram o Komodo nem o Kopia.

A senha não é gravada em texto. O Kopia lê usuário e hash (bcrypt) de `infra/kopia/htpasswd`, que o painel cria. Quando a senha muda, o container do Kopia é recriado.

> Ao atualizar uma instalação anterior, saia e entre de novo no painel com o administrador principal. Se já usa o Kopia com um repositório conectado, siga antes [estes passos](docs/GUIA_PRODUCAO.md#kopia-instalações-anteriores).

## Atualização

Veja [Atualizar o VerticeLab](docs/GUIA_PRODUCAO.md#7-atualizar-o-verticelab), no guia de produção.

## Solução de problemas

- **Painel não abre na porta 8000:** confira `docker ps` e `docker logs verticelab-ui`.
- **Erro "Infra não encontrada: rode o install.sh" ao concluir:** o `infra/.env` ou o `docker-compose.yml` não estão no caminho esperado. Rode `sudo bash install.sh` de novo.
- **Erro "Falha ao subir as dependências" ao concluir:** veja `docker logs verticelab-ui`, que mostra a saída do `docker compose`. Falta de acesso à internet para baixar imagens é uma causa comum.
- **Komodo ou Kopia não aceita a senha do VerticeLab:** saia e entre de novo no painel com o administrador principal e procure por `[senha]` em `docker logs verticelab-ui`. Se nem a API key nem as senhas conhecidas entrarem no Komodo, troque a senha do `admin` nele.

## Documentação
- [Referência da API (português)](docs/API.pt-BR.md) — Swagger interativo em `/api/docs` no seu painel, só para administrador
- [Arquitetura](docs/ARQUITETURA.md)
- [Guia de produção](docs/GUIA_PRODUCAO.md)
- [Roadmap](docs/ROADMAP.md)
- [Versionamento](docs/VERSIONAMENTO.md)
- [Quadro de trabalho](docs/QUADRO.md)
- [Testes de ponta a ponta](e2e/README.md)

## Licença
[MIT](LICENSE). Você pode usar, copiar, modificar e vender o VerticeLab, inclusive em produtos fechados, desde que mantenha o aviso de copyright e a licença.
