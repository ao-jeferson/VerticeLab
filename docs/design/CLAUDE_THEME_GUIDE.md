# VerticeLab — orientação de tema para o Claude

Este documento orienta o Claude, ou qualquer agente/colaborador, a criar e evoluir o tema visual do VerticeLab sem perder a tese do produto.

## Tese visual

**Cosmos-like experience, GitOps-native underneath.**

A interface deve parecer acolhedora para quem vem de CasaOS/Cosmos, mas revelar Git, drift, deploy, PR e rollback quando o usuário entra no detalhe de um app.

## Referências visuais versionadas

As imagens em `docs/design/mockups/` são referências de direção, não telas finais pixel a pixel. Alguns textos internos dos mockups foram gerados e podem conter termos incorretos, como Kubernetes. Não copie esses termos para o produto.

1. `01-desktop-casa-escuro.svg` — tela inicial escura, layout Casa.
2. `02-desktop-gitops-escuro.svg` — detalhe GitOps do app, drift e timeline.
3. `03-desktop-operacao-escuro.svg` — hosts, alertas e operação.
4. `04-desktop-claro-carro.svg` — tema claro com papel de parede de carro.
5. `05-desktop-aparencia-papel-de-parede.svg` — troca de papel de parede e aparência.
6. `06-mobile-claro-carro.svg` — mobile claro, tela inicial.
7. `07-mobile-gitops-claro.svg` — mobile claro, detalhe GitOps.

## Arquitetura de telas

### Tela inicial: Casa
- Apps grandes e reconhecíveis.
- Loja visível.
- Backup, armazenamento e saúde em linguagem simples.
- Git não domina a primeira tela.
- Alertas só aparecem quando exigem ação.

### Detalhe do app: GitOps
- Rota, commit, branch, último deploy, healthcheck e backup.
- Drift com diff e ação de comparar/reconciliar.
- Timeline de commits, deploys e rollbacks.
- Atualização via PR quando aplicável.
- Recursos reais do Docker Compose, sem vocabulário de Kubernetes.

### Operação
- Hosts, CPU, RAM, disco, temperatura, SMART e containers.
- Alertas acionáveis no topo.
- Backup e restore com estado claro.
- Não transformar a tela inicial numa parede de gráficos.

## Temas

Os tokens iniciais ficam em `themes/`:

- `themes/verticelab-dark.json`
- `themes/verticelab-light.json`
- `themes/verticelab.css`

Regras:
- Um acento principal por tema. Romã no claro/Casa, verde-azulado no GitOps, sem arco-íris de dashboard.
- Fundo grafite no escuro; branco e cinza claro no claro.
- Cartões com borda fina, raio consistente e sombra discreta.
- Verde só para saudável/sucesso. Âmbar para atenção/drift. Vermelho para falha/ação destrutiva.
- Nunca depender só de cor para estado; usar texto e ícone também.
- Contraste mínimo WCAG AA para texto normal.

## Papel de parede

O papel de parede é do usuário, não da marca.

Requisitos:
- Permitir temas prontos: carros, aviação, estrada, natureza e fundo limpo.
- Permitir upload de imagem própria.
- Controles de desfoque, escurecimento/clareamento e transparência dos cartões.
- Cartões em vidro fosco somente quando a leitura continuar excelente.
- No mobile, reduzir transparência e aumentar contraste.
- Salvar preferência por usuário/dispositivo; não versionar foto pessoal do usuário no repositório do produto.

## Mobile

- Navegação inferior: Início, Apps, Loja, Alertas, Mais.
- Grade de apps em duas colunas.
- Alertas acionáveis antes de métricas decorativas.
- Detalhe do app em cartões empilhados: estado, rota, Git, backup, drift, timeline e ações.
- Ações destrutivas nunca ficam ao lado de ações comuns sem confirmação.

## Componentes mínimos

- `AppCard`: ícone, nome, descrição curta, estado, rota e menu.
- `HealthBadge`: saudável, atenção, falhou, desconhecido.
- `DriftBanner`: o que difere, impacto e ações comparar/reconciliar/commitar.
- `DeployTimeline`: commit, deploy, rollback e ator.
- `BackupCard`: último backup, próximo, último restore testado.
- `HostCard`: CPU, RAM, disco, temperatura, SMART e containers.
- `WallpaperPicker`: miniaturas, upload, desfoque, transparência e prévia.

## O que evitar

- Gradiente roxo genérico de dashboard.
- Excesso de gráficos sem ação.
- Termos de Kubernetes num produto Docker Compose.
- Esconder drift ou aplicar reconciliação silenciosa.
- Loja infinita de apps não testados.
- Tema claro com texto cinza fraco sobre foto.
- Ícones decorativos sem função.

## Critério de aceite visual

Uma tela está pronta quando:
1. Um usuário de CasaOS entende a tela inicial em poucos segundos.
2. Um usuário técnico encontra commit, drift e rollback sem caçar menu.
3. Um alerta diz o que quebrou, desde quando e qual é a próxima ação.
4. O tema claro com papel de parede continua legível no desktop e no mobile.
5. Nenhum estado importante depende só de cor.
