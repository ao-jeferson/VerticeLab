# Arquitetura — VerticeLab v1

## Fluxo de Dados e Controle
```text
[ Usuário ]
     │
     ▼ (HTTPS via Cloudflare Access Zero Trust)
[ cloudflared ] ──► [ Traefik ]
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
  [ VerticeLab ]   [ Komodo ]      [ Apps (Stacks) ]
   (UI + Loja)    (Motor GitOps)
        │               ▲
        │ 1. git push   │ 2. Webhook / Sync
        └───────► [ GitHub Repo ]
```

## Controle do Socket Docker
- **`komodo-periphery`:** Único container com acesso **leitura/escrita (`rw`)** ao `/var/run/docker.sock`.
- **`traefik` e `verticelab-ui`:** Acesso **somente leitura (`:ro`)** ao `/var/run/docker.sock` (apenas para ler labels e status dos containers).
- **`cloudflared` e `kopia`:** Sem acesso ao socket Docker.

## Papel de Cada Componente
1. **VerticeLab UI (`app/`):** Lê o catálogo `selfh.st`, gera `stacks/<app>/docker-compose.yml` com labels padrão do Traefik e faz `git commit` + `git push`.
2. **Komodo (`infra/`):** Recebe o webhook do GitHub e executa `docker compose up -d` na stack alterada.
3. **Traefik (`infra/traefik/`):** Lê as labels do container e publica `https://<app>.${DOMAIN}`.
4. **Kopia (`infra/`):** Faz backup dos volumes persistentes em `/srv/stacks/*/data`.
