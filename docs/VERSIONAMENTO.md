# Política de Versionamento — VerticeLab

O **VerticeLab** segue **Semantic Versioning (SemVer)** (`vMAJOR.MINOR.PATCH`) combinado com **Conventional Commits**:

- **`MAJOR` (`v2.0.0`):** Mudanças incompatíveis na arquitetura, estrutura de pastas `/srv/stacks` ou API.
- **`MINOR` (`v1.1.0`):** Novos recursos compatíveis (ex: métricas do sistema, visualizador de logs, file manager).
- **`PATCH` (`v1.0.1`):** Correções de bugs e ajustes de UI/segurança.

## Padrão de Commits e Tags
- `feat:` → incrementa `MINOR`
- `fix:` / `chore:` → incrementa `PATCH`
- Toda release estável recebe uma tag Git anotada (`git tag -a v1.1.0 -m "..." && git push origin v1.1.0`).
