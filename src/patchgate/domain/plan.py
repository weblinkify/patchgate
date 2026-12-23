"""The agent's plan. A person approves its SHA-256, so any change voids the approval."""

from __future__ import annotations

import hashlib
import json

from pydantic import BaseModel, ConfigDict, Field


class PlannedTestFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str = Field(min_length=1)
    criteria: list[str] = Field(min_length=1)


class ExistingTestChange(BaseModel):
    """An existing test file the plan needs to change, and why. Opens only after approval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class Plan(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    summary: str = Field(min_length=1, max_length=2000)
    steps: list[str] = Field(min_length=1, max_length=50)
    files_to_change: list[str] = Field(max_length=50)
    new_test_files: list[PlannedTestFile] = Field(min_length=1, max_length=20)
    existing_tests_to_change: list[ExistingTestChange] = Field(default_factory=list, max_length=20)

    def canonical_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))

    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()

    def covered_criteria(self) -> set[str]:
        return {c for f in self.new_test_files for c in f.criteria}
