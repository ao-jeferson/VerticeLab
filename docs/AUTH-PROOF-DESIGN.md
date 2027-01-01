# Auth Proof-of-Concept: Design & Architecture

**Status:** Proof-of-concept isolated in `feature/rust-auth-prova` branch. All components tested with fake data in temporary directories. No routes released; no live behavior changed.

**Date:** 2027-01-01  
**Authored by:** Claude Haiku 4.5

---

## Overview

The auth proof-of-concept implements three foundational auth components in Rust, isolated from the live authentication path. Each component is independently tested and can be dropped into the real auth flow once parity is verified.

1. **Atomic auth.json rewrite** — safe file write with recovery
2. **Second-factor token lifecycle** — generation, expiration, single-use enforcement
3. **Login attempt limits** — per-IP failure tracking and automatic unlock

All components mirror the Python reference implementations in `app/auth.py` and are verified against shared test fixtures.

---

## Component 1: Atomic auth.json Rewrite

### Purpose

Safe, atomic updates to `auth.json` without data loss or corruption, even if the process crashes or disk fills mid-write.

### Implementation

**File:** `backend-rs/src/auth.rs` — `write_store()`, `edita_store()`, `Trava` struct

**Flow:**

1. **Inter-process lock** (`Trava` struct): Create `auth.json.lock` in atomic create-exclusive mode.
   - If lock file exists and is stale (>30s old), remove and retry.
   - If lock held >5s, fail with "arquivo travado".
   - Automatically released when `Trava` is dropped.

2. **Read current state** (or default empty):
   ```rust
   let mut store = read_store() // Parse JSON, or use default
   ```

3. **Apply edits** as a closure:
   ```rust
   edita_store(|raiz| {
       raiz["users"]["username"]["field"] = new_value;
   })
   ```

