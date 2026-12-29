# VerticeLab — relatório completo de UX mobile e proposta de módulos

29/12/2026, navegação somente leitura em vertice.cerbero.top (celular),
comparado aos mockups aprovados, ao Átrio (baseado no CasaOS-UI) e ao
reCasaOS (CasaOS mantido: arquivos/lixeira, SMB, terminal, editor de
compose/.env, deploy de app via git, backup com restore, alertas no
celular, RAID, VMs, frota, acesso remoto sem abrir porta).

## A descoberta central

O problema não é uma tela feia. É que **o mesmo assunto mora em 2–3
lugares com nomes diferentes**: Rede é dado real em Operação e diagrama
manual em Configurações; alertas vivem em Alertas, Histórico,
Notificações e widget; widgets se organizam no Organizar do Início e de
novo em Configurações; acesso remoto está partido entre Domínio e
chaves, Administração e Acesso do app; armazenamento é card no Início e
seção enterrada em Administração. No celular isso vira rolagem infinita
sem busca: Serviços tem 99 itens repetindo Grupo/Agrupar/Ocultar, Backup
lista 49 apps idênticos com a chave de recuperação no fim, Administração
junta desligar o servidor, reset, limpeza de Docker e notas de versão no
mesmo fluxo.

## Tela a tela (síntese)

- **Início:** métricas grandes + banner de alerta + widgets empurram os
  apps para baixo. Hierarquia invertida vs. aprovado.
- **Apps:** lista administrativa densa, descrições em inglês truncadas,
  vidro transparente demais sobre o wallpaper.
- **Loja:** filtros e parede de chips dominam a primeira tela; resíduo
  "$Carregando catálogo…"; selos técnicos competem com o nome.
- **Alertas:** histórico repetido sem agrupar; contradiz o Início.
- **Mais:** curto e limpo, mas "Usar tema claro" é ação imediata misturada
  à navegação e Sair sumiu para dentro da conta.
- **Operação:** 61 containers sem busca, ícones sem rótulo, parar colado
  em ações comuns, nomes de imagem quebrando no meio da palavra.
- **Arquivos:** presente, mas sem tamanho/data, ordenação ou prévia;
  busca cortada; pastas protegidas são linhas mortas sem explicação.
- **Histórico:** a tela mais bem resolvida; gráficos legíveis. Duplica
  alertas/atividades.
- **Configurações:** 12 abas sem hierarquia nem busca. Piores: Serviços
  (99 itens), Administração (tudo junto, perigo no fluxo), Domínio e
  chaves (salvar item a item, segredo misturado com config comum), Rede
  (overflow horizontal cortando a tela), Backup (chave enterrada),
  Usuários (criar domina, gerenciar some, senha mínima de 3).
- **Aparência:** wallpaper, desfoque, transparência, tema, ícones, cor de
  destaque e da fonte existem e o estado é coerente. Faltam: prévia ao
  vivo (a tela é opaca, só vê o efeito voltando), restaurar padrão,
  temas prontos e importar/exportar. Dois caminhos para tema claro.
- **Detalhe do app:** 10 abas roláveis com a última cortada, fundo preto
  opaco sem identidade, métricas "—" em cards grandes, logs com rolagem
  dupla, terminal sem teclas especiais no mobile.

## Widgets (está ruim mesmo)

19 tipos, mas: só largura total/metade, sem altura, sem arrastar,
reordenar por setinhas; organizar em diálogo separado sem ver o
resultado; duplicidade Organizar × Configurações > Widgets; Tarefas
duplicado no Início; Bloco de notas vazio ocupando uma tela; Serviço só
diz "Online". No CasaOS widget era resumo lateral secundário; aqui virou
coluna principal que expulsa os apps da primeira tela.

## O que se perdeu do Átrio/reCasaOS

Presente: arquivos, loja, widgets, busca, usuários, atualizações,
backup, notificações. Parcial: terminal (só do container, sem host),
rede, armazenamento (sem tela própria de discos), acesso remoto
(espalhado). Ausente: tarefas agendadas como módulo, lixeira de
arquivos, compartilhamentos SMB, editor de compose/.env como cidadão de
primeira classe, VMs, frota multi-máquina, temas prontos/importar.
O VerticeLab tem a mais: GitOps de verdade, histórico com gráficos,
operação detalhada de containers. A tese continua única; a casca é que
não acompanha.

## Proposta de divisão de módulos

Cinco módulos, um assunto, um lugar. Navegação inferior mobile:
**Início · Apps · Loja · Operação · Mais**.

1. **Início (casa):** grade de apps no topo; faixa compacta de status
   (uma linha: CPU, RAM, temp, alertas agrupados); no máximo 2–3
   widgets curtos escolhidos, editáveis no lugar (segurar e arrastar),
   sem diálogo separado. Widget vazio não ocupa tela: colapsa.
2. **Apps:** grade ou lista alternável, busca, estado legível; detalhe
   com 5 abas (Geral, Logs, Terminal, Config, Acesso) e o resto em
   "Avançado" recolhido. Compose/YAML e .env editáveis aqui, com diff
   antes de aplicar, porque Git é a fonte da verdade.
3. **Loja:** catálogo primeiro, filtro compacto recolhido, categorias
   traduzidas, sem selo técnico na cara.
4. **Operação (a máquina):** containers com busca, rede real,
   armazenamento com discos e pastas, histórico/gráficos, alertas
   agrupados, deploys. É o módulo de "está saudável?".
5. **Mais → Configurações por intenção, não por implementação:**
   - Conta e pessoas (conta, usuários, sessões, sair visível)
   - Aparência (com prévia ao vivo e temas prontos/importar/exportar)
   - Acesso e domínio (Cloudflare, certificados, portas, exposição por
     app, chaves — segredos em seção própria com trava)
   - Backup e restauração (chave de recuperação no topo, resumo +
     exceções em vez de 49 linhas)
   - Atualizações (apps, host e VerticeLab num lugar, versão atual→nova)
   - Notificações (canais e eventos; alertas moram em Operação)
   - Avançado e perigo (limpeza, reset, desligar: seção própria, com
     confirmação, longe do fluxo de leitura)
   - Tarefas agendadas (módulo novo: cron do sistema e dos apps)

Regras mobile que valem para tudo: busca em qualquer lista longa;
ação perigosa nunca colada em comum nem só-ícone sem rótulo; salvar uma
vez por formulário, com barra fixa; nada transborda na horizontal;
nome de app nunca trunca feio; estado indisponível é discreto e explica.

## A surpresa: o Início que os prints prometiam

Primeira tela do celular: wallpaper com véu, saudação curta, faixa de
status de uma linha, e a grade de apps ocupando o resto, ícones grandes
com nome inteiro e ponto de estado. Alertas viram um selo discreto na
faixa; tocar abre a lista agrupada. Widgets descem para uma faixa
horizontal rolável de cartões curtos abaixo dos apps, editável segurando
o dedo. É o CasaOS que você aprovou, com o GitOps que só o VerticeLab
tem por baixo. Nada de dashboard de monitoramento disfarçado de casa.
