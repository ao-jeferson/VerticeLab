# Terminal de hosts da tailnet

Configurações > Servidor > Terminal dos hosts da tailnet, só para
administrador.

## Como funciona

- O backend Rust lê os peers da LocalAPI do Tailscale do host do painel
  (`/var/run/tailscale/tailscaled.sock`, montado somente leitura no serviço
  `verticelab-rust`). Sem Tailscale no host, a tela mostra indisponível e
  nenhum host inventado.
- O navegador nunca informa o destino. Ele escolhe um peer pelo `id`; o
  servidor confere de novo o estado atual e só conecta em IP da tailnet
  (`100.64.0.0/10` ou `fd7a:115c:a1e0::/48`).
- Nenhuma porta nova é publicada. O terminal usa o WebSocket do painel e o
  SSH sai do container para o IP da tailnet do peer. Para isso, o host do
  painel precisa estar na tailnet e a rede do container precisa alcançar os
  IPs `100.x` pelo host.
- Usuário e porta SSH são configurados por host. A chave do painel é gerada
  (Ed25519) ou importada sem senha, fica em
  `/var/lib/verticelab/tailscale-terminal/ssh_key` com `0600`, e nunca sai
  pela API. A tela mostra só chave pública e impressão digital para instalar
  no `authorized_keys` de cada host.
- A senha do painel é pedida a cada abertura e a cada troca/remoção de
  chave, com limite de tentativas. Abertura recusada, abertura e encerramento
  entram no histórico de atividades e na lista de sessões recentes, sem
  comandos nem saída.
- SSH sem encaminhamento de agente/X11/portas, `BatchMode`,
  `IdentitiesOnly`, host key fixada no primeiro uso (`accept-new`) em
  `known_hosts` próprio. Se a chave do host mudar, a conexão falha até o
  operador conferir e limpar a linha correspondente.
- Limites: 30 minutos sem uso e 4 horas por sessão.

## Riscos e limites

- Terminal SSH é acesso total ao host escolhido com o usuário configurado.
  Trate a conta administradora do painel e o volume `verticelab-data` como
  equivalentes a essa chave.
- O socket da LocalAPI é uma interface privilegiada do Tailscale. O painel
  só chama `GET /localapi/v0/status`, mas quem comprometer o container do
  Rust ganha acesso ao socket montado. O container já tem o socket do Docker
  somente leitura; ainda assim, não exponha o painel sem autenticação forte.
- A primeira conexão fixa a host key (TOFU). Confira a impressão digital do
  host por outro caminho quando o risco importar.
- Tailscale SSH (o recurso do próprio Tailscale) não é usado: é SSH comum
  sobre a rede da tailnet, então cada host precisa de servidor SSH e da
  chave pública instalada.
