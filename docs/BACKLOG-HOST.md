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
| 7 | File explorer | Parcial | #148 (conferência, só leitura); base em `arquivos.md` | Ampliar a tela Arquivos |
| 8 | Atualizações de sistema no host | Parcial | Atualizar host e reiniciar (#30), atualizações automáticas (#37) | Nunca testado em máquina real |

## Itens propostos

| Item | Estado | Observação |
|------|--------|-----------|
| Rotação de logs do journald e dos containers | Parcial | Tamanho mostrado em #147. Limpeza em #145 |
| Cache do apt e pacotes órfãos | Parcial | Cache do apt em #145. Pacotes órfãos não |
| Reinício pendente | Não feito | Ler o aviso do sistema, só leitura |
| Temporários antigos com lista antes de apagar | Parcial | Temporários > 10 dias em #145 |
| Duplicatas de arquivos | Não feito | Só listar; apagar com confirmação |
| Serviços e timers com falha | Parcial | Serviços com falha já aparecem em Serviços. Falta listar timers |
| Validade de certificados e portas em escuta | Feito | #144, só leitura |
| Swap, memória e I/O no histórico | Não feito | Precisa de coleta nova no host (hoje só CPU, memória e uptime) |
| Verificação dos backups | Parcial | Backup em destino externo em #153. Falta alertar quando o último falhar |
| Resumo semanal do host por ntfy | Não feito | Usar os alertas que já existem |
