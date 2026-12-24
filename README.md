# VerticeLab

Plataforma de homelab inspirada na experiência do **Cosmos OS / HexCasa**, mas **100% orientada a GitOps**.

## Visão Geral
- **Interface Única (VerticeLab UI):** Catálogo de apps (`selfh.st`), monitoramento básico de containers e atalhos para manutenção.
- **Motor GitOps (Komodo):** Único componente com acesso `rw` ao Docker socket; sincroniza o repositório Git e sobe/atualiza stacks automaticamente.
- **Proxy & Túnel (Traefik + `cloudflared`):** Roteamento automático via *labels* Docker para wildcard `*.seudominio.com`.
- **Backup (Kopia):** Backup criptografado e deduplicado com UI web para os volumes em `/srv/stacks/*/data`.
- **Atualizações (Renovate):** Pull Requests automáticos no GitHub para novas versões de imagens.

## Estrutura do Projeto
```text
VerticeLab/
├── app/                   # Aplicação VerticeLab (FastAPI + UI Loja GitOps)
├── docs/                  # Documentação técnica e arquitetura
├── infra/                 # Stack base (Traefik, cloudflared, Komodo, Kopia, VerticeLab)
├── stacks/                # Apps publicados via GitOps (1 pasta por app)
└── install.sh             # Bootstrap para Debian Minimal
```

## Instalação Rápida (Debian Minimal)
```bash
git clone git@github.com:ao-jeferson/VerticeLab.git
cd VerticeLab
cp infra/.env.example infra/.env
# Edite infra/.env com seu domínio, token do Cloudflare Tunnel e chaves
sudo bash install.sh
```
