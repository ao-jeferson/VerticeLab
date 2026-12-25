# Rotina de release

Para cada PR mergeado na `main`:

1. **README:** verificar se a mudança altera instalação, configuração, telas ou comandos. Se sim, atualizar `README.md` e `README.pt-BR.md` no mesmo PR, ou abrir um PR de documentação logo em seguida.
2. **CHANGELOG:** adicionar uma linha em `[Unreleased]`, na seção certa (Adicionado, Alterado, Corrigido, Removido).
3. **Release:** quando o usuário pedir uma versão, atualizar `VERSION` em `app/version.py`, mover `[Unreleased]` para `[X.Y.Z] - AAAA-MM-DD`, criar a tag `vX.Y.Z` e publicar com `gh release create vX.Y.Z --notes-file <trecho do CHANGELOG>`.

Versionamento: mudança incompatível em configuração ou dados = MAJOR; funcionalidade nova = MINOR; correção = PATCH.
