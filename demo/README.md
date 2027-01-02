# Demo pública do VerticeLab

Um homelab fictício (`casa-demo`) para qualquer pessoa abrir o painel,
entrar com a conta pública e ver como o VerticeLab é — sem tocar em
nenhum servidor real.

- **Endereço:** https://demo.hadestech.com.br
- **Conta pública:** usuário `demo`, senha `demo1234` (somente leitura
  para a infraestrutura; widgets e layout são editáveis)
- **Reset:** tudo volta ao estado inicial a cada 6 horas.

## Como o isolamento funciona

```
visitante -> Cloudflare Tunnel -> Traefik (Orfeu) -> gateway -> painel
                                                        |          |
                                                   rede interna (sem saída)
                                                        |          |
                                                  demo-host    demo-postgres
                                               (Docker fictício)
```

- O painel é o VerticeLab de verdade (mesma imagem do produto), mas
  **sem socket do Docker, sem `/proc` e `/sys` do host e sem saída**
  para a internet ou para a rede local: ele vive numa rede Docker
  `internal: true` e conversa com o `demo-host`, um serviço Rust que
  finge a API do Docker Engine com containers, apps, estatísticas e
  logs inventados (endereços `.example`), além de gerar `/proc` e
  `/sys` simulados (CPU, memória, discos, sensores).
- O "host gerenciado" da demo é esse container pequeno e descartável,
  nunca a máquina que hospeda a demo. Parar/iniciar um app na demo só
  muda o estado em memória do `demo-host`.
- A conta pública tem papel `user`: pela regra de acesso do produto
  (`app/access_rules.json`), ela não instala, não para container, não
  vê segredos nem configurações de administrador. O administrador da
  demo tem senha aleatória gerada no seed e descartada — ninguém entra
  com ela.
- O **gateway** é o único serviço na rede do Traefik. Ele limita
  pedidos por IP (geral e login) e bloqueia o que uma conta
  compartilhada nunca deve fazer: trocar a senha, ligar 2FA, recuperar
  conta, mexer no assistente de instalação, integrações com segredo,
  widgets que buscam URL no servidor e terminal.
- Limites por container (CPU, memória, PIDs), `cap_drop: ALL`,
  `no-new-privileges`, painel com rootfs somente leitura e usuário
  sem privilégio. Nenhum segredo real entra na demo: a senha do
  Postgres é só da demo e o banco só existe na rede interna.
- Estado descartável: o reset apaga os volumes e sobe tudo de novo
  com o seed (contas, widgets, alertas encerrados, atividade e 7 dias
  de séries de métricas fictícias). Os alertas ativos nascem das
  condições do host fictício (um app parado, um sem responder à
  verificação de saúde).

## Peças

| Peça | Onde |
|---|---|
| Host fictício, gateway e seed (Rust) | `demo/src/` (`host.rs`, `gateway.rs`, `seed.rs`) |
| Compose da demo | `infra/demo/compose.yml` |
| Imagens GHCR | `ghcr.io/ao-jeferson/verticelab-panel:prod` e `ghcr.io/ao-jeferson/verticelab-demo:prod` (workflow `.github/workflows/demo.yml`) |
| Hospedagem | Orfeu, app `verticelab-demo` em `/srv/orfeu/apps/`, agente pull-only com health e rollback; reset por cron do usuário `orfeu` |

## Rodar localmente

```bash
docker network create proxy || true
docker compose -f infra/demo/compose.yml up -d --build
# gateway em http://127.0.0.1:8096 (conta demo / demo1234)
docker compose -f infra/demo/compose.yml down -v   # reset completo
```

Sem `--build`, o compose baixa as imagens `prod` do GHCR. Para testar
uma versão específica do painel, fixe `PANEL_IMAGE` com a tag
`sha-<commit>`; a imagem da demo segue `IMAGE_REF` (é o que o agente do
Orfeu injeta no deploy e no rollback do gateway).

## Rota pública (Cloudflare)

O subdomínio não tem wildcard: a rota é um *public hostname* do túnel
Cloudflare do Orfeu apontando para o Traefik, igual às outras:

- Zero Trust → Networks → Tunnels → `orfeu` → Public Hostnames →
  Add: `demo.hadestech.com.br` → `http://traefik:80`.

O Traefik roteia pelo `Host` para o gateway (label no compose).

---

# VerticeLab public demo (English summary)

A fictional homelab (`casa-demo`) anyone can open: sign in with the
public account `demo` / `demo1234` (read-only for infrastructure,
widgets and layout editable) and see the real VerticeLab panel. It
resets every 6 hours.

Isolation: the panel runs with no Docker socket, no host `/proc` or
`/sys`, and no egress (internal Docker network). It talks to
`demo-host`, a Rust service faking the Docker Engine API with invented
containers, apps, stats and logs (`.example` addresses) plus simulated
`/proc` and `/sys`. The managed "host" is that small disposable
container, never the machine hosting the demo. The public account has
the product's `user` role; the demo admin password is random and
discarded. Only the gateway sits on the Traefik network: it rate-limits
per IP and blocks shared-account abuse (password change, 2FA, recovery,
setup wizard, secret integrations, server-side-fetch widgets, terminal).
Per-container CPU/memory/PID limits, `cap_drop: ALL`,
`no-new-privileges`, read-only panel rootfs, no real secrets anywhere.
