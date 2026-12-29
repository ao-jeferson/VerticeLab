# Outras fontes de compose

Levantamento de 26/12/2026 para as lojas adicionais. Nada destes repositórios foi copiado para o VerticeLab nem para o [verticelab-catalogo](https://github.com/ao-jeferson/verticelab-catalogo), que fica só com apps do selfh.st verificados.

"Faltam" conta os apps do selfh.st que ainda não têm compose no verticelab-catalogo e existem na fonte. A comparação é só pelo nome, então é uma estimativa. Nenhum compose foi testado.

| Repositório | Licença | Apps | Faltam | Commit |
|---|---|---|---|---|
| [Dokploy/templates](https://github.com/Dokploy/templates) | MIT | 852 | 168 | `9e71cec` |
| [truenas/apps](https://github.com/truenas/apps) | LGPL-3.0 | 613 | 87 | `5f7592f` |
| [coollabsio/coolify](https://github.com/coollabsio/coolify/tree/main/templates/compose) | Apache-2.0 | 407 | 70 | `e3e8348` |
| [getumbrel/umbrel-apps](https://github.com/getumbrel/umbrel-apps) | sem arquivo de licença na raiz | 464 | 20 | |
| [runtipi/runtipi-appstore](https://github.com/runtipi/runtipi-appstore) | GPL-3.0 | 267 | 20 | `0801311` |
| [IceWhaleTech/CasaOS-AppStore](https://github.com/IceWhaleTech/CasaOS-AppStore) | Apache-2.0 | 183 | 7 | `330930f` |
| [docker/awesome-compose](https://github.com/docker/awesome-compose) | CC0-1.0 | 39 | 0 | |

O awesome-compose traz exemplos para desenvolvimento. O [portainer/templates](https://github.com/portainer/templates) não tem arquivo de licença na raiz, e a cobertura não foi medida.

## Recomendação

Começar por Dokploy e Coolify: a licença permite o uso com o aviso de copyright e licença, e juntos têm cerca de 178 dos apps que faltam, incluindo 13 dos 47 que precisam de banco ou de outro serviço. Fonte sem licença não deve ter o conteúdo redistribuído.

## O que adaptar

- **Dokploy:** `blueprints/<app>/` traz `docker-compose.yml`, `meta.json`, `template.toml` e o ícone. As variáveis `${...}` do compose são preenchidas pelo `template.toml`.
- **Coolify:** `templates/compose/<app>.yaml`. Descrição, categoria, logo e porta ficam em comentários no início. Variáveis `SERVICE_URL_*`, `SERVICE_USER_*` e `SERVICE_PASSWORD_*` são geradas pelo Coolify, e o VerticeLab teria de gerá-las.
- **Nos dois:** o Authentik, usado como amostra, não tem `container_name`. No Dokploy ele usa volume nomeado, e no Coolify, pasta relativa. O VerticeLab exige um serviço com o id do app, `container_name` igual e dados em `/srv/stacks/<app>` ([CRITERIOS.md](CRITERIOS.md)).
- **Repetidos:** os nomes variam entre as fontes (`actual-budget` e `actualbudget`). Comparar sem hífen, ponto nem maiúsculas junta esses casos, mas não os apps com nomes diferentes.

## Fonte oficial do Vikunja

O Vikunja é um app integrado do homelab (ferramenta opcional de tarefas, também usada pela IA). A ficha fica no verticelab-catalogo, em `fontes/curados.json`, e a imagem vem da fonte oficial abaixo, sem cópia de código.

| Item | Valor |
|---|---|
| Imagem | `vikunja/vikunja` (Docker Hub, usada como publicada pelo projeto) |
| Código | `go-vikunja/vikunja` no GitHub (repositório oficial do projeto) |
| Licença | AGPL-3.0, a conferir no repositório oficial |
| Compose | escrito à mão no catálogo, sem cópia de compose de terceiros |

A licença está marcada "a conferir" porque o repositório oficial não pôde ser lido nesta sessão. Quem alterar a ficha deve confirmá-la antes de redistribuir qualquer parte do código.

## Fonte oficial do OpenTodo

O OpenTodo é o app de tarefas do homelab, no lugar do Todoist. A ficha fica no verticelab-catalogo, em `fontes/curados.json`, e usa só a imagem publicada pelo próprio projeto.

| Item | Valor |
|---|---|
| Imagem | `ghcr.io/opentodoapp/opentodo:stable`, do `docker-compose.yml` do repositório oficial |
| Código | [OpenTodoApp/opentodo](https://github.com/OpenTodoApp/opentodo), conferido no commit `f947a7a` |
| Licença | AGPL-3.0 (arquivo `LICENSE` do repositório) |
| Compose | escrito à mão no catálogo a partir do compose oficial; nenhum arquivo copiado |
| Imagens | duas capturas do repositório oficial, referenciadas por URL, sem cópia |

Ao atualizar a ficha, conferir de novo o commit e a licença no repositório oficial.

## Ferramentas integradas opcionais

Assistente de instalação e Configurações > Ferramentas opcionais. Os dois sobem pelo caminho da Loja, com o compose do verticelab-catalogo.

| App | Compose | Imagem | Projeto e licença | Login |
|---|---|---|---|---|
| Vikunja | `apps/vikunja` no verticelab-catalogo | `vikunja/vikunja` | [go-vikunja/vikunja](https://github.com/go-vikunja/vikunja), licença a conferir no repositório | sem integração: login externo só por OpenID ou LDAP, que o VerticeLab não oferece |
| OpenTodo | `apps/opentodo` no verticelab-catalogo | `ghcr.io/opentodoapp/opentodo` | [pixari/OpenTodo](https://github.com/pixari/OpenTodo), AGPL-3.0 | sem integração: conta própria, cadastro fechado, convite |

Pendência: o compose de cada um ainda sai do gerador do verticelab-catalogo, que lê a lista do selfh.st. Não há compose escrito à mão a partir da fonte original. Confirmar porta e pastas na documentação oficial antes de publicar a ficha.
