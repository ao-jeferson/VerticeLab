Versão com o Início e a Loja mais completos, drift de apps, ferramentas integradas opcionais e a organização das Configurações por tema. Nada muda na instalação nem nos dados.

### Resumo
- **Início:** widget de tarefas de um projeto do Vikunja; altura salva por conta, com alça e rolagem; reposicionar com toque longo, lixeira e menu do botão direito.
- **Loja:** detalhes e instalação em uma página só; ícones nas stacks; estrela dentro do cartão.
- **Apps:** seção de drift no painel do app com três ações; ícones quadrados e maiores, com opção Discreto; tabela de pastas com ordenação clicável; restos de apps removidos ordenados por tamanho ou nome.
- **Configurações:** menu agrupado por tema; seção de credenciais; ferramentas integradas opcionais; visão geral com o layout do print.
- **Login:** pgAdmin com o e-mail do VerticeLab; Vikunja com conta pela API; o Authelia não bloqueia mais a instalação; o assistente da Loja usa o login do VerticeLab por padrão; o formulário do app publicado mostra o login atual.
- **Catálogo:** Vikunja e OpenTodo registrados como fontes oficiais.
- **Novidades:** Markdown seguro e cores no modal.
- **Portas:** as portas em escuta aparecem junto do container que as usa.

### Antes de atualizar
- **Atualize pela tela Configurações > Servidor**, como nas versões anteriores. Não precisa de passo manual.
- **Quem está na 4.6.0 ou antes:** siga a instrução da 4.7.1 (atualização pelo terminal, uma vez).
- **Nada muda nos apps nem nos dados.** As rotas internas foram reorganizadas, sem mudança de endereço para quem usa o painel.

### Limitações conhecidas
- **Não conferida numa VM:** a atualização pela tela, a Loja e o drift seguem sem teste de ponta a ponta numa VM.
- **Integrações com serviço real:** Vikunja, cotações e demais integrações foram testadas com API simulada, não com o serviço real.
- **Notificações:** o novo layout (PR #296) não entra nesta versão.

