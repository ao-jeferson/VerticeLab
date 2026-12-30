# Login do painel pelo Authelia (SSO)

Desligado por padrão. Sem as duas condições abaixo, nada muda no servidor.

## Condições para a rota pelo domínio existir
- `DOMAIN` real (não `seudominio.com`).
- `VERTICELAB_SSO=1` no `infra/.env`.
- Um container com o middleware `authelia` ligado (confirmado pelo painel).
- `VERTICELAB_PROXY_SECRET` gerado no servidor (aparece só no `infra/.env`, nunca em log nem no diff de tela).

Se faltar qualquer uma, o compose não recebe `docker-compose.sso.yml`, e o painel fica como antes.

## Como ligar
1. Configure o domínio e ligue o Authelia pelo painel (como já é feito hoje).
2. No `infra/.env`, defina `VERTICELAB_SSO=1`.
3. Em Configurações, aplique a configuração. O painel mostra o diff antes de gravar.
4. Teste: pelo domínio, o login passa pelo Authelia. Pelo IP local, a senha local continua valendo.

## Como voltar atrás
1. No `infra/.env`, defina `VERTICELAB_SSO=0` (ou apague a linha).
2. Aplique a configuração. A rota pelo domínio some, e o painel volta a ser atendido como antes.
3. O IP direto nunca mudou, então não precisa de nada.

## Segurança
- O Traefik põe `X-VerticeLab-Proxy` com o segredo em cada pedido, e apaga `Remote-User` vindo de fora (`vl-proxy`). Só depois o Authelia preenche `Remote-User`. A ordem da cadeia não pode mudar.
- O backend só aceita `Remote-User` quando o segredo confere (comparação em tempo constante), e só para conta que já existe no painel.
- Pelo IP direto, os cabeçalhos são ignorados sempre.

## O que ainda não foi provado
- Fluxo completo com domínio real e Authelia de verdade: só se prova no servidor.
- Login por SAML (GitHub, Google, Microsoft): não começado.
