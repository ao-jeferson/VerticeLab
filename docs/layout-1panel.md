# Layout — referência 1Panel (fatia VL-108/VL-119/VL-120)

Referência vigente desde 2027-01-01: 1Panel para operação de servidor;
Átrio/CasaOS esquecidos como referência. O VerticeLab mantém o que o 1Panel
não tem: Home/widgets, SSO, IA do Hades, GitOps multi-host, mobile/PWA.

## Nesta fatia

- **Tema claro de primeira classe (VL-119):** tokens próprios de estado
  (verde/âmbar/vermelho/azul com contraste no claro), borda visível,
  superfície sólida, véu claro e seletor nativo herdando o esquema de cor.
- **Menu IA próprio (VL-120):** item IA na lateral e seção própria em
  Configurações (grupo IA), com estado do gateway, teste de conexão e
  apelidos rapido/geral/codigo. Sem a rota no backend, a tela diz isso —
  nunca fica em branco. i18n pt-BR/en/es.
- **Teto de radius 10px (VL-108):** tokens 6/8/10 (controle/card/modal),
  varredura dos radius fixos acima do teto e teste de regressão
  (`frontend/src/lib/layout-1panel.test.js`). Pílula só para ponto de estado.

## Fila seguinte (cards VL-121 a VL-128)

Websites, bancos gerenciados, abas onde couber, SSH do host, rede/firewall,
terminal unificado, cron jobs e toolbox — backend só Rust, Swagger bilíngue,
paridade antes de liberar rota, prova visual no painel real.

## Layout opcional "Módulos" (mantém o atual)

Pedido do dono em 2027-01-01: implementar o layout novo como **opcional**,
mantendo o atual. Em **Aparência > Layout do painel**:

- **Atual (padrão):** menu no topo e lateral completa, como hoje. Nada muda
  para quem não trocar.
- **Módulos:** opções principais no topo (Home, Visão Geral, Hosts, Apps,
  Loja, Arquivos, Sistema) com glyphicon à esquerda do rótulo; a barra
  lateral troca com o módulo aberto — clicou Hosts no topo, a lateral mostra
  as opções do host (visão do host, hosts ligados, contêineres, armazenamento,
  backups, deploys, logs, terminal SSH, rede e domínio). Apps mostra
  fixados/grupos, Loja mostra catálogo/stacks, Arquivos mostra lugares e
  compartilhar, Home mostra quadros/widgets e Sistema mostra
  servidor/IA/SSO/usuários/chaves/terminal/toolbox.

A escolha fica no navegador (`themeState.shell`, padrão `atual`, valor
estragado volta ao atual) e não muda nada para as outras contas. Regra pura
em `frontend/src/lib/shell-layout.js` com teste; itens com ícone em
`frontend/src/template/nav.js` (`MODULE_TABS`/`MODULE_SIDEBARS`). Vidro,
papel de parede, widgets/Home, modais sólidos, radius teto 10 e ícones reais
dos apps continuam valendo nos dois modos. i18n pt-BR/en/es nas chaves
`layout.*`. Prova visual final: painel real no Agamemnon após a release.

![Layout Módulos: topo principal e lateral do módulo Hosts](img/layout-modulos.png)
