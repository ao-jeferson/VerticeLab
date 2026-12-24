# Segurança

## Como reportar uma vulnerabilidade

Não abra issue pública para vulnerabilidades. Use o canal privado do GitHub:
aba **Security → Report a vulnerability** deste repositório.

Inclua: versão ou commit, passos para reproduzir e impacto esperado.
Resposta inicial é um esforço de boa vontade; o projeto ainda não tem SLA.

## Modelo de ameaça (leia antes de instalar)

- Acesso à interface do VerticeLab equivale, na prática, a controle do host:
  o backend monta o socket do Docker e o `/proc` do host.
- O terminal web por container é desligado por padrão (`TERMINAL_TOKEN` vazio).
- O dashboard do Traefik não fica mais em entrypoint inseguro, mas a rota
  `traefik.<domínio>` continua acessível pela borda. Proteja-a.
- O Kopia roda com `--insecure` (sem TLS) atrás do Traefik em HTTP.
  Só exponha depois de colocar autenticação forte na borda (Cloudflare Access)
  ou TLS na frente.
- O banco do Komodo (MongoDB) fica só na rede interna `komodo-internal`.

## Recomendações mínimas

- Proteja as rotas administrativas (VerticeLab, Komodo, Traefik, Kopia) com
  Cloudflare Access ou autenticação equivalente.
- Não versione `.env`. Use `infra/.env.example` como modelo.
- Troque a senha padrão do VerticeLab no primeiro acesso.
- Gere tokens com `openssl rand -hex 32`.

## Versões

Imagens ainda usam tags flutuantes (`latest`) em `infra/docker-compose.yml`
para cloudflared, Komodo Core/Periphery e Kopia. Fixar versões é pendência
conhecida antes de qualquer distribuição pública.
