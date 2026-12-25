# Quadro de trabalho do VerticeLab

Quadro em arquivo, versionado junto com o código. Cada item tem uma linha; detalhes
ficam no commit ou no `TODO.md`. Para mover um item, edite a coluna dele.

Atualizado em 25/12/2026 (stacks e canais de notificação incluídos).

## Backlog

- [ ] **SSO (login único) entre VerticeLab, Komodo e Kopia.** Komodo aceita OIDC; Kopia não aceita.
      Exige o VerticeLab virar provedor OIDC, fora do escopo atual. Ver a opção 2 da conversa de unificação de logins.
- [ ] **Senha do repositório Kopia separada.** Quando o repositório de backup for conectado, ele precisa
      de senha própria (criptografia dos dados). Nunca reutilizar a senha de login, e nunca trocá-la por causa de login.
- [ ] **Senha do Kopia exposta no `docker inspect`.** Hoje `--server-password` vai na linha de comando do
      container. Avaliar um jeito de passar a senha sem ficar visível.
- [ ] **TLS entre o Traefik e o Kopia.** Hoje o trecho é HTTP (`--insecure`), com os riscos descritos no `SECURITY.md`.
      Remover exige certificado próprio no Kopia e o Traefik configurado para confiar nele.
- [ ] **Assistente de primeiro uso (opção C).** O `install.sh` gera segredos e pergunta só o que não dá para
      inventar (domínio, repositório, tokens); a primeira abertura da UI cria o admin e guia o resto.

- [ ] **Stacks com rede compartilhada (ex.: `arr`).** Agrupar containers em Configurações vira uma stack: cria uma rede Docker
      própria e conecta os containers a ela, para que se comuniquem pelo nome.
- [ ] **Canais de notificação: Telegram, MQTT e Push.** Configurados em Configurações, com teste de envio por canal e alertas
      reais do painel (disco, memória, temperatura, containers parados, serviços fora do ar).

## Em andamento

- [ ] **Unificar senha do admin do VerticeLab com Komodo e Kopia (opção 1).**
  - Komodo: `UpdateUserPassword` (campo `password`) e `CreateApiKey` (campo `name`) confirmados na API
    v1.19.5 da VM de teste. Falta implementar a sincronização e guardar a API key.
  - Kopia: a senha de login é um parâmetro de linha de comando, então sincronizar exige recriar o container.
    Mecanismo ainda não decidido.

## Concluído

- [x] Publicação pela Loja: a API gera o compose, mostra antes e publica no Git só com confirmação (`d708f2b`).
- [x] Komodo com `KOMODO_LOCAL_AUTH=true`, sem reinício em loop (`de8c85a`).
- [x] Clone de repositório Git vazio na publicação (`de8c85a`).
- [x] Teste ponta a ponta de publicação numa VM Debian 13 limpa (`vmDebian`): commit gerado no remoto de teste.
