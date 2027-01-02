<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/verticelab-logo-dark.svg">
    <img src="docs/brand/verticelab-logo-light.svg" alt="VerticeLab, um produto Hades Tech" width="440">
  </picture>
</p>

# VerticeLab

**Language:** English · [Português (Brasil)](README.pt-BR.md)

**Project site:** https://www.hadestech.com.br/verticelab · open source product of [HadesTech](https://www.hadestech.com.br)

**Current version:** [v4.23.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.23.0)

A homelab platform inspired by **Cosmos OS / HexCasa**, but **fully GitOps-driven**: every app you install becomes a `docker-compose.yml` committed to your Git repository, reviewed, versioned and rebuilt whenever you need.




Screenshots of the new overview (desktop and mobile) ship with the v4.11.0 release notes; the setup wizard screenshots below are in `docs/img/`. On a real panel, missing hosts, sensors or services stay empty instead of showing example values.

## What it does

- **Operational overview by default:** hosts, containers, network, grouped alerts, recent deployments and backup status on one dense dark screen, with 24h/7d/30d history, temperature, fan, SMART and load when the host reports them.
- **GitOps app store:** installs apps by generating a `docker-compose.yml` in a Git repository, with preview and confirmation before publishing, install/data volume choices, favourites, bundled stacks and update-all with preview.
- **GitOps engine (Komodo):** the only component with `rw` access to the Docker socket; it syncs the repository and deploys or updates stacks, across more than one host.
- **Proxy, tunnel and DNS (Traefik + `cloudflared` + Cloudflare):** automatic routing through Docker labels for `*.yourdomain.com`, with the DNS record created by the panel when it is safe to do so.
- **Backup (Kopia):** encrypted, deduplicated backups with a web UI, plus per-app schedule, queue and restore in the panel.
- **Alerts that reach you:** grouped by subject with counts, history, and delivery channels including Telegram and web push, plus a weekly summary.
- **Import from another server:** reads the containers of another machine (over SSH, read-only, or from `docker inspect` output) and publishes them as apps.
- **Drift and diagnosis:** when a running app diverges from Git, the panel shows the drift with actions; an app that does not respond shows why.
- **Files, terminal and host care:** file browser, host terminal, disk usage and SMART, disk union candidates, listening ports, power controls and orphan cleanup.
- **Home you arrange:** draggable widgets (tasks from Vikunja, weather, clock, countdown, RSS, Trello, Uptime Kuma, Minecraft, exchange rates), saved per account.
- **Accounts and security:** two-factor login (TOTP), Authelia single sign-on with a domain, one password synced to Komodo and Kopia, and confirmed writes with secrets masked in the diff.
- **Panel updates with rollback:** update from Settings > Server with progress on screen and automatic rollback on failure; pending GitOps changes are saved first, never deleted.
- **Updates (Renovate):** automatic Pull Requests on GitHub for new image versions.
- **AI provider connections:** test connections, list models and watch their status from the panel.
- **Languages and mobile:** Portuguese (Brazil), English and Spanish in the panel, an installable PWA, and a Flutter mobile app for alerts, containers, logs and the store.
- **Rust backend, growing in parity:** alert evaluation and host reading are being ported to Rust with fixture-based parity tests against the Python backend; the Python backend remains the default until the Rust loop is proven live.

## What's new in 4.23.0

Current version: [v4.23.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.23.0). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.23.0 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.23.0).

- **Panel translated inside (PT/EN/ES):** shell navigation (top, sidebar, modules and account), Ctrl+K search, notifications and the alert banner, Overview and Operation, app details, all of Settings, Apps, Store and Home, Files, history, setup, appearance, password recovery/PWA and backup. Dates and times follow the account language. Raw texts from the API, backend or catalog stay as they come — translation covers the interface, not what each service returns.
- **Two-factor QR code:** the otpauth QR is generated in your own browser (the secret never leaves the device), on white with a quiet margin. The manual key and setup link stay collapsed, off screen and out of screenshots.
- **Better Telegram and ntfy:** Telegram with topic, silent sending and readable errors; ntfy with priority, link and detailed errors — in both the Python and Rust backends, at parity.
- **AI connections on screen:** the AI menu lists the configured connections, next to gateway state and the connection test.

