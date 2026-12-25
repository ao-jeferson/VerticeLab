# VerticeLab

**Language:** English · [Português (Brasil)](README.pt-BR.md)

A homelab platform inspired by **Cosmos OS / HexCasa**, but **fully GitOps-driven**.

## Overview
- **Single UI (VerticeLab UI):** dashboard with an app catalog, basic monitoring, and the first-run setup wizard.
- **GitOps app store:** installs apps by generating a `docker-compose.yml` in a Git repository, with a preview and confirmation before publishing.
- **GitOps engine (Komodo):** the only component with `rw` access to the Docker socket; it syncs the repository and deploys or updates stacks.
- **Proxy & tunnel (Traefik + `cloudflared`):** automatic routing through Docker labels for `*.yourdomain.com`.
- **Backup (Kopia):** encrypted, deduplicated backups with a web UI.
- **Updates (Renovate):** automatic Pull Requests on GitHub for new image versions.

## Project Layout
```text
VerticeLab/
├── app/                   # FastAPI backend, first-run wizard, and password sync
├── frontend/              # Svelte dashboard (template, GitOps store, wizard)
├── docs/                  # Technical docs, architecture, and roadmap
├── infra/                 # Base stack: Traefik, cloudflared, Komodo, Kopia, Postgres, and UI
├── App/                   # Apps published via GitOps (one folder per app)
└── install.sh             # Bootstrap for Debian
```

## Requirements
- Debian 13 (trixie) or Debian minimal, with internet access.
- Root access (`sudo`).
- On your local network, port `8000` of the machine must be reachable from your computer to open the wizard.
- Optional, for external access: a domain on Cloudflare and a Cloudflare Tunnel token.

## Installation

On the new machine, install `git` and clone the repository:

```bash
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/<your-user>/VerticeLab.git
cd VerticeLab
sudo bash install.sh
```

`install.sh`:
1. Installs the host dependencies (`curl`, `ufw`, `fail2ban`, `openssl`) and Docker Engine, if missing.
2. Creates the `proxy` network and the `/srv/stacks` and `/srv/backups` folders.
3. Generates `infra/.env` with random secrets (`openssl rand`) and `600` permissions. The domain and tunnel token are **not** asked here.
4. Starts only the base: the Postgres database and the VerticeLab UI on port `8000`.

At the end, the script prints `Base instalada`.

> `install.sh` does not open firewall ports. `ufw` is installed but not enabled automatically.

## First Run (wizard)

Open `http://MACHINE-IP:8000` in your browser.

**Initial login:** use the default user and password defined in `app/auth.py` (`DEFAULT_USER` and `DEFAULT_PASSWORD`). You can change the default password before the first start with the `VERTICELAB_DEFAULT_PASSWORD` environment variable. The wizard requires changing it on first access.

After logging in, the wizard opens automatically in five steps:

### 1. Password
You must change the default password before continuing. Use at least 8 characters, different from the username.

![Password step](docs/img/assistente-2-senha.png)

### 2. Domain
Enter your domain (for example `yourdomain.com`) and, if you have one, the Cloudflare Tunnel token. The token is optional: without it, `cloudflared` does not start.

![Domain step](docs/img/assistente-3-dominio.png)

### 3. Repository
Enter the HTTPS URL of the Git repository that will store the published stacks, the branch (default `main`), and an optional e-mail for commits.

![Repository step](docs/img/assistente-4-repositorio.png)

### 4. Token
A GitHub token so VerticeLab can `push` to the repository. You can leave it blank and add it later.

![Token step](docs/img/assistente-5-token.png)

### 5. Finish
Review the summary and click **Concluir configuração** (Finish setup). When you finish, the wizard starts the dependencies with the domain you entered:
- **Traefik** and **Kopia**, always;
- **Komodo** (MongoDB, core, and periphery), always;
- **cloudflared**, only if a tunnel token was provided.

![Finish step](docs/img/assistente-6-concluir.png)

## Credentials and Password Sync

Secrets live in `infra/.env`, with `600` permissions. This file is the single source of truth for the dependency passwords:

| Key | Used by |
|---|---|
| `VERTICELAB_PG_PASSWORD` | The panel's Postgres database |
| `KOMODO_PASSKEY`, `KOMODO_INIT_ADMIN_PASSWORD` | Komodo (initial admin login) |
| `KOPIA_PASSWORD` | Kopia server login |
| `KOMODO_API_KEY`, `KOMODO_API_SECRET` | API key created by VerticeLab in Komodo |

**Changing the VerticeLab password** (`POST /api/auth/password`, with the `current` and `new` fields) also updates:
- the admin password in Komodo, and creates the VerticeLab API key the first time;
- the Kopia password, by recreating the container with the new password;
- the matching keys in `infra/.env`.

If a dependency fails to sync, the response includes a warning with the reason. The VerticeLab password change is not rolled back.

> In this version there is no password-change screen after the wizard. The screen is only available in step 1, and at that point Komodo and Kopia are not installed yet, so nothing is synced. Komodo and Kopia then use the passwords generated in `infra/.env`, and the panel password only applies to them after a change made through the API.

## Troubleshooting

- **The panel does not open on port 8000:** check `docker ps` and `docker logs verticelab-ui`.
- **"Infra não encontrada: rode o install.sh" when finishing setup:** `infra/.env` or `docker-compose.yml` is not at the expected path. Run `sudo bash install.sh` again.
- **"Falha ao subir as dependências" when finishing setup:** check `docker logs verticelab-ui`, which shows the output of `docker compose`. Lack of internet access to pull images is a common cause.
- **Komodo rejects the admin password:** Komodo's database keeps the password from its first initialization. If `infra/.env` was regenerated after that, the passwords diverge. The correct password is `KOMODO_INIT_ADMIN_PASSWORD` in the `infra/.env` used for the first start. If it was lost, you must delete Komodo's data directory (`/srv/stacks/komodo/mongo`), which resets its configuration.

## Documentation
- [Architecture](docs/ARQUITETURA.md)
- [Production guide](docs/GUIA_PRODUCAO.md)
- [Roadmap](docs/ROADMAP.md)
- [Versioning](docs/VERSIONAMENTO.md)
- [Work board](docs/QUADRO.md)

## License
[GNU AGPL-3.0](LICENSE). You may use, modify, and sell VerticeLab. If you distribute a modified version or offer it over a network, you must make its source code available under the same license.
