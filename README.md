<div align="center">

# 🔺 VerticeLab

**Plataforma de Homelab 100% orientada a GitOps — inspirada no Cosmos OS / HexCasa, com painel glassmorphic dedicado para Desktop e Mobile.**

> *Projeto desenvolvido com o auxílio de Inteligência Artificial.*

![GitOps](https://img.shields.io/badge/GitOps-100%25-0D9488?style=for-the-badge&logo=git&logoColor=white)
![Svelte](https://img.shields.io/badge/Frontend-Svelte%20%2B%20Vite-FF3E00?style=for-the-badge&logo=svelte&logoColor=white)
![Docker](https://img.shields.io/badge/Containers-Docker%20%2B%20Komodo-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Traefik](https://img.shields.io/badge/Proxy-Traefik%20%2B%20Cloudflared-24A1C1?style=for-the-badge&logo=traefikproxy&logoColor=white)

</div>

---

## ✨ Destaques

- **Painel Glassmorphic (Desktop & Mobile):** Interface moderna em Svelte + Vite com temas **Claro/Escuro**, **5 cores de destaque**, **papéis de parede** personalizáveis, controle de **desfoque/transparência** e layout **Mobile dedicado** (navegação inferior e telas compactas).
- **Motor GitOps (Komodo):** Único componente com acesso `rw` ao Docker socket; sincroniza o repositório Git e sobe/atualiza stacks automaticamente.
- **Catálogo & Ícones (`selfh.st/apps`):** Ícones vetoriais SVG carregados sob demanda via CDN (0 bytes em disco) + `lucide-svelte` para glyphicons.
- **Proxy & Túnel (Traefik + `cloudflared`):** Roteamento automático via *labels* Docker para wildcard `*.seudominio.com`.
- **Backup (Kopia) & Atualizações (Renovate):** Backups criptografados e deduplicados de `/srv/stacks/*/data` + Pull Requests automáticos para novas versões de imagens.

---

## 🏗️ Arquitetura

| Camada | Tecnologia | Papel |
| :--- | :--- | :--- |
| **Frontend Admin** | Svelte 4 + Vite + `lucide-svelte` | Dashboard, GitOps, Operação, Aparência, UI Kit e Mobile Shell |
| **Backend / API** | `app/` & `backend-rs/` | API de catálogo, status e automação |
| **GitOps Engine** | Komodo | Sincronização Git -> Docker Compose |
| **Ingress** | Traefik + Cloudflare Tunnel | Exposição segura sem abrir portas no roteador |
| **Backups** | Kopia | Snapshots criptografados e deduplicados |

---

## 📁 Estrutura do Projeto

```text
VerticeLab/
├── frontend/              # Admin Template (Desktop + Mobile + UI Kit)
├── app/                   # Aplicação VerticeLab (FastAPI + Loja GitOps)
├── backend-rs/            # Backend em Rust
├── docs/                  # Documentação técnica e mockups de design
├── infra/                 # Stack base (Traefik, cloudflared, Komodo, Kopia)
├── stacks/                # Apps publicados via GitOps (1 pasta por app)
└── install.sh             # Bootstrap para Debian Minimal
```

---

## 🚀 Instalação Rápida

### 1. Servidor (Debian Minimal)
```bash
git clone git@github.com:ao-jeferson/VerticeLab.git
cd VerticeLab
cp infra/.env.example infra/.env
# Edite infra/.env com seu domínio, token do Cloudflare Tunnel e chaves
sudo bash install.sh
```

### 2. Desenvolvimento do Frontend
```bash
cd frontend
npm install
npm run dev
```