Update from Settings > Server and download the new version on the main host (Agamemnon).

![Setup assistant in English, v4.23.0](docs/img/setup-i18n-en.png)

## What's new in 4.22.0

Current version: [v4.22.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.22.0). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.22.0 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.22.0).

- **Optional Modules layout, current one kept:** in Appearance > Panel layout, pick **Current** (default, as today) or **Modules** — main options on top (Home, Overview, Hosts, Apps, Store, Files, System) with a glyphicon left of each label, and the sidebar switching with the open module: click Hosts on top and the sidebar shows the host options. The choice stays in this browser; nothing changes if you do not switch.
- **First-class light theme:** own state tokens with light contrast, visible borders, solid surfaces, native picker following the colour scheme, and a 10px radius ceiling across the panel.
- **Own AI menu:** AI item in the sidebar and its own Settings section, with Hades gateway state, connection test and rapido/geral/codigo aliases.
- **Pin and app groups:** pin apps on top and organize them in named, coloured groups from the app menu, saved to your account.
- **VerticeLab logo:** cyan and pomegranate V with nodes on the vertices, "a Hades Tech product", in the panel, sign-in, PWA and READMEs.

Update from Settings > Server and download the new version on the main host (Agamemnon).

![Modules layout](docs/img/layout-modulos.png)

## What's new in 4.21.0

Current version: [v4.21.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.21.0). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.21.0 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.21.0).

- **Single sign-on (SSO) with Authelia, end to end:** Settings > Security > Single sign-on shows the state (no domain, Authelia off, ready, on), the next step and the plan with secrets and hashes masked; applying asks for confirmation and does not turn SSO on by itself.
- **Authelia from the Store:** with a domain it starts at `auth.<domain>` on the `proxy` network, mounts the generated configuration at `/etc/authelia` and creates the `authelia@docker` middleware that protects apps. Without a domain, nothing is forced.
- **Account hashes:** each account gets its Authelia-format hash on local sign-in, creation and password change; the plain password is never stored. Over the local IP, the local password always keeps working. Full guide in `docs/sso-authelia.md`.

Update from Settings > Server and download the new version on the main host (Agamemnon).

![Single sign-on](docs/img/sso-authelia.png)

## What's new in 4.20.0

Current version: [v4.20.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.20.0). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.20.0 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.20.0).

- **AI on install and in app details:** approved apps with OpenAI-compatible integration get an "AI integration" block in the Store install form and in the installed app Configuration tab (on/off, rapido/geral/codigo model, ai-gateway address, key as a Komodo secret). Metadata lives in the catalog (`ai` field); state is saved in the published compose labels.
- **Required database for Nextcloud and Paperless-ngx:** the catalog marks `defaults.with_postgres`/`with_redis`; install includes PostgreSQL (and Redis for Paperless) on the internal network, with healthcheck, healthy `depends_on` and database variables already pointing at the service. Database variables pointing at localhost are now refused.

Update from Settings > Server and download the new version on the main host (Agamemnon).

## What's new in 4.19.0

Current version: [v4.19.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.19.0). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.19.0 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.19.0).

- **Own context menu:** right-click anywhere in the panel opens the VerticeLab menu, never the operating system's, with options that fit where you clicked — editable field (cut, copy, paste, select all), link (open, new tab, copy address), image (open, copy address, save), selected text (copy), terminal (copy/paste) and page (back, forward, reload, copy address, panel search and appearance). Existing specific menus (Home app, widget) still win. Keyboard friendly, glass follows your theme, discreet animation with `prefers-reduced-motion`, pt-BR/en/es.

