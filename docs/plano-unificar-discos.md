# Unificar discos espalhados (cartão #8)

Decisão do Jeferson (29/12/2026): unificar os discos, com confirmação antes de mexer em cada passo. O backup também é ajustado para o novo layout.

## O que já existe na main
- `app/host_union.py`: conferência (`plan`), montagem e desmontagem com mergerfs (PRs 149, 173 e 338).
- Confirmação: o plano tem um token, e a montagem só roda se o token bater com o plano atual. Se o plano mudar, pede conferência de novo.
- Só administrador. A rota de montagem e a de desmontagem pedem a senha.
- Nada é formatado nem apagado. Os arquivos continuam em cada disco.
- Desfazer: `unmount` desmonta a união. Os volumes voltam a ficar como estavam.

## Primeira entrega (esta, só leitura)
- `GET /api/host/union/candidates`: lista os volumes do host e, para cada um, se pode entrar numa união e o motivo de recusa (fora de /srv e /mnt, sistema de arquivos não unido, somente leitura, já faz parte de uma união).
- Não monta, não desmonta, não grava nada.

## Lacunas para a segunda entrega (execução)
Antes de executar, faltam estas garantias pedidas no cartão e no combinado:
1. Recusar volume que já está numa união existente. Hoje `plan` só confere se o volume aparece em `branches`; não confere se ele já é fonte de outra união. (`candidates` já mostra o motivo; falta o `plan` recusar.)
2. Recusar explicitamente o disco do sistema. Hoje isso acontece por estar fora de /srv e /mnt, mas não há checagem própria pelo disco de `/`.
3. Confirmação que nomeie os discos: a tela deve mostrar os nomes dos discos e volumes no passo de confirmação, não só o caminho de destino.
4. Prova em job com discos de laço (loop devices): montar, conferir a união, desfazer, sem tocar em disco real.
5. Ajuste do backup para o novo layout (o cálculo de disco já conta todos os discos de uma união; falta provar em teste).

## Revisão
- Conferir a lista de candidatos no servidor real, só leitura, e comparar com o que o Jeferson espera.
- Só depois da segunda entrega: união real, com senha e confirmação, e sempre com backup verificado antes.
