Release focused on internal organization and the Server settings screen. Nothing changes in the installation or in your data.

### Highlights
- **Server:** power and VerticeLab update controls now sit in titled blocks with a short description, matching the other sections.
- **Home:** the Home shortcuts are now served by the Rust backend.
- **Sidebar:** the version disappears while the host is not responding, instead of showing a stale value.
- **Apps:** the app diagnostic works again (a missing import was fixed).
- **Widgets:** addresses you enter are checked by a safe search before use.

### Before you update
- **Update from Settings > Server**, as in previous versions. No manual step is needed.
- **If you are on 4.6.0 or earlier:** follow the 4.7.1 instruction (one-time update from the terminal).
- **Nothing changes for apps or data.** Internal `/api/host/*` routes were reorganized, with no address change for anyone using the panel.

### Known limitations
- **Not checked on a VM:** this release has not been tested end to end on a VM.
