# TaskOS Desktop

Thin Tauri shell for the v0.1 desktop alpha.

Current shape:

- Reuses the existing React UI in `apps/web`
- Starts the local FastAPI core on `127.0.0.1:8000`
- Opens native menu actions for Settings, Logs, and Quit

The packaged shell bundles the web dist plus the local Python core resources.
