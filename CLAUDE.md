# VerticeLab — regras para agentes de código

## Backend só Rust [R12] (decisão do dono, 2026-12-31)
Toda a stack de backend do VerticeLab é **só Rust**. Backend novo nasce
em Rust (`backend-rs/`), sem exceção: nenhuma rota nova e nenhuma
família nova de rotas em Python.

- O Python (`app/`) é só legado em extinção: existe apenas para atender
  as rotas que ainda não migraram, e sai rota a rota, com paridade
  provada (harness de paridade HTTP e/ou fixtures geradas pelo Python)
  antes de o Rust passar a responder por aquela rota.
- Em Python só entra correção mínima do legado ainda vivo ou o apoio
  necessário à paridade da migração; funcionalidade nova, rota nova e
  família nova vão para o Rust.
- Scripts de CI, paridade e geração de fixtures não são backend do
  produto; a regra vale para o backend que atende o painel.
- O fim da migração inclui, antes de o Rust virar o padrão: prova da
  atualização automática e da volta automática (rollback) no caminho
  real de deploy, com health conferido. Só depois dessa prova o Rust
  vira o backend padrão e o `app/` é removido.

## Redesenho de navegação é o padrão (decisão do dono, 2027-01-02)

Fatia 1 aprovada pelo olho (mockup em `verticelab-redesenho-2027-01-02`):
shell `redesenho` é o padrão — navegação única com 5 lugares (Início, Apps,
Loja, Arquivos, Sistema), sem menu no topo duplicando a lateral, hash real
por tela (`#/inicio`, `#/apps/conteineres`, `#/sistema/hosts`, `#/alertas`),
IA/Backups/Rede só como aba do Sistema, Deploys/Ajuda/Versões mortos como
destino, contador de alerta só no sino, contagem de apps derivada de uma
lista só, Sair visível no menu da conta, vidro só no Início/overlay e
radius ≤ 10. Os shells `atual` e `modulos` ficam em Aparência como reserva.
O mapa lugar/aba/hash mora em `frontend/src/lib/redesenho-nav.js` (testado).
As regras abaixo valem para os modos de reserva e para o conteúdo reusado;
onde conflitarem com o redesenho, o redesenho manda.

## Layout operacional é o padrão (decisão do dono, 2026-12-30)
A tela inicial padrão é a **Visão Geral operacional densa** aprovada pelo
dono em 2026-12-30. Ela substitui, onde houver conflito, a regra anterior
de home com grade de apps, widgets protagonistas e vidro fosco sobre
wallpaper. Antes de implementar ou alterar qualquer tela, leia:
- `docs/layout-operacional-2026-12-30.md` (padrão vigente)
- `docs/template-implementacao-ui.md` (preencha antes de codar)
- Os documentos de UX de 2026-12-29 continuam valendo como diagnóstico,
  mas não mandam mais no padrão visual inicial.

Estrutura que não se negocia:
1. Desktop: topo em largura total com logo, selo HOMELAB, abas Visão
   Geral, Hosts, Contêineres, Armazenamento, Backups, Deploys, Logs e
   Configurações; busca com ⌘K/Ctrl+K; sino com contador; estado geral;
   data/hora; avatar. Abaixo, banner de alertas ativos quando houver.
   Depois, barra lateral Principal/Sistema com contadores e cartão do
   host, e conteúdo rolável.
2. Centro da Visão Geral: seletor 24h/7d/30d, última atualização,
   Adicionar host para administrador, cartões de host com CPU, RAM,
   disco, gráficos, temperatura, ventoinha, SMART, carga e
   VMs/CTs/vCPU quando houver fonte; atividade de rede; contêineres
   por host. Coluna direita: Alertas, Implantações recentes e
   Backup e restauração.
3. Tema padrão escuro, denso e sólido: fundo quase preto azulado,
   painéis sólidos, bordas finas, texto secundário discreto, vermelho
   de romã como destaque e verde só para operacional/sucesso. Âmbar e
   vermelho são alerta. Não voltar ao vidro fosco como padrão.
4. **Dado real ou vazio honesto.** Nome, IP, percentual, gráfico,
   temperatura, ventoinha, SMART, VM, deploy e backup só aparecem se
   vierem de API real do painel. Serviço ausente, sensor ausente ou
   histórico curto aparece como vazio/sem leitura, nunca com número de
   exemplo, nome do mockup ou sucesso presumido. Commit no Git não é
   deploy bem-sucedido.
5. Apps, Loja, Arquivos e Operação ficam visíveis na barra lateral do
   computador, e Apps e Loja também nas abas do topo (decisão do dono
   em 2026-12-30, [C13]: escondidos no menu do avatar, pareciam ter
   sumido). A rota `apps` no computador é a grade completa de cards. O Início antigo de apps e widgets fica em **Início e
   widgets** (`inicio-apps`), alcançável pelo menu do avatar, pela
   busca geral e por Mais. Não apagar função para caber no layout novo.
6. Celular: mesma Visão Geral primeiro, empilhada, com banner de
   alertas, busca, sino e abas inferiores Visão Geral, Apps, Loja,
   Operação e Mais. Alvos de toque de pelo menos 44 px.
7. Um assunto, um lugar continua valendo fora da Visão Geral: alerta
   ativo mora no banner e no resumo da Visão Geral; detalhe e ação
   ficam na tela dona do assunto. Lista longa tem busca. Ação perigosa
   separada, rotulada e com confirmação. Nome de app nunca truncado
   sem acesso ao nome inteiro.
8. Estado vazio, carregando e indisponível é discreto e explicado.
   Ignorar alerta no banner é só da sessão; não apaga o alerta.

## Prova visual é o portão de aceite
Build verde e teste passando provam que o código roda, não que a tela
parece com o aprovado. Todo PR de UI anexa captura mobile e desktop com
dados reais e volumosos, comparação item a item com o mockup aprovado e
as diferenças restantes nomeadas. Sem captura, não chame de pronto.
A aprovação final é do dono, no ambiente real dele.

## Fluxo de trabalho
- Implemente em branch e abra PR. Com CI verde e o critério conferido, o merge
  está autorizado sem consultar o dono (decisão dele em 2026-12-30).
- Workflows do GitHub Actions podem ser editados sem consultar o dono
  (decisão dele em 2026-12-30, para todos os projetos).
- Release, tag e publicação estão liberadas sem consultar o dono quando
  houver implementação relevante (decisão dele em 2026-12-30, para todos
  os projetos): gerar e publicar a release faz parte da entrega.
- Todo PR aberto ganha link no card correspondente do Trello e o card
  ganha o link do PR, com o código do card (ex.: [A18]) no título ou no
  corpo do PR (decisão dele em 2026-12-30).
- PR segue `.github/pull_request_template.md`.
- Não invente catálogo nem tag de imagem: siga `docs/CRITERIOS.md`.
- Git é a fonte da verdade; compose e .env editáveis mostram diff antes
  de aplicar.
- Ao gerar release, sempre atualizar README (+pt-BR) e site institucional (ao-jeferson/HadesTech, www.hadestech.com.br) com as novidades e, quando possível, prints/capturas (decisão dele em 2026-12-30).