Update from Settings > Server and download the new version on the main host (Agamemnon).

![Context menu](docs/img/menu-contexto.png)

## What's new in 4.18.0

Current version: [v4.18.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.18.0). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.18.0 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.18.0).

- **Home v4, separate from Overview:** boards Casa, Mídia, Monitoramento and Jogos (create your own), apps and widgets side by side in a resizable grid, drag/resize/folders kept, state on the tile, own mobile layout with Home as the first tab, and universal search (Ctrl+K) reaching boards and integrations.
- **Integrations, once for many widgets:** Jellyfin, Sonarr, Radarr, qBittorrent, Home Assistant, Pi-hole/AdGuard, Uptime Kuma, Immich and Calendar/RSS. Login is separate from the widget, the secret stays on the server and is never returned, parameters are per integration, and you test before saving. Installed apps are discovered and suggested for integration.
- Glass/transparency and discreet animations follow your settings on desktop and mobile (`prefers-reduced-motion` respected). Backend new in Rust (`/api/home-integrations*`), bilingual Swagger.

Update from Settings > Server and download the new version on the main host (Agamemnon). Screenshots use clean simulated data on the real screen.

![Home v4 desktop](docs/img/home-v4-desktop.png)
![Home v4 integrations](docs/img/home-v4-integracoes.png)
![Home v4 mobile](docs/img/home-v4-mobile.png)

## What's new in 4.17.0

Current version: [v4.17.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.17.0). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.17.0 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.17.0).

- **Remote hosts over the tailnet:** register another host (for example Orfeu next to Agamemnon) with only a name and its tailnet address. **Settings > Hosts and terminal** shows status, apps, containers, CPU/RAM and the Komodo Periphery agent version and health; missing readings stay empty. The agent passkey stays on the remote host, and its port listens only on the tailnet IP (`infra/periphery/`).
- **Agent update with automatic rollback:** password-confirmed, fixed SSH command over the tailnet; only the Periphery container is recreated, health is checked on that host, and it rolls back on its own if it does not respond. The result is recorded next to the host.
- **Versioned host count (GitOps):** `verticelab/hosts.json` in the apps repository records how many hosts are registered, their non-secret identity, plan and limits — no secrets, with a diff preview before applying.
- **Host license:** free up to 3 hosts (main host included), paid above with a configurable limit (empty means unlimited). Hosts already above the limit keep working; only new registrations are blocked.
- **Grouped menus:** hosts, SSH terminal and network/domain sit together in the sidebar, in Settings and in the mobile v3 More tab (approved layout kept), with discreet animations that respect `prefers-reduced-motion` and glass that follows your transparency setting.

Guide: [docs/HOSTS.md](docs/HOSTS.md). Update from Settings > Server and download the new version on the main host. Screenshots below use clean simulated data on the real screen; the live check still needs the agent running on the remote host.

![Hosts and license, desktop](docs/img/hosts-licenca-desktop.png)
![Hosts and license, mobile](docs/img/hosts-licenca-mobile.png)

## What's new in 4.16.0

Current version: [v4.16.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.16.0). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.16.0 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.16.0).

- **Mobile v3:** compact phone screens of their own — overview summary with editable favourites and top usage, dense grouped app list (compact grid toggle, saved), store catalog up front with search, category chips and grid, host operation detail, and a grouped More tab. Compact bottom navigation with safe-area, solid dark theme, pomegranate only for action/selection, green only for operational state.
- **Portuguese (Brazil) is now the default interface language**, with mobile strings keyed in pt-BR/en/es and a regression test.

![Mobile v3 overview](docs/img/mobile-v3-visao.png)
![Mobile v3 apps](docs/img/mobile-v3-apps.png)
![Mobile v3 store](docs/img/mobile-v3-loja.png)

## What's new in 4.15.1

