# Guia de Produção — Etapas 1 a 5

## 1. Webhook GitHub → Komodo
1. Acesse `https://komodo.<dominio>` e adicione o repositório `VerticeLab` (com o `GITHUB_TOKEN`).
2. No GitHub (`Settings → Webhooks`), adicione a URL do Komodo com evento `Just the push event`.
3. A partir daí, todo `push` feito pela Loja GitOps do VerticeLab dispara o `docker compose up -d` automaticamente.

## 2. Segredos (`.env`) no Komodo
- Nunca versione senhas reais no Git.
- Cadastre as variáveis sensíveis diretamente na aba **Environment** de cada stack no Komodo (armazenadas criptografadas).

## 3. Explorador de Arquivos
- Disponível na aba **Arquivos** do VerticeLab UI (somente leitura segura em `/srv/stacks`).

## 4. Cloudflare Access (Zero Trust)
- No painel da Cloudflare Zero Trust (`Access → Applications`), crie uma política protegendo:
  - `vertice.<dominio>`
  - `komodo.<dominio>`
  - `traefik.<dominio>`
  - `kopia.<dominio>`
- Restrinja o acesso ao seu e-mail (login via Google ou GitHub).

## 5. Backup no Kopia
- Acesse `https://kopia.<dominio>`.
- Crie o repositório de backup (Google Drive via rclone, S3 ou HD externo).
- Agende snapshots diários da pasta `/data/stacks` (que mapeia `/srv/stacks`).
