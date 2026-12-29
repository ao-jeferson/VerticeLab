Versão de organização interna e da tela de Servidor. Nada muda na instalação nem nos dados.

### Resumo
- **Servidor:** energia e atualização do VerticeLab em blocos com título e frase de apoio, no mesmo padrão das demais seções.
- **Início:** os atalhos do Início passam a vir do backend em Rust.
- **Barra lateral:** a versão some enquanto o host não responde, em vez de mostrar um valor antigo.
- **Apps:** o diagnóstico de app volta a funcionar (importação que faltava).
- **Widgets:** endereços informados passam por uma busca segura antes de serem usados.

### Antes de atualizar
- **Atualize pela tela Configurações > Servidor**, como nas versões anteriores. Não precisa de passo manual.
- **Quem está na 4.6.0 ou antes:** siga a instrução da 4.7.1 (atualização pelo terminal, uma vez).
- **Nada muda nos apps nem nos dados.** As rotas internas de `/api/host/*` foram reorganizadas, sem mudança de endereço para quem usa o painel.

### Limitações conhecidas
- **Não conferida numa VM:** esta versão não foi testada de ponta a ponta numa VM.