4. **Write to temp file:**
   ```
   .tmp_<random>` (same directory as target file)
   ```

5. **Set permissions** to 0o600 (Unix only; owner read/write only).

6. **Atomic rename** to final path:
   ```
   mv .tmp_<random> auth.json
   ```
   On POSIX systems, this is atomic and cannot be interrupted mid-write.

7. **Fallback**: If lock cannot be acquired or file write fails, updates go to in-memory reserve (`falhas_mem`, `pendente_mem`). Changes persist in memory until file is available again.

### Guarantees

- **Atomicity**: Either the entire file is written or nothing is. No partial writes.
- **Permissions**: File created with 0o600; readable/writable only by owner.
- **Crash safety**: If process dies during write, `.tmp_*` file remains but is ignored; next process cleans up via lock timeout.
- **Inter-process safety**: Lock file prevents simultaneous edits; stale locks are detected and cleaned.
- **Backward compat**: `edita_store()` preserves unknown fields gravados pelo Python (`totp_pending`, custom metadata, etc.).

### Tests

- `regravacao_do_hash_preserva_o_json_inteiro` — verifies unknown fields survive round-trip
- `trava_de_outro_processo_impede_a_regravacao` — verifies lock prevents unsafe overwrites

**Test data location:** `tests/fixtures/` (fixtures are shared with Python tests)

---

## Component 2: Second-Factor Token Lifecycle

### Purpose

Manage pending login tokens for TOTP/2FA verification: generate, enforce single-use, track expiration, and limit retry attempts.

### Implementation

**File:** `backend-rs/src/auth.rs` — `pendente_consome()`, in-memory reserve `pendente_mem`

**Data format (shared with Python, file: `login_pendente.json`):**

```json
{
  "<sha256_of_token_hex>": {
    "user": "username",
    "expires": <unix_epoch_seconds_float>,
    "attempts": 0
  }
}
```

**Lifecycle:**

1. **Generation** (caller responsibility, not in this module):
   - Create random token (e.g., 32 bytes base64).
   - Store SHA256 hash as key (same as session hash).
   - Set expiration = now + 300 seconds (5 minutes).
   - Set attempts = 0.
   - Write to `login_pendente.json` under lock.

2. **Consumption** (`pendente_consome(token, now, validator)`) — core function:
   ```rust
   pub fn pendente_consome(
       &self, 
       token: &str,           // Plain token from client
       agora: f64,            // Current Unix time
       valida: impl Fn(&str) -> bool // TOTP code validator
   ) -> Option<String>        // Returns username on success
   ```

3. **Validation flow:**
   - Lock `login_pendente.json`.
   - Compute `sha256(token)` = key.
   - Look up entry by key.
   - If expired (expires ≤ now): remove, return None.
   - If valid (code matches): remove entry, return username. ✓ Single-use enforced.
   - If invalid (code mismatch):
     - Increment attempts.
     - If attempts ≥ 5: remove entry (user locked out, must get new token).
     - If attempts < 5: update entry, allow retry.
   - Unlock file.

4. **Fallback**: If lock fails, operate on in-memory `pendente_mem`. Changes persist in memory.

### Constants

- `PENDING_MAX_ATTEMPTS: u64 = 5` — attempts before removal
- Token expiration: defined by caller (typically 300s)

### Guarantees

- **Single-use**: Successful validation immediately removes the token.
- **Expiration**: Expired tokens are not honored.
- **Retry limit**: 5 failed attempts lock out the token.
- **Timestamp fairness**: All comparisons use passed-in `agora` (allows testing with fixed time).

### Tests

- `casos_do_fixture_batem_com_o_python` — parity test with Python fixtures
- Tests read `tests/fixtures/auth_r11_pendente.json` — same data set as Python

---

## Component 3: Login Attempt Limits

### Purpose

Per-IP failure tracking and automatic unlock: prevent brute force on login by blocking IPs after N failures in a time window.

### Implementation

**File:** `backend-rs/src/auth.rs` — `register_failure()`, `is_locked()`, `clear_failures()`, `bloqueado_em()`, `registra_em()`

**Data format (shared with Python, file: `falhas_login.json`):**

```json
{
  "192.168.1.100": [<epoch_1>, <epoch_2>, <epoch_3>, ...],
  "10.0.0.50": [<epoch_a>, <epoch_b>, ...]
}
```

Array of Unix timestamps (float) of recent failed attempts.

**Lifecycle:**

1. **Register failure** (`register_failure(ip, now)`):
   - Lock `falhas_login.json`.
   - Look up IP key (e.g., "192.168.1.100").
   - Append timestamp to array (or create array if missing).
   - Unlock file.
   - Optionally clean old timestamps (see below).

2. **Check if locked** (`is_locked(ip)` → calls `bloqueado_em(ip, now)`):
   - Lock `falhas_login.json`.
   - Look up IP array.
   - Filter array: keep only timestamps in the last `LOCK_WINDOW` (300s).
   - If ≥ `LOCK_MAX_FAILURES` (5) recent failures: locked = true.
   - Update array with filtered list (removes old entries).
   - Unlock file.
   - Return locked.

3. **Clear failures** (`clear_failures(ip)`):
   - Lock `falhas_login.json`.
   - Remove IP key entirely.
   - Unlock file.
   - (Called after successful login or by admin.)

4. **Fallback**: If lock fails, operate on in-memory `falhas_mem`.

### Constants

- `LOCK_WINDOW: Duration = 300s` — time window for counting failures
- `LOCK_MAX_FAILURES: usize = 5` — failures needed to lock
- `LOCK_TIMEOUT: Duration = 5s` — how long to wait for lock before giving up
- `LOCK_STALE: Duration = 30s` — how old a lock file must be before treating it as abandoned

### Guarantees

- **Window-based**: Failures older than 5 minutes don't count.
- **Auto-expire**: Blocked IP automatically unblocks 5 minutes after the last failure.
- **No permanent lock**: Unless the user keeps failing, they unlock automatically.
- **Shared state**: File on disk means multiple processes see the same block list.

### Behavior

| Failures in window | Status |
|---|---|
| 0–4 | ✓ Allowed |
| 5+ | ✗ Blocked |
| 0 (window expired) | ✓ Allowed (auto-unlock) |

### Tests

- `casos_do_fixture_batem_com_o_python` — parity with Python fixtures
- Tests read `tests/fixtures/auth_r11_falhas.json`

---

## Testing Strategy

### Test Locations

All tests use **temporary directories** (`/tmp/vl-auth-*`, cleaned up after test):

```rust
let dir = std::env::temp_dir().join(format!("vl-auth-{nombre}-{nanos}"));
```

Fake data only; no real credentials or tokens.

### Test Categories

1. **Unit tests** (inline in `backend-rs/src/auth.rs`):
   - Password hashing: `hash_do_verticelab_continua_valido`
   - Authelia hash format: `authelia_hash_tem_o_formato_go_crypt`

2. **Integration tests** (same file, `#[cfg(test)]` sections):
   - File-based state: `edicao_preserva_json` — locking, atomicity, field preservation
   - Parity with Python: `casos_do_fixture_batem_com_o_python` — for both pendente and falhas

