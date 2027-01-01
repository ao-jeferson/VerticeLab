# UI — Terminal dos hosts da tailnet (template preenchido)

## 1. Tela e módulo
- Tela: Configurações > Servidor > Terminal dos hosts da tailnet.
- Módulo dono: Mais-Configurações (HostModule, parte `servidor`).
- Já existe terminal de container no painel do app; aqui o assunto é outro:
  host da tailnet por SSH, junto dos servidores ligados. Não duplicar a aba
  de container.
- Mockup: layout operacional denso vigente; sem mockup novo aprovado.

## 2. Hierarquia
- Protagonista: lista real de hosts da tailnet com estado, endereço e ação.
- Secundário: chave pública do painel e sessões recentes.
- Não aparece: chave privada, destino digitado, comando ou saída registrados.

## 3. Dados e estados
- Fonte real: `GET /api/tailscale/hosts` (LocalAPI) e
  `GET /api/tailscale/sessions`.
- Vazio: nenhum host encontrado, explicado.
- Carregando: Loading discreto.
- Indisponível: mensagem do servidor, sem host inventado.
- Nome longo quebra com overflow-wrap; endereço e impressão digital também.

## 4. Mobile
- Lista empilha; botões com 44px; terminal com altura mínima menor e xterm.
- Esc fica para o terminal.

## 5. Desktop
- Formulários em grade; lista densa por host; busca do Ctrl+K encontra a seção.

## 6. Visual
- Painel sólido do tema, verde só para online, vermelho só para erro/remover.
- Textos novos em pt-BR, inglês e espanhol.

## 7. Segurança de uso
- Chave em seção própria, senha do painel para gerar/importar/remover e abrir.
- Remover chave separado e rotulado; destino nunca digitado.

## 8. Prova visual
- [ ] Captura mobile com dados reais
- [ ] Captura desktop com dados reais
- [ ] Comparação com o layout operacional
- [ ] Diferenças restantes nomeadas
- [ ] Dono aprovou no ambiente real
