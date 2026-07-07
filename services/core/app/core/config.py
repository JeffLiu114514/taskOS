from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    env: str = os.getenv("TASKOS_ENV", "development")
    app_version: str = "0.1.0"
    web_origin: str = os.getenv("TASKOS_WEB_ORIGIN", "http://127.0.0.1:5173")
    ollama_base_url: str = os.getenv("TASKOS_OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    repo_root_override: str | None = os.getenv("TASKOS_REPO_ROOT")
    db_path_override: str | None = os.getenv("TASKOS_DB_PATH")
    vault_dir_override: str | None = os.getenv("TASKOS_VAULT_DIR")

    @property
    def repo_root(self) -> Path:
        if self.repo_root_override:
            return self._resolve_root_path(self.repo_root_override)
        return Path(__file__).resolve().parents[4]

    @property
    def vault_dir(self) -> Path:
        if self.db_path_override:
            return self._resolve_path(self.db_path_override).parent
        if self.vault_dir_override:
            return self._resolve_path(self.vault_dir_override)
        if self.env != "production":
            return self.repo_root / ".local"
        return self._default_vault_dir()

    @property
    def db_file(self) -> Path:
        if self.db_path_override:
            return self._resolve_path(self.db_path_override)
        filename = "taskos.sqlite" if self.env == "production" else "taskos.dev.sqlite"
        return self.vault_dir / filename

    @property
    def db_url(self) -> str:
        db_file = self.db_file
        db_file.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_file}"

    def _resolve_path(self, value: str) -> Path:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = self.repo_root / path
        return path

    def _resolve_root_path(self, value: str) -> Path:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        return path

    def _default_vault_dir(self) -> Path:
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "TaskOS"
        if os.name == "nt":
            base = Path(os.getenv("APPDATA", Path.home() / "AppData" / "Roaming"))
            return base / "TaskOS"
        return Path.home() / ".local" / "share" / "taskos"


settings = Settings()