3. **Fixtures** (shared with Python tests):
   - `tests/fixtures/auth_r11_falhas.json` — failure tracking test cases
   - `tests/fixtures/auth_r11_pendente.json` — token lifecycle test cases

### How to Run

```bash
cd backend-rs
cargo test --bin verticelab  # Runs all tests, including auth tests
```

Tests are isolated:
- Each creates its own temp dir.
- No shared state between tests.
- Cleanup happens automatically via `Drop` on `std::fs::remove_dir_all()`.

---

## Migration Path (Future)

### Current State

- Components are **proof-of-concept**, tested, but **not wired to routes**.
- Live auth path remains in Python (`app/auth.py`).
- Rust code is in `auth_r11` module (R11 = Rule 11, kept separate).

### To Activate (requires approval + parity verification)

1. **HTTP parity test**: New routes handle same traffic as Python, return same results.
2. **Dual-write**: Rust and Python both write to auth files; verify they read each other's data correctly.
3. **Canary**: Route small percentage of traffic to Rust; monitor error rates.
4. **Cutover**: Switch all traffic to Rust routes.
5. **Remove**: Clean up Python code after successful observation period.

### File Locations (Live)

When activated, the same files are used:

- `auth.json` — user accounts (shared read/write)
- `falhas_login.json` — failure tracking (shared read/write)
- `login_pendente.json` — pending 2FA tokens (shared read/write)
- `sessions.json` — active sessions (Python writes; Rust reads)

---

## Security Notes

### Secrets & Tokens

- **Test tokens**: Fake tokens generated in tests, never real credentials.
- **File permissions**: 0o600 on Unix (owner-only read/write).
- **No logging of credentials**: Token values not logged; only hashes compared.
- **Constant-time comparison**: `subtle::ConstantTimeEq` for TOTP code and SSO secret validation.

### Attack Surface (Out of Scope)

- **Password strength**: Enforced by caller (min 8 bytes).
- **TOTP secret generation**: Responsibility of login flow (not in this module).
- **Session hijacking**: Mitigation in separate session/cookie handling.

---

## Known Limitations & TODOs

1. **No database**: All state in JSON files. For high-concurrency scenarios, consider SQLite fallback.
2. **Memory fallback limited**: In-memory reserve is a best-effort safety net, not a persistence mechanism. After crash/restart, in-memory changes are lost.
3. **File permissions (Windows)**: 0o600 is Unix-only. On Windows, inherits default ACLs.
4. **Lock timeout aggressive**: 5s timeout may fail under extreme load. Tunable if needed.

---

## References

- **Python reference**: `app/auth.py` — session, login, second factor, failure tracking
- **Fixtures**: `tests/fixtures/auth_r11_*.json` — shared test data, verifies Rust ↔ Python parity
- **Rule [R11]**: "Rust-only backend" — auth is the last Python family to migrate; no new Python auth code
- **Commit history**: Recent PRs show incremental auth buildup (#541, #542, #543, #544)

