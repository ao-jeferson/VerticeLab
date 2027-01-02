# Plano: unificar discos (backlog item 4)

Status: **plano, sem execução.** Nada aqui move, formata ou apaga dados. A execução depende de novo ok do Jeferson.

## Objetivo
Juntar em uma pasta só os volumes de disco que hoje ficam espalhados, sem formatar nenhum disco.

## Proposta aprovada (relatada pelo coordenador em 2026-12-28; confirmar com o Jeferson antes de executar)
- União dos discos de `/srv/dados` sem formatar, por ação fixa privilegiada.
- Ação só para administrador, com senha de administrador exigida a cada execução.
- Sem LVM, sem mergerfs, sem formatação.

## O que o painel já lê (sem mudança)
- `host_disks.physical_disks()`: discos físicos pelo `/sys`.
- `host_disks.host_volumes()`: volumes montados pelo mountinfo do PID 1.
- `host_disks.writable_volumes()`: volumes graváveis, com espaço usado e livre.
- `host_disks.storage()`: totais.

Isso já basta para o **passo 1 (plano de leitura)**: listar os volumes graváveis de `/srv/dados` e o espaço livre de cada um.

## Passos propostos (cada um depende de ok)
1. **Plano (só leitura).** Tela que mostra: pastas de `/srv/dados`, o disco de cada uma, espaço usado e livre, e quanto caberia em cada destino. Não altera nada.
2. **Checagem de pré-condição.** Confere que as pastas de origem não estão em uso por container e que o destino tem espaço para o total. Se falhar, para.
3. **Ação fixa privilegiada (depende de novo ok).** Move os dados com `rsync` para o destino e só então troca o caminho. Antes de apagar a origem, confirma por soma de verificação. Sem formatação.
4. **Reversão.** Se algo falhar, a origem fica intacta até a confirmação do passo 3.

## Regras
- Nunca formatar, nunca tocar em volumes de container nem em `/srv/backups`.
- Cada execução pede a senha de administrador de novo.
- Antes de qualquer execução real: backup do Kopia da pasta afetada e ok explícito do Jeferson.
- Fora do escopo: LVM, mergerfs ou qualquer formatação.

## O que falta
- Confirmar com o Jeferson a lista exata de pastas e discos de `/srv/dados`.
- Escrever o passo 1 (plano de leitura) como PR próprio.
- Decidir o passo 3 só depois do plano aprovado.
