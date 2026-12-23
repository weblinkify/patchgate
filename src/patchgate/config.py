"""Settings from the environment. The model key is read here and stays in this process."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, SecretStr


class Settings(BaseModel):
    provider: str = "scripted"
    model: str = ""
    anthropic_api_key: SecretStr | None = None
    runs_dir: Path | None = None

    @classmethod
    def from_env(cls) -> Settings:
        key = os.environ.get("ANTHROPIC_API_KEY") or None
        runs = os.environ.get("PATCHGATE_RUNS_DIR")
        return cls(
            provider=os.environ.get("PATCHGATE_PROVIDER", "scripted"),
            model=os.environ.get("PATCHGATE_MODEL", ""),
            anthropic_api_key=SecretStr(key) if key else None,
            runs_dir=Path(runs) if runs else None,
        )

    def known_secrets(self) -> list[str]:
        return [self.anthropic_api_key.get_secret_value()] if self.anthropic_api_key else []