Current version: [v4.15.1](https://github.com/verticelab/VerticeLab/releases/tag/v4.15.1). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.15.1 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.15.1).

- **Glass/transparency obeying your choice [C14]:** the opaque shell was covering the wallpaper, so translucent panels sat on a solid background of the same colour and the glass never showed. The shell is transparent now, the blur applies to the wallpaper, and the Transparency slider runs the right way (5–65%, near-solid operational default).
- **Accessory containers out of the main list [C15]:** another app's database/cache/queue (Postgres and friends) is no longer a main app. Classification is by evidence and never hides anything with its own domain; an "Accessories (N)" chip reveals them, with an "Accessory of X" badge. Diagnosis and alerts stay intact.
- **Hide containers manually [C16]:** hide/show on each Apps card and each Operation container row, persisted, with a "Hidden (N)" chip, immediate undo, and search revealing hidden items.
- **Collapse/expand on long lists everywhere [C17]:** Operation containers by host, the ungrouped Apps group, GitOps, Store catalog, Files, Overview, Settings lists, History and notification categories — counter visible while collapsed, state remembered, search reopens, and alerts force open.

Update from Settings > Server, as in previous versions. Check the glass effect and the accessory/hidden chips on your real panel after updating.

## What's new in 4.15.0

Current version: [v4.15.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.15.0). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.15.0 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.15.0).

- **Complete file explorer [C8]:** every real drive and mount with capacity and usage, rename with confirmation, rich file details with on-demand SHA-256, Docker volumes and mounts for administrators only, managed **Samba** sharing on the local network only, and an authenticated, revocable **WebDAV disk** on the domain URL.
- **Installed-app (PWA) settings [C6]:** install state, update check, app-cache clearing without touching server data, and how opening a container/app behaves — automatic, in-panel, new tab, system browser, or ask every time.
- **Apps, Store, Files and Operation visible again [C13]** in desktop navigation, with full Átrio cards.
- **What this app does [C10]** at the top of the detail, from your manual text, the catalog, or image labels — never invented — plus icons on the containers page.
- **Collapse/expand [C12]** on long sections, remembered per device; active alerts and critical actions stay open.
- **Clear the presented log [C5]**, a **container diagnosis with evidence and risk-ordered actions [C7]**, an **alert banner that leaves after 10 seconds [C9]**, and **listening ports identified in a list [C11]** with no invented owner.

Update from Settings > Server, as in previous versions. Samba and WebDAV deserve a check on your own network; Samba stays local-only.

## What's new in 4.14.0

