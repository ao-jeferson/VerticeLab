# Backlog: otimização do host

Lista de utilitários para administrar o servidor pelo painel, com o que já foi feito e o que falta. Atualizar esta página quando um item entrar na main.

Regras que valem para todos os itens:

- Ações fixas, sem comando livre. Pedir senha no que apaga ou interrompe.
- Nunca tocar em volumes nem em containers na limpeza.
- Registrar no `host-audit.jsonl`.
- Pré-visualizar antes de aplicar, quando a ação apaga algo.
- Testar primeiro na VM de testes. Nada de teste em servidor de uso.

## Itens pedidos

| # | Item | Estado | Onde (PR) | Falta |
|---|------|--------|-----------|-------|
| 1 | Otimizador do host (sugestões com aplicação confirmada) | Feito | #143 | Conferir na VM |
| 2 | Limpeza de discos | Feito | #145, #150 | Retenção de logs de 14 dias alinhada |
| 3 | Limpeza de imagens Docker | Feito | #145; tela de espaço do Docker (DockerSpaceModule) com "Ver imagens sem uso" | Conferir na VM |
| 4 | Unificar discos | Parcial | #149 (plano), #173 (mergerfs, sem formatar) | Teste com discos reais e reversão |
| 5 | Verificar metadados | Feito | #171 | Conferir na VM |
| 6 | Arquivos órfãos | Feito | #170 | Só pastas em `/srv/stacks`. Falta listar órfãos de volumes |
| 7 | File explorer | Feito | #148; seleção múltipla #176, copiar e mover #177, tamanho da pasta #178, duplicatas #180 | Conferir na VM |
| 8 | Atualizações de sistema no host | Parcial (depende de máquina real) | Atualizar host e reiniciar (#30), atualizações automáticas (#37) | Nunca testado em máquina real |

## Itens propostos

| Item | Estado | Observação |
|------|--------|-----------|
| Rotação de logs do journald e dos containers | Parcial | Tamanho mostrado em #147. Limpeza em #145 |
| Cache do apt e pacotes órfãos | Parcial | Cache do apt em #145. Pacotes órfãos não |
| Reinício pendente | Não feito | Ler o aviso do sistema, só leitura |
| Temporários antigos com lista antes de apagar | Parcial | Temporários > 10 dias em #145 |
| Duplicatas de arquivos | Feito | #180, só leitura, na pasta aberta |
| Serviços e timers com falha | Feito | Serviços com falha já apareciam; timers com falha em #179 |
| Validade de certificados e portas em escuta | Feito | #144, só leitura |
| Swap, memória e I/O no histórico | Feito | Swap e disco em #182 (memória já existia) |
| Verificação dos backups | Parcial | Backup em destino externo em #153. Falta alertar quando o último falhar |
| Resumo semanal do host por ntfy | Feito | #183, segunda a partir das 8h, pelos canais de aviso |
