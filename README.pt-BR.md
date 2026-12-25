# VerticeLab

**Idioma:** [English](README.md) · Português (Brasil)

Plataforma de homelab inspirada na experiência do **Cosmos OS / HexCasa**, mas **100% orientada a GitOps**.

## Visão Geral
- **Interface Única (VerticeLab UI):** painel com catálogo de apps, monitoramento básico e assistente de primeiro uso.
- **Loja GitOps:** instala apps gerando `docker-compose.yml` num repositório Git, com pré-visualização e confirmação antes de publicar.
- **Motor GitOps (Komodo):** único componente com acesso `rw` ao Docker socket; sincroniza o repositório e sobe/atualiza as stacks.
- **Proxy & Túnel (Traefik + `cloudflared`):** roteamento automático via *labels* Docker para `*.seudominio.com`.
- **Backup (Kopia):** backup criptografado e deduplicado, com UI web.
- **Atualizações (Renovate):** Pull Requests automáticos no GitHub para novas versões de imagens.

## Estrutura do Projeto
```text
VerticeLab/
├── app/                   # Backend FastAPI, assistente de primeiro uso e sync de senhas
├── frontend/              # Painel Svelte (template, loja GitOps e assistente)
├── docs/                  # Documentação técnica, arquitetura e roadmap
├── infra/                 # Stack base: Traefik, cloudflared, Komodo, Kopia, Postgres e UI
├── App/                   # Apps publicados via GitOps (uma pasta por app)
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

**Login inicial:** use o usuário e a senha padrão definidos em `app/auth.py` (`DEFAULT_USER` e `DEFAULT_PASSWORD`). A senha padrão pode ser trocada pela variável `VERTICELAB_DEFAULT_PASSWORD`, e o assistente exige a troca no primeiro acesso.

> Para mudar a senha padrão antes do primeiro start, defina `VERTICELAB_DEFAULT_PASSWORD` no ambiente do `docker compose` antes de subir a base. Se o painel já estiver no ar, a troca é feita pelo próprio assistente.

Depois do login, o assistente abre automaticamente em cinco etapas:

### 1. Senha
A senha padrão precisa ser trocada antes de continuar. Use no mínimo 8 caracteres, diferentes do usuário.

![Etapa de senha](docs/img/assistente-2-senha.png)

### 2. Domínio
Informe o domínio (por exemplo `seudominio.com`) e, se tiver, o token do Cloudflare Tunnel. O token é opcional: sem ele, o `cloudflared` não sobe.

![Etapa de domínio](docs/img/assistente-3-dominio.png)

### 3. Repositório
Informe a URL HTTPS do repositório Git que vai guardar as stacks publicadas, a branch (padrão `main`) e um e-mail opcional para os commits.

![Etapa de repositório](docs/img/assistente-4-repositorio.png)

### 4. Token
Token do GitHub para o VerticeLab fazer `push` no repositório. Pode ser deixado em branco e informado depois.

![Etapa de token](docs/img/assistente-5-token.png)

### 5. Concluir
Revise o resumo e clique em **Concluir configuração**. Ao concluir, o assistente sobe as dependências com o domínio informado:
- **Traefik** e **Kopia** sempre;
- **Komodo** (MongoDB, core e periphery) sempre;
- **cloudflared** somente se houver token do túnel.

![Etapa de conclusão](docs/img/assistente-6-concluir.png)

## Credenciais e sincronização

Os segredos ficam em `infra/.env`, com permissão `600`. Esse arquivo é a fonte única das senhas das dependências:

| Chave | Uso |
|---|---|
| `VERTICELAB_PG_PASSWORD` | Banco Postgres do painel |
| `KOMODO_PASSKEY`, `KOMODO_INIT_ADMIN_PASSWORD` | Komodo (login inicial do admin) |
| `KOPIA_PASSWORD` | Login do servidor Kopia |
| `KOMODO_API_KEY`, `KOMODO_API_SECRET` | API key criada pelo VerticeLab no Komodo |

**Trocar a senha do VerticeLab** (`POST /api/auth/password`, com os campos `current` e `new`) atualiza automaticamente:
- a senha do admin no Komodo, e cria a API key do VerticeLab na primeira vez;
- a senha do Kopia, recriando o container com a senha nova;
- as chaves correspondentes no `infra/.env`.

Se alguma dependência não sincronizar, a resposta traz o aviso com o motivo. A troca no VerticeLab não é desfeita.

> Nesta versão não há tela de troca de senha depois do assistente. A troca pela tela só existe no passo 1, e nesse momento Komodo e Kopia ainda não estão instalados: por isso nada é sincronizado. Komodo e Kopia então usam as senhas geradas no `infra/.env`, e a senha do painel só passa a valer para eles numa troca feita pela API.

## Solução de problemas

- **Painel não abre na porta 8000:** confira `docker ps` e `docker logs verticelab-ui`.
- **Erro "Infra não encontrada: rode o install.sh" ao concluir:** o `infra/.env` ou o `docker-compose.yml` não estão no caminho esperado. Rode `sudo bash install.sh` de novo.
- **Erro "Falha ao subir as dependências" ao concluir:** veja `docker logs verticelab-ui`, que mostra a saída do `docker compose`. Falta de acesso à internet para baixar imagens é uma causa comum.
- **Komodo não aceita a senha do admin:** o banco do Komodo guarda a senha da primeira inicialização. Se o `infra/.env` for regenerado depois disso, as senhas divergem. A senha correta é a de `KOMODO_INIT_ADMIN_PASSWORD` no `infra/.env` usado na primeira subida; se ela foi perdida, é preciso apagar o diretório de dados do Komodo (`/srv/stacks/komodo/mongo`), o que zera a configuração dele.

## Documentação
- [Arquitetura](docs/ARQUITETURA.md)
- [Guia de produção](docs/GUIA_PRODUCAO.md)
- [Roadmap](docs/ROADMAP.md)
- [Versionamento](docs/VERSIONAMENTO.md)
- [Quadro de trabalho](docs/QUADRO.md)

## Licença
[GNU AGPL-3.0](LICENSE). Você pode usar, modificar e vender o VerticeLab. Se distribuir uma versão modificada ou oferecê-la em rede, precisa disponibilizar o código dela sob a mesma licença.
