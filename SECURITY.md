# Segurança

## Como reportar uma vulnerabilidade

Não abra issue pública para vulnerabilidades. Use o canal privado do GitHub:
aba **Security → Report a vulnerability** deste repositório.

Inclua: versão ou commit, passos para reproduzir e impacto esperado.
Resposta inicial é um esforço de boa vontade; o projeto ainda não tem SLA.

## Modelo de ameaça (leia antes de instalar)

- Acesso à interface do VerticeLab equivale, na prática, a controle do host:
  o backend monta o socket do Docker e o `/proc` do host.
- O nome do host vem do daemon do Docker e as temperaturas vêm do `/sys` que o Docker já
  expõe somente leitura. Para o resto, o painel cria containers auxiliares de vida curta
  (`app/host_helper.py`), sem rede e só com o acesso de cada operação, em vez de manter
  privilégio permanente no container exposto na rede.
  A ocupação dos discos monta `/` somente leitura no auxiliar. O SMART recebe um disco por
  vez, com `SYS_RAWIO` (SATA e USB) ou `SYS_ADMIN` (NVMe). Só administradores iniciam testes.
- O terminal de um container dá acesso total a ele e aos dados dele. Só administradores abrem,
  digitando a própria senha a cada vez. Os containers do VerticeLab ficam de fora. Ele fecha
  após 15 minutos sem uso ou quando a sessão do painel termina. Quem abriu, o container e a
  hora ficam em `host-audit.jsonl`; os comandos digitados não são gravados, porque podem
  conter senhas. O antigo `TERMINAL_TOKEN` não é mais usado.
- O dashboard do Traefik fica desligado, porque não tem login. O painel lê a lista de rotas
  pela porta 8080 do container, que não é publicada. Os apps na rede Docker `proxy` alcançam
  essa lista, só para leitura.
- O Kopia roda com `--insecure`, ou seja, em HTTP. Veja a seção "Kopia sem TLS próprio".
- O banco do Komodo (MongoDB) fica só na rede interna `komodo-internal`.

## Administração do servidor

Configurações → Administração muda o nome e o fuso, atualiza os pacotes, reinicia e
desliga o servidor. Para isso, o painel cria pelo socket do Docker um container
auxiliar privilegiado, que entra no sistema do host como root, roda um comando fixo e
é removido. Não há privilégio novo permanente: o socket já permitia isso.

- Só administradores usam. Atualizar, reiniciar e desligar pedem a senha de novo.
- **União de volumes (mergerfs), novo privilégio:** criar e desfazer uma união montam ou
  desmontam um ponto em `/srv` ou `/mnt` no host, e gravam ou tiram a linha dele em
  `/etc/fstab`. Os comandos são fixos; o destino e os volumes são validados antes e
  passados como argumento. Cada ação pede a senha do administrador e fica em
  `host-audit.jsonl`. Não formata nem apaga disco, e recusa o sistema (`/`), volumes
  somente leitura e volumes de outro sistema de arquivos. O mergerfs precisa estar
  instalado no host. Na escrita do fstab, um erro manual pode impedir o servidor de subir.
- Administradores também leem os logs do sistema, que podem conter dados sensíveis, e
  reiniciam serviços, menos Docker, rede e os internos do systemd.
- A API não aceita comandos livres. Nome e fuso são validados e passados como argumento.
- Cada pedido fica em `host-audit.jsonl`, no volume `verticelab-data`. Quem controla o
  painel ou o host pode alterar esse arquivo; ele não serve como prova contra invasão.
- **Quem obtém a senha de um administrador pode desligar o servidor.** No modo só por IP
  a senha trafega em HTTP: use na rede local ou por VPN.

## Arquivos do servidor

A tela Arquivos lista, lê, grava, envia, baixa, renomeia e apaga arquivos do host. Só
administradores usam.

- **O que alcança:** `/srv/stacks`, onde ficam os dados dos apps. Um administrador pode
  liberar outras pastas, com a senha, dentro de `/srv`, `/opt`, `/mnt` e `/media`, porque os
  dados dos apps nem sempre ficam em `/srv/stacks`. Sistema, Docker e contas (`/etc`,
  `/var`, `/root`, `/home`) ficam sempre de fora.
- **O que fica protegido** mesmo dentro de uma pasta liberada: a pasta da instalação do
  VerticeLab (com o `infra/.env`), os dados do Komodo e do Kopia, `/srv/backups`, arquivos
  `.env`, `.git`, `.ssh`, chaves e certificados. A proteção é por nome e local: um segredo
  dentro de outro arquivo, como um `config.yml`, aparece normalmente.
- **Links simbólicos não são seguidos** em nenhuma parte do caminho.
- O painel não monta essas pastas. Cada operação cria um container auxiliar sem rede, com
  acesso somente leitura para ler, que roda um programa fixo e é removido.
