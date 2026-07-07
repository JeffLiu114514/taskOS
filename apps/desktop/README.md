# TaskOS Desktop

Tauri shell for the local v0.1 desktop alpha.

Current shape:

- Reuses the existing React UI in `apps/web`
- Starts the local FastAPI core on `127.0.0.1:8000`
- Opens native menu actions for Settings, Logs, and Quit

The packaged shell bundles the web dist plus the local Python core resources.
The default bundle target is the macOS `.app` artifact so local packaging stays deterministic while DMG-specific polish remains out of the critical path.
