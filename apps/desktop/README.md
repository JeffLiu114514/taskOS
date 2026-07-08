# TaskOS Desktop

Tauri shell for the local v0.1 desktop alpha.

Current shape:

- Reuses the existing React UI in `apps/web`
- Starts the local FastAPI core on `127.0.0.1:8000`
- Opens native menu actions for Settings, Logs, and Quit

The packaged shell bundles the web dist plus the local Python core resources.

Platform bundle configs live next to `tauri.conf.json`:

- macOS: `tauri.macos.conf.json` builds `.app` and `.dmg`
- Windows: `tauri.windows.conf.json` builds NSIS and MSI installers
- Linux: `tauri.linux.conf.json` builds AppImage, `.deb`, and `.rpm`

Run the platform command on the matching OS runner or VM:

```bash
pnpm build:desktop:macos
pnpm build:desktop:windows
pnpm build:desktop:linux
```

Run `uv sync` inside `services/core` on the same OS/architecture before building.
The bundled `.venv` is not portable across macOS, Windows, and Linux.
