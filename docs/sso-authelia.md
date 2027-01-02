# Login único (SSO) com Authelia

Um login só, pelo Authelia, para o painel e para os apps protegidos.
Desligado por padrão: sem domínio real e sem `VERTICELAB_SSO=1`, nada muda
no servidor e o painel segue com a senha local. Pelo IP local, a senha
local continua valendo sempre, mesmo com o SSO ligado.

## Como ligar (pelo painel)

1. Configure um domínio real (Configurações › Rede e domínio).
2. Entre no painel com a senha local uma vez: é nesse login (ou na troca de
   senha, ou na criação da conta) que cada conta ganha o hash no formato do
   Authelia. A senha em texto nunca é guardada.
3. Abra Configurações › Login único (SSO), confira o estado e o plano
   (diff com segredos e hashes mascarados) e clique em **Aplicar
   configuração**, confirmando. Isso grava só:
   - `/srv/stacks/authelia/authelia/configuration.yml`
   - `/srv/stacks/authelia/authelia/users_database.yml`
   - os segredos que faltam no `infra/.env` (`AUTHELIA_*` e
     `VERTICELAB_PROXY_SECRET`, gerados no servidor, nunca mostrados).
   Aplicar **não** liga o SSO do painel sozinho.
4. Instale o Authelia pela Loja (ou reinicie, se já estiver instalado). Ao
   publicar, ele nasce em `auth.<domínio>`, na rede `proxy`, montando
   `/srv/stacks/authelia/authelia` em `/etc/authelia` e criando o
   middleware `authelia@docker` (forwardAuth para
   `http://authelia:9091/api/authz/forward-auth`, com `Remote-User`,
   `Remote-Groups`, `Remote-Email` e `Remote-Name`). Ele nunca passa pelo
   próprio middleware. Confira o login em `auth.<domínio>` com o mesmo
   usuário e senha do painel.
5. Para o painel pelo domínio pedir o Authelia: defina `VERTICELAB_SSO=1`
   no `infra/.env` e aplique a configuração do painel (recria o painel com
   a rota `docker-compose.sso.yml`: `vl-proxy` põe o segredo e apaga
   `Remote-User` vindo de fora, depois `authelia@docker` preenche a
   identidade; a ordem da cadeia não pode mudar).
6. Proteja cada app no detalhe ou na instalação, escolhendo o login do
   Authelia. Apps novos já nascem com `auth_mode=auth` (middleware
   `authelia@docker`); se o Authelia estiver desligado na instalação, o
   app sai sem a proteção, com aviso, em vez de quebrar.

Sem domínio, instalar o Authelia não cria rota nem middleware: ele abre
pela porta local como qualquer app, e nada é forçado.

## Como voltar atrás

1. No `infra/.env`, defina `VERTICELAB_SSO=0` (ou apague a linha).
2. Aplique a configuração do painel. A rota pelo domínio com Authelia
   some e o painel volta a ser atendido como antes.
3. O IP direto nunca mudou, então não precisa de nada. Os apps protegidos
   continuam pedindo o Authelia até você trocar o acesso deles para
   público no detalhe de cada app.

## Segurança

- O backend só aceita `Remote-User` quando o segredo do Traefik
  (`X-VerticeLab-Proxy`) confere em tempo constante, com domínio e SSO
  ligado, e só para conta que já existe no painel. Pelo IP direto, os
  cabeçalhos são ignorados sempre.
- Segredo nunca aparece em tela, log, diff ou PR: o plano mostra só os
  nomes das chaves novas e mascara segredos e hashes.
- Aplicar só grava dentro do diretório do Authelia
  (`VL_AUTHELIA_DIR`, padrão `/srv/stacks/authelia/authelia`) e no
  `infra/.env`, com recusa de `..`, caminho relativo e arquivo symlink.
  O compose monta só `/srv/stacks/authelia` nos serviços do painel, não
  `/srv/stacks` inteiro.
- `VL_AUTHELIA_APPLY=1` vem ligado no compose do painel (Python e Rust);
  com ele desligado, aplicar responde 403 e nada é alterado.

## O que ainda não foi provado

- Fluxo completo com domínio real e Authelia de verdade (login em
  `auth.<domínio>`, cookie de sessão, app protegido): só se prova no
  servidor, com o domínio do dono.
- Login por SAML (GitHub, Google, Microsoft): não começado.
