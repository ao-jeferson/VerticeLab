# VerticeLab — instruções de layout desktop

29/12/2026. Complemento do relatório mobile
(`relatorio-ux-mobile-2026-12-29.md`) e do TODO
(`todo-ux-ui-2026-12-29.md`). Mockups gerados nesta data: Início,
Operação, Configurações/Aparência e detalhe de app, em tela larga.

## Princípio

Desktop não é o mobile esticado. É a mesma casa com mais mesa:
navegação lateral, conteúdo em colunas, e o espaço extra usado para
contexto (gráficos, prévia, detalhe ao lado da lista), nunca para
empilhar mais cards na vertical.

## Estrutura

- **Barra lateral esquerda fina:** Início, Apps, Loja, Operação,
  Arquivos, Mais. Item ativo em romã, ícones com rótulo.
- **Topo:** busca global, estado do servidor resumido, sino de alertas
  agrupados, avatar/conta com Sair visível.
- **Início:** saudação curta, faixa de status de uma linha, grade de
  apps como protagonista no centro, coluna direita estreita com 2–3
  widgets curtos (o resumo lateral do CasaOS, que no mobile vira faixa
  horizontal). Wallpaper com véu escuro padrão.
- **Operação:** abas Containers, Rede, Discos, Histórico. Containers em
  tabela larga com busca, nome inteiro, imagem, portas, estado e ações
  rotuladas; painel direito com alertas agrupados e gráficos pequenos.
  Ação perigosa separada e com confirmação.
- **Configurações:** três colunas — navegação principal, menu por
  intenção (Conta e pessoas, Aparência, Acesso e domínio, Backup,
  Atualizações, Notificações, Tarefas agendadas, Avançado e perigo) e
  painel do item. Aparência com prévia ao vivo do Início ao lado dos
  controles, temas prontos e importar/exportar.
- **Detalhe do app:** cabeçalho com ícone, nome, estado e ações (Parar
  separado); abas Geral, Logs, Terminal, Config, Acesso; métricas e
  gráficos no centro, endereço/exposição/backup na coluna direita.
  Compose e .env editáveis com diff antes de aplicar.

## Regras

- Vidro fosco com opacidade e desfoque únicos em todas as telas,
  incluindo detalhe do app; véu sobre o wallpaper garante contraste.
- Nome de app nunca trunca; descrição em português ou escondida.
- Lista longa sempre com busca e ordenação; tabela só onde cabe.
- Salvar uma vez por formulário, barra de ações fixa; segredos em seção
  própria com trava.
- Estado indisponível discreto e explicado, sem card gigante vazio.
- Teclado: busca com atalho, navegação por setas na grade, Esc fecha
  diálogo. Terminal com teclas especiais visíveis também no desktop.

## Prova visual

Capturas desktop e mobile de cada tela, com dados reais e volumosos,
comparadas item a item com os mockups aprovados. Só chamar de fiel
depois da aprovação do dono no ambiente real.
