# Hosts, Periphery agent and host license

**English** · [Português abaixo](#hosts-agente-periphery-e-licença-de-hosts)

VerticeLab runs on a main host and can manage other hosts through the Komodo
Periphery agent on each of them. The panel only reaches a remote agent over
your tailnet (Tailscale): registration asks for a name and the tailnet
address only. The agent passkey stays on the remote host and never goes
through the panel, the Git repository or any log.

## Add a remote host (for example Orfeu next to Agamemnon)

On the remote host:

1. Install Tailscale, join the same tailnet and note the host address
   (`100.x.y.z` or its `*.ts.net` name).
2. Create `/srv/stacks/verticelab-periphery/` and copy
   `infra/periphery/docker-compose.yml` and `infra/periphery/update.sh`
   from this repository into it (`chmod +x update.sh`).
3. Create `.env` next to them, only on that host:

   ```env
   PERIPHERY_BIND_IP=100.x.y.z
   PERIPHERY_PASSKEY=<same passkey as Komodo Core on the main host>
   PERIPHERY_TAG=1.19.5
   ```

   `PERIPHERY_BIND_IP` is this host's tailnet IP, so port 8120 listens only
   inside the tailnet. `PERIPHERY_TAG` matches the Komodo Core version.
4. Run `docker compose up -d` in that folder.
5. Authorize the panel SSH key on this host (Settings > Hosts and terminal
   shows the public key) and set the SSH user there, if you want the panel
   to update the agent later.

On the main host, open **Settings > Hosts and terminal**, type the name and
the tailnet address, preview the versioned-file diff and confirm. The host
then shows status, apps, containers, CPU/RAM and the Periphery agent
version and health. Without a reading, those fields stay empty: nothing is
invented.

## Versioned host count (GitOps)

How many hosts are registered is versioned in the apps Git repository, in
`verticelab/hosts.json`: the count, each host's non-secret identity (name,
role, tailnet address and agent port), the plan and the limits. No secret
ever goes into that file; the panel refuses to read it back if a secret-like
key appears. Registration and license changes show the file diff before
applying, and the commit is pushed to the same repository as your apps, so
rebuilding the panel preserves the registration. Keep that repository
private, as with your app stacks.

## License: free up to 3 hosts, paid above

- **Free plan:** up to `free_limit` hosts (default **3**, counting the main
  host).
- **Paid plan:** above the free limit, with a configurable `paid_limit`
  (empty means unlimited). Any number of hosts is accepted when the
  configuration allows it.
- Hosts already registered **above** the current limit keep working exactly
  as before. Only registering a **new** host is blocked until the limit or
  plan is raised.
- Plan and limits are edited in Settings > Hosts and terminal and versioned
  in `verticelab/hosts.json`. There is no billing integration yet: the plan
  recorded there is the one the administrator declares.

## Updating the agent, with rollback

"Update agent" on a remote host asks for the panel password and runs one
fixed command over SSH on the tailnet: `update.sh <Komodo Core version>` on
that host. The script pulls and recreates **only** the Periphery container,
checks that it is running and answering on its tailnet port, and rolls back
to the previous image automatically if it does not respond. The result
(updated, unchanged, rolled back or error, with versions) is recorded in
the panel and shown next to the host. The main host's agent updates together
with the panel itself.

---

# Hosts, agente Periphery e licença de hosts

O VerticeLab roda num host principal e gerencia outros hosts pelo agente
Komodo Periphery de cada um. O painel só alcança o agente remoto pela sua
tailnet (Tailscale): o cadastro pede só nome e endereço da tailnet. A
passkey do agente fica no host remoto e nunca passa pelo painel, pelo
repositório Git ou por log algum.

## Adicionar um host remoto (exemplo: Orfeu junto do Agamemnon)

No host remoto:

1. Instale o Tailscale, entre na mesma tailnet e anote o endereço do host
   (`100.x.y.z` ou o nome `*.ts.net` dele).
2. Crie `/srv/stacks/verticelab-periphery/` e copie para lá
   `infra/periphery/docker-compose.yml` e `infra/periphery/update.sh`
   deste repositório (`chmod +x update.sh`).
3. Crie o `.env` ao lado, só neste host:

   ```env
   PERIPHERY_BIND_IP=100.x.y.z
   PERIPHERY_PASSKEY=<a mesma passkey do Komodo Core do host principal>
   PERIPHERY_TAG=1.19.5
   ```

   `PERIPHERY_BIND_IP` é o IP deste host na tailnet, então a porta 8120
   escuta só dentro da tailnet. `PERIPHERY_TAG` acompanha a versão do
   Komodo Core.
4. Rode `docker compose up -d` nessa pasta.
5. Autorize a chave SSH do painel neste host (Configurações > Hosts e
   terminal mostra a chave pública) e defina o usuário SSH lá, se quiser
   que o painel atualize o agente depois.

No host principal, abra **Configurações > Hosts e terminal**, digite nome e
endereço da tailnet, confira a prévia do diff do arquivo versionado e
confirme. O host passa a mostrar estado, apps, contêineres, CPU/RAM e
versão e saúde do agente Periphery. Sem leitura, esses campos ficam vazios:
nada é inventado.

## Quantidade de hosts versionada (GitOps)

Quantos hosts estão cadastrados fica versionado no repositório Git de apps,
em `verticelab/hosts.json`: a quantidade, a identidade não secreta de cada
host (nome, papel, endereço da tailnet e porta do agente), o plano e os
limites. Nenhum segredo entra nesse arquivo; o painel recusa lê-lo de volta
se aparecer uma chave com cara de segredo. Cadastro e mudança de licença
mostram o diff do arquivo antes de aplicar, e o commit vai para o mesmo
repositório dos seus apps, então reconstruir o painel preserva o cadastro.
Mantenha esse repositório privado, como o das stacks dos apps.

## Licença: gratuito até 3 hosts, pago acima

- **Plano gratuito:** até `free_limit` hosts (padrão **3**, contando o host
  principal).
- **Plano pago:** acima do limite gratuito, com `paid_limit` configurável
  (vazio é sem limite). Quantos hosts a configuração permitir, são aceitos.
- Hosts já cadastrados **acima** do limite atual continuam funcionando
  exatamente como antes. Só o cadastro de host **novo** fica bloqueado até
  aumentar o limite ou mudar o plano.
- Plano e limites são editados em Configurações > Hosts e terminal e
  versionados em `verticelab/hosts.json`. Ainda não há cobrança integrada:
  o plano registrado é o que o administrador declara.

## Atualizar o agente, com volta automática

"Atualizar agente" num host remoto pede a senha do painel e roda um único
comando fixo por SSH na tailnet: `update.sh <versão do Komodo Core>` naquele
host. O script baixa e recria **só** o contêiner do Periphery, confere se
ele está rodando e respondendo na porta da tailnet, e volta sozinho para a
imagem anterior se não responder. O resultado (atualizado, sem mudança,
voltou ou erro, com as versões) fica registrado no painel e aparece junto
do host. O agente do host principal atualiza junto com o próprio painel.
