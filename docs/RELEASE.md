# Rotina de release

Para cada PR mergeado na `main`:

1. **README:** verificar se a mudança altera instalação, configuração, telas ou comandos. Se sim, atualizar `README.md` e `README.pt-BR.md` no mesmo PR, ou abrir um PR de documentação logo em seguida.
2. **CHANGELOG:** adicionar uma linha na versão em aberto, no topo do arquivo, na seção certa (Novidades, Correções, Alterações).

Para lançar uma versão:

1. **Candidata:** pôr `X.Y.Z-rc.N` em `VERSION`, no `app/version.py`. No topo do CHANGELOG, escrever o resumo, o que fazer antes de atualizar e as limitações.
2. **Conferência:** instalar a candidata em uma VM e seguir a lista da versão. Cada correção que mudar o que já foi conferido pede uma nova candidata.
3. **Lançamento:** com a conferência aprovada pelo Jeferson, trocar para `X.Y.Z`, pôr a data no título do CHANGELOG, atualizar `app/data/catalogo.json`, criar a tag anotada `vX.Y.Z` e publicar a release com o trecho do CHANGELOG.
4. **Arquivos:** ao publicar, o GitHub Actions ("Arquivos do release") anexa os `docker-compose` do VerticeLab e dos apps. Se faltar algum, rode o fluxo à mão com a tag.
5. **Depois:** abrir uma seção "Não lançado" no topo do CHANGELOG.

Versionamento: mudança incompatível em configuração ou dados = MAJOR; funcionalidade nova = MINOR; correção = PATCH.

## Conferência da 4.0.0

Marque só o que foi visto funcionando na candidata, com o Komodo real. Última rodada: 26/12/2026, na VM, no commit 52db0fa. A maior parte foi vista em commits pouco anteriores, a partir de 1c7c5e1.

### Na VM, só com o IP
- [ ] Instalação limpa pelo `install.sh`, incluindo a instalação do Docker, e assistente até o login.
- [x] Atualização de um commit anterior da `main`, com apps, contas e configuração preservados.
- [x] Loja: variável do tipo Senha chega ao container e não vai para o Git; publicar de novo com ela em branco mantém o valor.
- [x] Loja: pasta só de leitura, YAML com erro, imagem inexistente e aviso de pouco disco.
- [x] Loja: ícones, compose do catálogo e instalação de um app encontrado automaticamente, no commit 3b496eb.
- [x] Alist, aMuTorrent, Homepage e Vikunja instalam. Eles falhavam antes das correções.
- [x] Aria2 instala pela Loja e baixa arquivos, no commit a6ece19.
- [ ] Calibre abre pelo link do painel, em HTTPS, só com o IP.
- [x] Restauração interrompida e backup com aviso ficam registrados certos, no commit a6ece19.
- [x] Depois de restaurar com a versão, o app aparece com “imagem fixa” em Apps & GitOps, e “Voltar a atualizar” solta a imagem, no commit 78907cc.
- [x] Restaurar com e sem a versão do dia do backup, no commit 196de33.
- [ ] Trocar a versão de um app com dados em risco pede confirmação e mostra "atualizando" durante o deploy.
- [ ] Parar um app que tem verificação de saúde, como o Vaultwarden: ele aparece como parado, e Iniciar funciona.
- [x] Comparar versões e Reaplicar.
- [x] Remover um app com e sem apagar os dados, sem sobras em `/srv/stacks/stacks`.
- [x] Backup, restauração, restauração com troca de versão, agenda e painel reiniciado no meio da restauração.
- [x] Trocar a senha no painel e entrar com ela no Komodo e no Kopia.
- [x] Histórico, gráficos e regras de alerta continuam depois de reiniciar o painel. Um app parado gera aviso; um silenciado, não.
- [x] Arquivos: enviar e baixar.
- [x] Widgets: previsão real do tempo, e o bloco de notas continua depois de reiniciar o painel.
- [x] Usuário comum não altera apps nem servidor.

### Com um domínio de teste
- [ ] **Túnel da Cloudflare:** painel, Komodo, Kopia e um app abrem por HTTPS.
- [ ] **Conexão pelo assistente:** ao salvar o token, a página da Cloudflare mostra o túnel conectado. Um token de túnel apagado aparece como recusado.
- [ ] Ao concluir, o painel abre em `vertice.<domínio>`, na tela de login.
- [ ] **Acesso direto:** certificado do Let's Encrypt emitido, `http://` vai para `https://`, e o acesso por IP continua sem redirecionar.
- [ ] Um app publicado pela Loja responde em `<app>.<domínio>`, com o aviso de que não há tela de login.
- [ ] Aba Acesso: o limite de pedidos e o bloqueio por país valem, nos dois modos, sem tirar o app do ar.
- [ ] `traefik.<domínio>` não abre, nem em uma instalação atualizada, e as rotas dos apps continuam aparecendo no painel.

Sem esse teste, a 4.0.0 pode sair com o domínio marcado como experimental.

### Em aparelhos reais (não impede o lançamento)
- [ ] Sensores e SMART em um servidor físico.
- [ ] Instalar atualizações, reiniciar e desligar pelo painel.
- [ ] Painel em um iPhone e em um Android.
- [ ] Envio por Telegram, MQTT, Push e ntfy.
