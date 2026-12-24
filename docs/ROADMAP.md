# Roadmap — VerticeLab

## v1.0.0 (Concluída)
- Infra base (`Traefik + cloudflared + Komodo + Kopia + VerticeLab UI`).
- Loja GitOps com catálogo `selfh.st` + `git push`.

## v1.1.0 (Concluída)
- Métricas do sistema (CPU Load, RAM, Disco).
- Visualizador de logs por container e rotas ativas do Traefik.
- Política de versionamento SemVer.

## v1.2.0 (Atual)
- Explorador de arquivos estilo Atrio (`/srv/stacks`).
- Página de Administração com status das integrações e checklist de produção.

## v1.3.0 (Próxima)
- Envio de variáveis `.env` direto para a API do Komodo na publicação.
- Templates completos (multi-container com Postgres/Redis) na Loja GitOps.

## v2.0.0 (Produto Final)
- Histórico de deploys do Komodo integrado dentro do Command Deck.
- Terminal web por container (estilo HexCasa) e multi-nó (gerenciar `caronte` + novos servidores).
