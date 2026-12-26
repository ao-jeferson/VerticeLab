# Guia de Produção — Etapas 1 a 5

## 1. Webhook GitHub → Komodo
1. Acesse `https://komodo.<dominio>` e adicione o repositório `VerticeLab` (com o `GITHUB_TOKEN`).
2. No GitHub (`Settings → Webhooks`), adicione a URL do Komodo com evento `Just the push event`.
3. A partir daí, todo `push` feito pela Loja GitOps do VerticeLab dispara o `docker compose up -d` automaticamente.

## 2. Segredos (`.env`) no Komodo
- Nunca versione senhas reais no Git.
- Cadastre as variáveis sensíveis diretamente na aba **Environment** de cada stack no Komodo (armazenadas criptografadas).

## 3. Explorador de Arquivos
- Em **Arquivos**, no menu do painel, só para administradores. Limites em `SECURITY.md`.

## 4. Cloudflare Access (Zero Trust)
- No painel da Cloudflare Zero Trust (`Access → Applications`), crie uma política protegendo:
  - `vertice.<dominio>`
  - `komodo.<dominio>`
  - `kopia.<dominio>`
- Restrinja o acesso ao seu e-mail (login via Google ou GitHub).

## 5. Backup no Kopia
- Acesse `https://kopia.<dominio>`.
- Crie o repositório de backup (Google Drive via rclone, S3 ou HD externo).
- A senha do repositório é outra, escolhida por você. Guarde-a fora do servidor: sem ela não há restauração.
- Agende snapshots diários da pasta `/data/stacks` (que mapeia `/srv/stacks`).

### Kopia: instalações anteriores
O Kopia passou a ler o login de `infra/kopia/htpasswd`, no lugar de `KOPIA_PASSWORD` no `infra/.env`. O container precisa ser recriado uma vez, e o painel faz isso sozinho.

**O que é preservado:** os backups (`/srv/backups`), a conexão com o repositório e as configurações (`/srv/stacks/kopia/config`) ficam em pastas do servidor. Recriar o container não os apaga. Um repositório criado em outra pasta de dentro do container se perde: confira o caminho na tela Repository antes de começar.

1. Atualize o código e rode `sudo bash install.sh`. Isso recria só o painel, que cria o `htpasswd`. O Kopia continua com o login antigo.
2. Veja se há um repositório conectado sem a senha dele guardada:

   ```bash
   docker exec verticelab-kopia ls /app/config
   ```

   - Sem `repository.config`: não há repositório conectado. Vá para o passo 4.
   - Com `repository.config` e `repository.config.kopia-password`: vá para o passo 4.
   - Só com `repository.config`: faça o passo 3. Nesse estado o Kopia não volta de nenhum reinício, nem do servidor.
3. Guarde a senha do repositório. É a que você escolheu ao criá-lo, não a do painel:

   ```bash
   docker exec verticelab-kopia cp /app/config/repository.config /app/config/copia.config
   NOME="$(docker exec verticelab-kopia sed -n 's/.*"hostname": "\(.*\)".*/\1/p' /app/config/copia.config)"
   docker exec -it verticelab-kopia kopia repository connect from-config --file=/app/config/copia.config --override-hostname="$NOME" --persist-credentials
   ```

   Com a senha errada, o Kopia desfaz a conexão. Repita só o último comando com a senha certa: a cópia continua lá. Não reinicie o Kopia antes de dar certo. O `NOME` mantém os agendamentos, que o Kopia liga ao nome da máquina.
4. Saia do painel e entre de novo com o administrador principal. O painel recria o Kopia em alguns segundos.
5. Abra o Kopia com o usuário `admin` e a senha do painel, e confira o repositório e os snapshots.

Se o passo 3 for necessário e não tiver sido feito, o painel não recria o Kopia e registra o motivo em `docker logs verticelab-ui`, em uma linha com `[senha]`. Se o Kopia já estiver caindo por isso, copie o `repository.config` e rode o comando em um container avulso:

```bash
sudo cp /srv/stacks/kopia/config/repository.config /srv/stacks/kopia/config/copia.config
NOME="$(sudo sed -n 's/.*"hostname": "\(.*\)".*/\1/p' /srv/stacks/kopia/config/copia.config)"
docker run --rm -it -v /srv/stacks/kopia/config:/app/config -v /srv/backups:/app/backups kopia/kopia:0.23.1 \
  repository connect from-config --file=/app/config/copia.config --override-hostname="$NOME" --persist-credentials
docker restart verticelab-kopia
```

## 6. Limite de pedidos e bloqueio por país
Na aba **Acesso** do painel lateral do app, só para administradores e apps com domínio.

- **Instalações anteriores:** depois de atualizar, reinicie o Traefik uma vez, com `docker restart verticelab-traefik`. Ele só lê o `traefik.yml` ao iniciar, e o bloqueio por país pelo túnel depende da versão nova.
- **Pelo túnel:** o país e o IP do visitante vêm da Cloudflare. Mantenha ligado o cabeçalho de localização (*IP Geolocation*).
- **Acesso direto:** o IP de cada visitante é consultado no GeoJS, um serviço externo. Se ele não responder, o acesso é recusado.
- Quem já tinha ligado o bloqueio no `/legado` deve salvar de novo na aba **Acesso**, para incluir a opção que faltava.

## 7. Atualizar o VerticeLab
Vale para instalações feitas pelo assistente. A versão em uso aparece na tela de login.

1. Se o Kopia tem um repositório conectado e a instalação é anterior à senha única, leia antes [Kopia: instalações anteriores](#kopia-instalações-anteriores).
2. Pelo painel, em Configurações > Servidor > Atualização do VerticeLab: o painel verifica as releases uma vez por semana e mostra a versão nova. Ao confirmar com a senha de administrador, ele copia o banco e os dados do painel, atualiza o clone (`git`) para a tag e recria só o container `verticelab-ui`. Se a versão nova não responder, volta sozinho à anterior, com o banco e os dados da cópia. As cópias ficam em `/srv/backups/verticelab-sistema`; as três últimas são mantidas.
   Só funciona em instalação feita por `git clone`, com o clone limpo, sem alterações locais. Instalações feitas pela pasta do release, sem Git, seguem pelo terminal, como abaixo.
   A primeira passagem para uma versão com esta tela é pelo terminal.

   Pelo terminal, na pasta do VerticeLab:

   ```bash
   sudo cp -p infra/.env ~/verticelab-env.bak
   git pull
   sudo bash install.sh
   ```

   O script recria o painel. Contas, configuração, apps e os dados em `/srv` são mantidos.
3. Com domínio, o painel recria o Traefik sozinho se `traefik.<domínio>` ainda abria sem login. Os apps ficam alguns segundos fora do ar. Confira que esse endereço não abre mais; se abrir, veja a linha com `[traefik]` em `docker logs verticelab-ui`.
4. Saia e entre de novo com o administrador principal.

**Da v3.5.0 ou anterior:** não há conversão automática. Aquela versão não tinha o assistente nem o banco do painel, e usava o Komodo em `latest`, que pode ser mais novo que o 1.19.5 fixado aqui e ter dados que ele não lê. Faça uma instalação nova, de preferência em outra máquina, e copie os dados dos apps de `/srv/stacks`.
