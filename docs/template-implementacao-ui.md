# Template de implementação de UI — VerticeLab

Copie este arquivo para cada tela ou mudança visual, preencha ANTES de
codar e anexe ao PR. Tela sem template preenchido não entra.
Referências: `relatorio-ux-mobile-2026-12-29.md`,
`instrucoes-layout-desktop-2026-12-29.md`, `todo-ux-ui-2026-12-29.md`.

## 1. Tela e módulo
- Tela:
- Módulo dono (um só): Início / Apps / Loja / Operação / Mais-Configurações
- Este assunto já existe em outro lugar? Se sim, por que não reusar lá?
  (Regra: um assunto, um lugar. Duplicar exige justificativa escrita.)
- Mockup aprovado que esta tela segue (arquivo/link):

## 2. Hierarquia (o que domina)
- Protagonista da primeira tela (mobile e desktop):
- O que é secundário e onde fica (faixa, coluna, recolhido):
- O que NÃO pode aparecer nesta tela:

## 3. Dados e estados
- Fonte de dados real:
- Volume realista testado (ex.: 49 apps, 61 containers, 99 serviços):
- Estado vazio:
- Estado carregando:
- Estado indisponível/erro (discreto, explicado, sem card gigante):
- Nome longo, descrição longa, rota longa: como quebra sem truncar feio?

## 4. Mobile
- Primeira tela sem rolar mostra o protagonista? Sim/Não
- Alvos de toque ≥ 44px, ação perigosa separada da comum?
- Nada transborda na horizontal, nenhuma aba cortada sem indicação?
- Lista longa tem busca? Formulário salva uma vez, barra fixa?
- Teclado aberto cobre o quê? Terminal tem teclas especiais?

## 5. Desktop
- O espaço extra vira contexto ao lado (prévia, gráfico, detalhe),
  não pilha vertical maior?
- Tabela só onde cabe; busca e ordenação presentes?
- Atalhos: busca, setas na grade, Esc fecha diálogo?

## 6. Visual
- Wallpaper com véu, vidro fosco na opacidade/desfoque padrão do tema?
- Cor de destaque romã só onde importa; texto em português?
- Ícone com rótulo em ação importante; nada só-ícone sem nome?
- Tema claro e escuro conferidos?

## 7. Segurança de uso
- Ação destrutiva (parar, apagar, desligar, reset) isolada, rotulada e
  com confirmação proporcional ao dano?
- Segredo em seção própria com trava, nunca misturado com config comum?
- Salvar item a item proibido: um salvar por formulário?

## 8. Prova visual (portão de aceite)
- [ ] Captura mobile da tela com dados reais anexada ao PR
- [ ] Captura desktop da tela com dados reais anexada ao PR
- [ ] Comparação item a item com o mockup aprovado escrita no PR
- [ ] Diferenças restantes nomeadas, sem esconder
- [ ] Dono aprovou as capturas no ambiente real

Build verde e teste passando provam que o código roda.
Não provam que a tela parece com o aprovado. Sem captura, não é pronto.
