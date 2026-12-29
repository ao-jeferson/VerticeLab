# VerticeLab — regras para agentes de código

## Layout é regra, não sugestão
Antes de implementar ou alterar qualquer tela, leia e siga:
- `docs/relatorio-ux-mobile-2026-12-29.md` (diagnóstico e proposta de módulos)
- `docs/instrucoes-layout-desktop-2026-12-29.md` (desktop)
- `docs/todo-ux-ui-2026-12-29.md` (checklist priorizado)
- `docs/template-implementacao-ui.md` (preencha antes de codar)

Regras que não se negociam:
1. Cinco módulos, um assunto um lugar: Início, Apps, Loja, Operação,
   Mais/Configurações. Se o assunto já existe em outro módulo, reuse lá.
   Duplicar exige justificativa escrita no PR.
2. Início é casa: grade de apps protagonista, faixa de status de uma
   linha, no máximo 2–3 widgets curtos. Nada de dashboard de monitoramento
   disfarçado de home.
3. Widgets editáveis no lugar (segurar, arrastar, redimensionar), sem
   diálogo separado de organizar. Widget vazio recolhe.
4. Vidro fosco com opacidade/desfoque únicos do tema em todas as telas,
   véu sobre o wallpaper. Texto em português, nome de app nunca truncado.
5. Lista longa tem busca. Formulário salva uma vez, barra fixa.
   Ação perigosa separada da comum, rotulada, com confirmação.
   Nada só-ícone sem nome em ação importante.
6. Desktop não é mobile esticado: barra lateral, espaço extra vira
   contexto ao lado (prévia, gráfico, detalhe), nunca pilha maior.
7. Estado vazio/carregando/indisponível discreto e explicado.

## Prova visual é o portão de aceite
Build verde e teste passando provam que o código roda, não que a tela
parece com o aprovado. Todo PR de UI anexa captura mobile e desktop com
dados reais e volumosos, comparação item a item com o mockup aprovado e
as diferenças restantes nomeadas. Sem captura, não chame de pronto.
A aprovação final é do dono, no ambiente real dele.

## Fluxo de trabalho
- Implemente em branch, abra PR, não faça merge sem aprovação do dono.
- PR segue `.github/pull_request_template.md`.
- Não invente catálogo nem tag de imagem: siga `docs/CRITERIOS.md`.
- Git é a fonte da verdade; compose e .env editáveis mostram diff antes
  de aplicar.