Current version: [v4.14.0](https://github.com/verticelab/VerticeLab/releases/tag/v4.14.0). Full notes are in the [CHANGELOG](CHANGELOG.md) and in the [v4.14.0 release](https://github.com/verticelab/VerticeLab/releases/tag/v4.14.0).

- **Copy log in the container detail:** a **Copy log** button next to the log area, in the detail and in the expanded window, copies within the click gesture with "Copied" feedback and a fallback when the browser does not offer the clipboard. Before, the button fetched the log before copying and the browser — mainly on mobile — blocked the copy without saying so.
- **Notifications grouped, with detail and a shortcut to fix them:** repeats of the same subject become a single group with an ×N count, first and last occurrence, in sections by category. Expanding shows the app's current state, the user and the source IP. The shortcut goes straight to where it is resolved: a stopped app opens the detail on the log tab, a failed login opens Users, publishing opens the app's GitOps. Marking, deleting and silencing apply to the whole group.
- **Apps in Átrio-style cards:** a clean card grid by default, on mobile too — protagonist icon, full name, state and domain with no ellipsis. The **Cards/List** toggle is remembered, and the group and ordering controls only appear in **Organize** mode, keeping the normal screen uncluttered.
- **Installable PWA from the browser:** the panel now installs as an app — complete manifest and icons, a service worker with the shell opening offline without faking fresh API data, the safe area respected in the bottom navigation, and a discreet install invite that disappears once installed. A new update warns instead of leaving you stuck on an old version.

Install as an app:

- **Android (Chrome/Edge):** open the panel and tap the **Install app** invite when it appears, or in the browser's ⋮ menu choose **Install app** / **Add to Home screen**.
- **iPhone/iPad (Safari):** open the panel, tap **Share**, then **Add to Home Screen**.

Update from Settings > Server, as in previous versions. No configuration or data changes.

## What's new in 4.11.0

Full notes are in the [CHANGELOG](CHANGELOG.md).

- **Operational overview by default:** dark dense layout with top tabs, alert banner, sidebar, host cards, network activity, containers by host, recent deployments and backup status.
- **Real data or honest empty states:** missing hosts, sensors, SMART readings, VMs, deployments or backup schedules stay empty instead of showing example values.
- **Nothing removed:** Apps, Store, Operation, More and the previous app/widget home remain available.

Known limit: check the new layout on desktop and mobile after updating; services without a data source in the panel stay empty.

## What's new in 4.10.0

Full notes are in the [CHANGELOG](CHANGELOG.md) and in the release on GitHub.

- **Single sign-on (with a domain):** the panel and published apps can ask for the Authelia login. Without a domain nothing changes and the local password stays.
- **Authelia password:** the password hash in Authelia's format is saved when you change your password and on your first login after this version.
- **Authelia configuration:** the panel generates the Authelia configuration and user file; the secrets are created once in `infra/.env`.
- **Confirmed writes:** the plan shows the diff with secrets hidden. Writing only runs when the server enables it and you confirm. It is off by default.

Update from Settings > Server. Known limit: not tested yet with a real Authelia, Traefik or a domain. The panel and Authelia still ask for two passwords.

## What's new in 4.9.0

Full notes are in the [CHANGELOG](CHANGELOG.md) and in the release on GitHub.

- **Server settings:** power controls and the VerticeLab update sit in titled blocks, matching the other sections.
- **Home:** shortcuts are served by the Rust backend.
- **Sidebar:** the version no longer shows a stale value while the host is not responding.
- **Apps:** the app diagnostic works again.
- **Widgets:** addresses entered are checked by a safe search before use.

Update from Settings > Server. Nothing changes for apps or data. Known limit: not checked end to end on a virtual machine yet.

## What's new in 4.8.0

Full notes are in the [CHANGELOG](CHANGELOG.md), and in the **Notas de versão** section of Configurações > Servidor.

- **Home:** a Vikunja project tasks widget; widget height saved per account; long-press to move, a trash can and a right-click menu.
- **Store:** details and installation on one page; icons in stacks; the star sits inside the card.
- **Apps:** a drift section in the app panel with three actions; square, larger app icons with a Quiet option; clickable sorting in the folders table.
- **Settings:** menu grouped by theme; credentials section; optional built-in tools; the overview matches the print layout.
- **Login:** pgAdmin uses the VerticeLab e-mail; Vikunja accounts through its API; Authelia no longer blocks installation.

Known limits in 4.8.0: the release has not been checked on a virtual machine yet, and Vikunja and exchange rates were checked only with simulated APIs.

## What's new in 4.7.1

Full notes are in the [CHANGELOG](CHANGELOG.md), and in the **Notas de versão** section of Configurações > Servidor.

- **Panel update no longer freezes the screen:** when you confirm an update, the screen shows the progress and only releases when the new panel answers. If the update fails, it shows the error and rolls back automatically.
- **Pending GitOps changes no longer block the update:** the updater saves them first. The diff is kept in `gitops-pendente/` in the data volume, and the commit goes to a local branch `feature/salvar-gitops-<date>`, never pushed. Nothing is deleted.

Known limits in 4.7.1: the release has not been checked on a virtual machine yet.

## What's new in 4.7.0

Release candidate 4.7.0-rc.1. Full notes are in the [CHANGELOG](CHANGELOG.md), and in the **Notas de versão** section of Configurações > Servidor.

- **Home that you can arrange:** drag widgets with the Arrastar button, and choose whether each widget takes a full row or one column. The order and width are saved to the account.
- **New widgets:** clock, countdown, RSS feed, Trello list cards, Uptime Kuma status and Minecraft server.
- **App store:** choose the install and data volumes, mount the Docker socket when an app asks for it, pin favourites, install bundled stacks in one go, and update all apps at once with a preview.
- **Languages:** Portuguese (Brazil), English and Spanish. New accounts start in English.
- **Provider connections:** test AI provider connections, list their models and check their status periodically.
- **Diagnostics:** an app that does not respond shows why.

Known limits in 4.7.0-rc.1: the release candidate has not been checked on a virtual machine, and the widget for the latest GitHub release is not included yet.

## How a change flows

```mermaid
flowchart LR
    A[Store or edit a stack] --> B[Generate docker-compose.yml]
    B --> C[Commit to the Git repository]
    C --> D[Komodo syncs and applies the stack]
    D --> E[Traefik publishes the app at name.yourdomain.com]
    D --> F[Kopia protects the data]
```

## Comparison with similar projects

| Project | What it is | How VerticeLab differs |
| Komodo (alone) | GitOps engine and Docker deployment manager | VerticeLab uses it as the engine and adds the store, setup wizard and panel on top |
| Cosmos, CasaOS, Runtipi | Dashboards that install and manage apps for homelabs | VerticeLab keeps the configuration in Git, so each change can be reviewed, reverted or rebuilt |
| Sencho, Dockhand, Arcane | Docker management panels | VerticeLab focuses on GitOps flow and per-app backup and update rollback |

Each project fits a different need. Pick the one whose trade-offs match yours.

## Project Layout
```text
VerticeLab/
├── app/                   # FastAPI backend, first-run wizard, and password sync
├── frontend/              # Svelte dashboard (template, GitOps store, wizard)
├── docs/                  # Technical docs, architecture, and roadmap
├── e2e/                   # End-to-end tests with Playwright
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

The wizard opens automatically in five steps. No login is needed before it.

### 1. Administrator
Choose the user and password of the panel administrator. The password needs at least 3 characters; use a long one, because access to the panel amounts to control of the host.

![Administrator step](docs/img/assistente-2-senha.png)

### 2. Access
The domain is optional:
- **Blank:** access is through the server's IP. The panel opens on port `8000`, Komodo on `9120`, and each published app gets its own port. Kopia runs but is not reachable by IP (see [SECURITY.md](SECURITY.md)). Traffic is plain HTTP, so use it on your local network or over a VPN.
- **Domain with Cloudflare Tunnel:** paste the tunnel token, or the whole Docker command shown by Cloudflare. The server connects as soon as you save, and the wizard shows the connection state. On Cloudflare, publish `vertice`, `komodo` and `kopia` on your domain with the service `http://verticelab-traefik:80`. Without the token, `cloudflared` does not start and only the panel opens, on the local network.
  After you publish an app with a domain, the panel creates its route and DNS record in Cloudflare by itself, unless an existing record would change.
- **Domain with direct access:** ports `80` and `443` must reach the server. HTTPS is automatic.

![Access step](docs/img/assistente-3-dominio.png)

### 3. Repository
Enter the HTTPS URL of the Git repository that will store the published stacks, the branch (default `main`), and an optional e-mail for commits.

![Repository step](docs/img/assistente-4-repositorio.png)

### 4. Token
A GitHub token so VerticeLab can `push` to the repository. You can leave it blank and add it later. The wizard queries the repository and tells you if the token is rejected.

![Token step](docs/img/assistente-5-token.png)

### 5. Finish
Review the summary and click **Concluir configuração** (Finish setup). When you finish, the wizard writes the configuration to `infra/.env`, starts the services and restarts the panel:
- **Kopia**, always;
- **Traefik**, only if there is a domain;
- **Komodo** (MongoDB, core, and periphery), always;
- **cloudflared**, only if a tunnel token was provided.

![Finish step](docs/img/assistente-6-concluir.png)

This step also shows the local and public addresses, to copy or download as `.txt`. Save them before you finish.

While it works, the button stays disabled and the screen lists the state of each service. The wizard waits for every service to respond, creates the VerticeLab API key in Komodo, registers this host as a Komodo server, and then opens the login. With a domain, it opens `https://vertice.yourdomain.com` once that address responds; access by IP keeps working on the local network. To fix an earlier step, use **Voltar** (Back) or click its name. If a service does not come up, the wizard names it and lets you try again.

If you leave halfway, sign in with the administrator from step 1 to continue. Lost the password before finishing? Start over from the server:

```bash
docker exec verticelab-ui python -c "import auth; auth.reset_store()" && docker restart verticelab-ui
```

## Credentials and Password Sync

Secrets live in `infra/.env`, with `600` permissions. This file is the single source of truth for the dependency passwords:

| Key | Used by |
| `VERTICELAB_PG_PASSWORD` | The panel's Postgres database |
| `KOMODO_PASSKEY`, `KOMODO_INIT_ADMIN_PASSWORD` | Komodo (first start only, before the sync) |
| `KOMODO_API_KEY`, `KOMODO_API_SECRET` | API key created in Komodo when the wizard finishes |

**One password for the three panels.** Komodo and Kopia use the password of the main VerticeLab administrator, the one created in the wizard, with the username `admin` in each. The password is applied when you type it in VerticeLab:
- when you log in, including the first login after the wizard;
- when you change it in Configurações → Geral (Settings → General);
- when you recover it with the code.

If either service is down, a warning goes to the logs and the next login tries again. A password changed directly in Komodo goes back to the VerticeLab one at the next login. Other VerticeLab accounts never change Komodo or Kopia.

The password is not stored in plain text. Kopia reads the username and a bcrypt hash from `infra/kopia/htpasswd`, which the panel creates. When the password changes, the Kopia container is recreated.

> When you upgrade an earlier installation, log out and back in with the main administrator. If Kopia already has a connected repository, follow [these steps](docs/GUIA_PRODUCAO.md#kopia-instalações-anteriores) first (in Portuguese).

## Updating

See [Atualizar o VerticeLab](docs/GUIA_PRODUCAO.md#7-atualizar-o-verticelab) in the production guide (in Portuguese). Installations from v3.5.0 or earlier are not converted: do a clean install.

## Troubleshooting

- **The panel does not open on port 8000:** check `docker ps` and `docker logs verticelab-ui`.
- **"Infra não encontrada: rode o install.sh" when finishing setup:** `infra/.env` or `docker-compose.yml` is not at the expected path. Run `sudo bash install.sh` again.
- **"Falha ao subir as dependências" when finishing setup:** check `docker logs verticelab-ui`, which shows the output of `docker compose`. Lack of internet access to pull images is a common cause.
- **Komodo or Kopia rejects the VerticeLab password:** log out and back in with the main administrator, then look for `[senha]` in `docker logs verticelab-ui`. If neither the API key nor any known password works in Komodo, change the `admin` password there.

## Documentation
- [API reference (English)](docs/API.en.md) — interactive Swagger at `/api/docs` on your panel, admin session required
- [Architecture](docs/ARQUITETURA.md)
- [Production guide](docs/GUIA_PRODUCAO.md)
- [Roadmap](docs/ROADMAP.md)
- [Versioning](docs/VERSIONAMENTO.md)
- [Work board](docs/QUADRO.md)
- [End-to-end tests](e2e/README.md)

## License
[MIT](LICENSE). You may use, copy, modify, and sell VerticeLab, including in closed-source products, as long as the copyright notice and license are kept.
