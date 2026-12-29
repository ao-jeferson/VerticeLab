# Multihost e mapa de rede — plano curto

Pedido do Jeferson: ver containers de mais de um host no mesmo painel, e uma tela de
diagrama que desenhe os dispositivos da rede. Este documento cobre só o plano; cada parte
entra em PR pequena com o prefixo [Multihost] ou [Mapa] no título.

## O que já existe na main
- Servidores do Komodo: `GET/POST/DELETE /api/servidores` (app/komodo_setup.py). Cadastrar um
  outro periphery já é possível, com a mesma passkey do Komodo Core.
- Cadastro de aparelhos com dependência (modem → roteador → computador) em Configurações >
  Rede (app/network_diagram.py, frontend/src/lib/network-diagram.js). Quem desenha o mapa
  visual e o layout é a thread de diagramas; este plano não mexe nesses arquivos.

## Multihost
Princípio: o painel não ganha acesso ao Docker de outra máquina. Quem fala com os outros
hosts é o Komodo, que já tem o periphery de cada um. O painel só lê pela API do Komodo.

1. **Leitura (PR 1, [Multihost]):** containers de todos os servidores cadastrados, exceto o
   deste host, pela rota `ListAllDockerContainers` do Komodo. Só leitura, só administrador,
   sem IP nem endereço na resposta.
2. **Tela (PR 2, [Multihost]):** na tela de Apps/Containers, um seletor de host (Todos,
   Este host, e cada servidor). Containers remotos aparecem com o nome do host.
3. **Ações remotas (depois, com confirmação):** iniciar, parar e reiniciar pelo Komodo
   (`StartContainer`, `StopContainer`, `RestartContainer`). Não entram antes da leitura estar
   testada.

Fora do escopo por enquanto: lista de containers de host sem Komodo, cadastro de servidor
sem periphery, e instalar app em host remoto (já há o seletor de servidor na instalação).

## Regras
- Nada de IP real, domínio ou dado de servidor no repositório público; exemplos com
  `192.168.x.x` ou `exemplo.local`.
- Usuário comum não vê a rota (fica fechada por padrão, ver app/access.py).
- Se o Komodo estiver fora, a lista remota vazia com aviso; a lista local continua.

## Testes
- Unidade: normalização da resposta do Komodo (app/tests/test_multihost.py), sem rede.
- Na VM, se houver um segundo servidor de teste; se não houver, a entrega não fica bloqueada
  (regra do Jeferson de 2026-12-29).