- O editor abre até 1 MB e avisa antes de gravar por cima de uma mudança feita por fora.
- O envio aceita até 1 GB por arquivo, só substitui depois de confirmação e não deixa metade
  de um arquivo se for interrompido. Atrás do Cloudflare vale também o limite de envio dele.
- Apagar não tem volta e pede confirmação; em pastas, o nome digitado. Pastas com um disco
  montado, uma pasta liberada ou dados da plataforma dentro são recusadas.
- Um arquivo do servidor nunca é aberto como página do painel: baixa como anexo, e a prévia
  só mostra JPG, PNG, GIF e WebP, conferidos pelo conteúdo.
- O que é criado, alterado, baixado, apagado ou recusado fica em `host-audit.jsonl`, sem o conteúdo.

## Recomendações mínimas

- Proteja as rotas administrativas (VerticeLab, Komodo, Kopia) com
  Cloudflare Access ou autenticação equivalente.
- Não versione `.env`. Use `infra/.env.example` como modelo.
- Troque a senha padrão do VerticeLab no primeiro acesso.
- Gere tokens com `openssl rand -hex 32`.

## Backup dos apps

- O painel roda o Kopia em containers auxiliares sem rede, que montam só as pastas do app
  e a do destino. O servidor do Kopia não muda: continua sem porta no host e vendo
  `/srv/stacks` somente leitura.
- As cópias são criptografadas. A chave fica em `app-backups.json`, no volume
  `verticelab-data`, com permissão 600. Quem controla o painel ou o host a lê.
  **Guarde a chave fora do servidor:** sem ela as cópias não abrem.
- Restaurar e mostrar a chave pedem a senha do administrador.
- O destino padrão, `/srv/backups`, costuma ficar no mesmo disco dos apps e não protege
  contra a perda dele. O painel avisa quando é esse o caso.
- O Kopia não guarda ACLs nem atributos estendidos. Dono, grupo, permissões e datas voltam.

## Atualização dos apps

- O painel consulta os registros das imagens em uso (Docker Hub, ghcr.io e outros), sem login
  e só para leitura. O registro fica sabendo quais imagens o servidor usa.
- A versão nova vai para o Git com o digest da imagem, então o commit diz exatamente o que roda.
- O painel confere se o app abre, não se a imagem é confiável. O automático vem desligado:
  quem liga aceita o que o autor do app publicar.

## Kopia sem TLS próprio

`--insecure` desliga o TLS do servidor Kopia, não a senha: sem usuário e senha
a resposta continua sendo HTTP 401. A opção fica porque o TLS termina antes dele,
na Cloudflare (modo túnel) ou no Traefik (modo direto), e o container não publica
porta no host. Sem ela e sem certificado próprio, o Kopia não inicia.

O que isso implica:

- **Só use atrás de autenticação forte** (Cloudflare Access ou equivalente). Quem
  passa pelo login do Kopia controla os backups e lê `/srv/stacks`.
- O trecho entre o Traefik e o Kopia é HTTP na rede Docker `proxy`. Os apps
  ligados a essa rede alcançam o Kopia direto, sem passar pela autenticação da
  borda; ali a única barreira é a senha do Kopia.
- O Komodo e o Kopia usam a senha do administrador principal do VerticeLab. Quem
  descobre uma entra nos três, então use uma senha longa. O Kopia guarda só o hash,
  em `infra/kopia/htpasswd`; ela não vai para o `.env` nem para a linha de comando.
- A senha do repositório de backup fica em `/srv/stacks/kopia/config`, legível só pelo
  root, para o Kopia reabrir o repositório depois de um reinício.
- No modo só por IP (sem domínio), o painel (8000), o Komodo (9120) e os apps
  publicados usam HTTP puro, e os apps ficam sem a tela de login do Authelia. Use na
  rede local ou por VPN e não libere essas portas no roteador. O Docker publica portas
  sem passar pelas regras do `ufw`.
- Não publique a porta 51515 no host: a senha trafegaria em texto puro.
- Clientes Kopia de outras máquinas não conectam neste modo, porque o servidor
  de repositório exige TLS. O uso previsto é só a interface web.

## Versões

As imagens de `infra/docker-compose.yml` não usam `latest`. cloudflared, Komodo
Core/Periphery e Kopia estão fixados em versão exata. Traefik, Postgres e MongoDB
seguem uma linha (`v3.6`, `16-alpine`, `7`) e recebem correções dentro dela.
Atualize por pull request, com o Core e o Periphery do Komodo sempre juntos.

### Token da API da Cloudflare
É opcional e só serve para o painel criar o endereço dos apps. Fica no banco de configuração do servidor, sem criptografia, e a API do painel nunca o devolve. Use um token próprio, só com a permissão do túnel e com a zona do seu domínio. Para revogar, apague em Configurações > Variáveis e também na Cloudflare.
