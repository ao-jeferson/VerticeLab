<div align="center">

# 🔺 VerticeLab

**Plataforma de Homelab 100% orientada a GitOps — unindo a experiência de loja do CasaOS / Cosmos com Git como fonte única da verdade.**

> *Projeto desenvolvido com o auxílio de Inteligência Artificial.*

![GitOps](https://img.shields.io/badge/GitOps-100%25-0D9488?style=for-the-badge&logo=git&logoColor=white)
![Svelte](https://img.shields.io/badge/Frontend-Svelte%20%2B%20Vite-FF3E00?style=for-the-badge&logo=svelte&logoColor=white)
![Docker](https://img.shields.io/badge/Containers-Docker%20%2B%20Komodo-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Traefik](https://img.shields.io/badge/Proxy-Traefik%20%2B%20Cloudflared-24A1C1?style=for-the-badge&logo=traefikproxy&logoColor=white)

</div>

---

## 💡 Motivação

Eu gosto muito da experiência visual e da praticidade de **loja de aplicativos** de plataformas como **CasaOS** e **Cosmos**, mas queria manter **GitOps como fonte da verdade** (versionamento, PRs, rollback e zero estado oculto no servidor).

O **VerticeLab** nasce dessa ideia: uma interface amigável com catálogo baseado no **[selfh.st/apps](https://selfh.st/apps/)** (ícones SVG via CDN, sem ocupar disco), onde cada app instalado é declarado em `stacks/` e sincronizado via **Komodo**.

---

## 📸 Prints do Painel (Desktop & Mobile)

| Desktop — Início (Escuro) | Desktop — GitOps |
| :---: | :---: |
| ![Desktop Início](docs/design/mockups/01-desktop-casa-escuro.svg) | ![Desktop GitOps](docs/design/mockups/02-desktop-gitops-escuro.svg) |

| Desktop — Operação | Desktop — Aparência & Papel de Parede |
| :---: | :---: |
| ![Desktop Operação](docs/design/mockups/03-desktop-operacao-escuro.svg) | ![Desktop Aparência](docs/design/mockups/05-desktop-aparencia-papel-de-parede.svg) |

| Mobile — Início | Mobile — GitOps |
| :---: | :---: |
| ![Mobile Início](docs/design/mockups/06-mobile-claro-carro.svg) | ![Mobile GitOps](docs/design/mockups/07-mobile-gitops-claro.svg) |

---

## ⚖️ Comparativo

| Recurso | **VerticeLab** | **CasaOS / reCasaOS** | **Cosmos** | **Atrio** | **HexCasa** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Experiência de Loja** | ✅ (`selfh.st/apps`) | ✅ | ✅ | ✅ | ✅ |
| **GitOps como fonte da verdade** | ✅ (100% Git + Komodo) | ❌ | ❌ | ❌ | ❌ |
| **Layout Mobile dedicado** | ✅ | Parcial | Parcial | Parcial | Parcial |
| **Temas, Blur & Papel de Parede** | ✅ | ✅ | ✅ | ❌ | ✅ |
| **Proxy + Túnel integrado** | ✅ (Traefik + Cloudflared) | Manual | ✅ (Nativo) | Manual | ✅ |
| **Backup deduplicado** | ✅ (Kopia) | ❌ | ❌ | ❌ | ✅ (ZFS) |

---

## ✨ Destaques

- **Painel Glassmorphic (Desktop & Mobile):** Interface em Svelte + Vite com temas **Claro/Escuro**, **5 cores de destaque**, **papéis de parede** personalizáveis, controle de **desfoque/transparência** e layout **Mobile dedicado**.
- **Motor GitOps (Komodo):** Único componente com acesso `rw` ao Docker socket; sincroniza o repositório Git e sobe/atualiza stacks automaticamente.
- **Catálogo & Ícones (`selfh.st/apps`):** Ícones vetoriais SVG carregados sob demanda via CDN (0 bytes em disco) + `lucide-svelte` para glyphicons.
- **Proxy & Túnel (Traefik + `cloudflared`):** Roteamento automático via *labels* Docker para wildcard `*.seudominio.com`.
- **Backup (Kopia) & Atualizações (Renovate):** Backups criptografados e deduplicados de `/srv/stacks/*/data` + Pull Requests automáticos para novas versões de imagens.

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
