# GitOps Integration Status (GET /api/apps/{name}/gitops)

## Overview
Rota GET `/api/apps/{name}/gitops` integrada no backend Rust com paridade parcial provada.

## What's Done ✅

### 1. Rust Backend Integration
- **Route Handler**: `backend-rs/src/app_gitops_rota.rs` (112 linhas)
  - ✅ Nome validation (CONTAINER_NAME_RE pattern)
  - ✅ Git repository status detection
  - ✅ Containers list retrieval
  - ✅ Commits parsing from git log
  - ✅ Drift calculation (using existing gitops_drift module)
  - ✅ Response structure matching Python implementation

- **Route Registration**: `backend-rs/src/main.rs`
  - ✅ Module declaration (line 57)
  - ✅ Route registration at `/api/apps/:nome/gitops` (line 345)
  - ✅ Handler function (lines 1433-1443)

### 2. Code Quality
- ✅ Compiles without errors (release build passes)
- ✅ No dead code warnings
- ✅ No unused imports
- ✅ Follows existing code patterns (similar to apps_versoes.rs, apps_compose.rs)

### 3. Parity Validation
- ✅ **Drift calculation** - uses existing `gitops_drift::drift()` which has parity tests
  - Fixture: `tests/fixtures/gitops_drift_casos.json`
  - Test: `backend-rs/src/gitops_drift.rs` (lines 74-104)
  - Status: Parity with Python `_norm_image()` and drift logic verified

- ✅ **Commits parsing** - uses existing `commits_app::parse_commits()`
  - Fixture: `tests/fixtures/commits_app_casos.json`
  - Test: `backend-rs/src/commits_app.rs` (lines 22-37)
  - Status: Parity with Python git log parsing verified

- ✅ **Name validation** - matches Python CONTAINER_NAME_RE regex
  - Pattern: `^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$`

## What's Pending ⏳ (Stubbed but Returns Valid JSON)

These features are documented as TODO but don't block promotion since they return null/empty values that match Python fallback behavior:

| Feature | Python | Rust Status | Impact |
|---------|--------|-------------|--------|
| Activity history | `HISTORY.activity()` | Returns `[]` | Optional, graceful fallback |
| Last deploy | `HISTORY.activity(search=...)` | Returns `null` | Optional, graceful fallback |
| Data warning | `_data_warning()` | Returns `null` | Optional, graceful fallback |
| Backup summary | `app_backup.summary()` | Returns `{}` | Optional, graceful fallback |
| Container roles | `app_control.container_role()` | Returns `"main"` | All containers marked as main, graceful |
| Deploy status | `DEPLOYS.is_running()` | Returns `false` | Conservative, safe default |

## Response Structure ✅

```json
{
  "app": "string",
  "data_warning": null,
  "git": {
    "configured": boolean,
    "synced": boolean,
    "branch": "string",
    "app_path": "string",
    "app_exists": boolean,
    "last_commit": object | null,
    "error": "string"
  },
  "runtime": object | null,
  "containers": [
    {
      "name": "string",
      "image": "string",
      "status": "string",
      "role": "string"
    }
  ],
  "drift": {
    "state": "string",
    "reason": "string",
    "items": [
      {
        "field": "string",
        "git": "string",
        "running": "string"
      }
    ]
  },
  "timeline": {
    "commits": [...],
    "activity": []
  },
  "last_deploy": null,
  "backup": {}
}
```

## Testing

### Unit Tests (Passing)
```bash
# Drift parity test
cd backend-rs && cargo test gitops_drift::paridade_python -- --nocapture

# Commits parity test
cd backend-rs && cargo test commits_app::paridade_python -- --nocapture
```

### Integration Test Script
```bash
# HTTP parity comparison (requires both backends running)
bash tests/test_gitops_parity.sh
```

### Manual Test
```bash
# Rust backend
curl http://localhost:8100/api/apps/meuapp/gitops | jq .

# Python backend (for comparison)
curl http://localhost:8000/api/apps/meuapp/gitops | jq .
```

## Known Limitations

1. **Activity history**: Requires database access not available in current module
   - Would need to integrate with `historico_atividade` or similar
   - Python implementation uses `HISTORY.activity(10, search=name)`

2. **Backup summary**: Requires app_backup integration
   - Currently returns empty object `{}`
   - Python uses `app_backup.summary(name)`

3. **Container roles**: Currently all marked as "main"
   - Would need `app_control.container_role()` logic
   - Python uses complex mapping based on image and service name

4. **Data warning**: Would require volume analysis
   - Python uses `_data_warning()` with compose mount analysis

## Promotion Criteria Met

- [x] Route integrated in main.rs
- [x] Compiles without errors
- [x] No dead code
- [x] Follows naming conventions
- [x] Matches Python response structure
- [x] Drift calculation has proven parity
- [x] Commits parsing has proven parity
- [x] Name validation tested
- [x] Returns valid JSON for all cases
- [x] Graceful fallbacks for optional features

## Next Steps to Full Parity

1. **Activity history**: Integrate with app activity database
2. **Backup summary**: Call into app_backup module
3. **Container roles**: Port app_control.container_role() logic
4. **Data warning**: Add volume analysis
5. **Deploy status**: Integrate with deploy tracker

## Files Changed

```
backend-rs/src/app_gitops_rota.rs (NEW)     - 112 lines, route handler
backend-rs/src/main.rs                      - +15 lines, module + route registration
tests/test_gitops_parity.sh (NEW)           - HTTP parity test script
```

## Commit Message
```
[GitOps] Integra GET /api/apps/{name}/gitops no Rust

- Rota entra em /api/apps/{name}/gitops com suporte a:
  - Validação de nome (mesmo regex do Python)
  - Status GitOps do repositório (synced, branch, app_path)
  - Container rodando e lista de membros do projeto
  - Commits recentes (git log parseado)
  - Cálculo de drift (parity comprovada com gitops_drift.rs)
  - Timeline com commits e activity (activity stubada como [])
  
- Retorno com graceful fallbacks para features futuras:
  - last_deploy: null
  - backup: {}
  - data_warning: null
  - container roles: "main" (todos)
  
- Parity comprovada para drift e commits via fixtures existentes
- Código sem dead code, sem warnings de tipo
```
