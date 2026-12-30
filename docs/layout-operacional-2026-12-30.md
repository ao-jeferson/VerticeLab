# Layout operacional padrão — 2026-12-30

Decisão do dono: o VerticeLab abre, por padrão, no layout operacional
denso da imagem aprovada em 2026-12-30. Este documento é a referência
escrita desse padrão; os nomes e números da imagem são só mockup e nunca
devem ser copiados como dados.

## Desktop

- Topo em largura total: logo VerticeLab, selo HOMELAB, abas Visão
  Geral, Hosts, Contêineres, Armazenamento, Backups, Deploys, Logs e
  Configurações, busca “Buscar host, serviço, container...” com ⌘K,
  sino com contador de não lidas, atualizar, estado geral, data/hora
  com fuso e avatar com menu.
- Banner vermelho de alertas ativos agrupados, com resumo, até dois
  cartões, atalho para os demais, Ver detalhes, Ignorar tudo e fechar.
  Ignorar vale só para a sessão do navegador.
- Barra lateral com grupos Principal e Sistema, contadores reais de
  hosts e contêineres, ponto de alerta em Backups quando houver alerta
  de backup e cartão do host local no rodapé.
- Centro: título Visão Geral, subtítulo com contagem real, seletor
  24h/7d/30d, última atualização e Adicionar host para administrador.
- Cartões de host: local e servidores remotos do Komodo quando
  existirem. CPU, RAM e disco com percentual e barra/gráfico;
  temperatura, ventoinha, SMART e carga quando houver leitura;
  VMs, CTs e vCPU só quando houver fonte — hoje ficam vazios.
- Atividade da rede com download e upload reais; contêineres por host
  com execução, parada e falha quando a API informar.
- Coluna direita: Alertas com resolvidos da última semana quando houver
  histórico; Implantações recentes vindas de atividade real e commits
  do Git rotulados como registrados, sem selo de sucesso presumido;
  Backup e restauração com último, próximo agendado, última restauração
  registrada, fila e atalhos para a tela de backup.

## Celular

A mesma Visão Geral empilha em uma coluna: cabeçalho com marca, busca e
sino; banner de alertas; cartões e painéis em largura total; abas
inferiores Visão Geral, Apps, Loja, Operação e Mais.

## Vazio honesto

Sem serviço, sem sensor, sem segundo host, sem histórico ou sem backup
agendado, o painel mostra o espaço vazio e explica. Nunca inventar host,
IP, temperatura, SMART, VM, deploy, backup ou percentual.

## Funções preservadas

Apps (`gitops`), Loja (`loja`), Operação (`operacao`), Mais (`mais`) e
o Início antigo de apps e widgets (`inicio-apps`) continuam acessíveis
pelo avatar, pela busca geral, pela barra lateral e por Mais.
