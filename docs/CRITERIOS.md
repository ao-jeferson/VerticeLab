# Critérios de Organização — VerticeLab

## 1. Networks
- **`proxy` (externa):** Apenas o container principal do app que será exposto pelo Traefik entra nessa rede.
- **Rede interna da stack:** Bancos de dados (`postgres`, `redis`, `mongo`) ficam isolados na rede interna padrão do Compose — nunca na rede `proxy`.

## 2. Containers
- `container_name` padronizado: `<app>` para o serviço principal, `<app>-db` / `<app>-redis` para dependências.
- `restart: unless-stopped` por padrão; a Loja deixa trocar nas opções avançadas.
- `privileged`, `cap_add`, `devices`, rede `host` e pastas fora de `/srv/stacks/<app>` pedem confirmação e só administrador publica (`app/app_options.py`).
- Sem mapeamento `ports:` no host para apps web (o Traefik acessa direto via rede `proxy`).

## 3. Volumes
- Sempre *bind mount* em `/srv/stacks/<app>/...` (ex: `/srv/stacks/jellyfin/data`).
- As pastas que cada app usa dentro do container vêm do [verticelab-catalogo](https://github.com/ao-jeferson/verticelab-catalogo) (`volumes`); a regra que as liga a `/srv/stacks/<app>/<pasta>` está em `app/app_data.py`.
- Nunca usar volumes anônimos do Docker, garantindo que o **Kopia** faça backup de 100% dos dados olhando apenas para `/srv/stacks`.

## 4. Variáveis de Ambiente (`.env`)
- Na Loja, variáveis comuns vão para `environment:` no compose; as marcadas como Senha viram `${NOME:?...}` e o valor é gravado só no Stack do Komodo.
- A imagem, a porta e as pastas de um app vêm do [verticelab-catalogo](https://github.com/ao-jeferson/verticelab-catalogo). Para corrigir ou incluir um app, altere `fontes/` lá, não aqui. A Loja só mostra app com imagem confirmada no registro e compose pronto; os outros ficam fora: nunca usar `<app>:latest` como palpite.
- Segredos reais (senhas, tokens) ficam no **Komodo** (criptografados) ou em `.env` fora do Git.
- No Git vai apenas `.env.example` e variáveis não-sensíveis (`TZ`, `PUID`, `PGID`).
