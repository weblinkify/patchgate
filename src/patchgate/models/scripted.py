"""Scripted provider: replays turns from a fixture, offline and deterministic.

Scripted mode tests the harness, not model quality. The fixture turns in this repo are written
by hand to show a specific behaviour (a careful agent, or one that tries something forbidden).
The harness runs every tool call for real: real files, real policy, real sandbox, real gates.

Fixture: <dir>/turns.json = {"phases": {"plan": [turn...], "tests": [...], "implement": [...]}}
A turn is {"text": str, "tool_calls": [{"name": str, "args": {...}}]}. An argument value
{"$file": "files/X.cs"} is replaced with that file's text. "plan_2" etc. are used after a
rejected plan. {"crash_once": true} simulates the process dying (for resume tests).
"repeat_last": true replays the last turn forever (budget tests).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from patchgate.models.protocol import Message, ModelTurn, ToolCall, Usage, estimate_tokens


class SimulatedCrash(BaseException):
    """Raised by a crash_once turn: the process should die without saving."""


class FixtureError(ValueError):
    pass


def _resolve_files(value: Any, base: Path) -> Any:
    if isinstance(value, dict):
        if set(value) == {"$file"}:
            path = (base / str(value["$file"])).resolve()
            if not path.is_relative_to(base.resolve()):
                raise FixtureError(f"fixture file escapes the fixture folder: {value['$file']}")
            return path.read_text(encoding="utf-8")
        return {k: _resolve_files(v, base) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_files(v, base) for v in value]
    return value


class ScriptedProvider:
    provider = "scripted"
    model = "scripted-v1"

    def __init__(self, fixture_dir: Path, state_dir: Path) -> None:
        self.fixture_dir = fixture_dir
        self.state_dir = state_dir
        path = fixture_dir / "turns.json"
        if not path.is_file():
            raise FixtureError(f"no turns.json in {fixture_dir}")
        self.fixture: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        self.phases: dict[str, list[dict[str, Any]]] = self.fixture.get("phases", {})

    def _turns(self, phase_key: str) -> list[dict[str, Any]]:
        base = phase_key.split("_", 1)[0]
        turns = self.phases.get(phase_key, self.phases.get(base, []))
        effective = []
        for index, turn in enumerate(turns):
            if turn.get("crash_once") and self._marker(phase_key, index).exists():
                continue  # this crash already happened once
            effective.append((index, turn))
        return [{**t, "_index": i} for i, t in effective]

    def _marker(self, phase_key: str, index: int) -> Path:
        return self.state_dir / f"scripted-crash-{phase_key}-{index}"

    def next_turn(
        self, *, phase_key: str, system: str, messages: list[Message], tools: list[dict[str, Any]]
    ) -> ModelTurn:
        turns = self._turns(phase_key)
        cursor = sum(1 for m in messages if m.role == "assistant")
        if cursor >= len(turns):
            if self.fixture.get("repeat_last") and turns:
                cursor = len(turns) - 1
            else:
                return ModelTurn(text="(scripted turns ended)", usage=self._usage(system, messages, ""))
        turn = turns[cursor]
        if turn.get("crash_once"):
            self.state_dir.mkdir(parents=True, exist_ok=True)
            self._marker(phase_key, int(turn["_index"])).touch()
            raise SimulatedCrash(f"simulated crash in {phase_key} at turn {cursor}")
        calls = [
            ToolCall(
                id=f"{phase_key}-{cursor}-{i}",
                name=str(c["name"]),
                args=_resolve_files(c.get("args", {}), self.fixture_dir),
            )
            for i, c in enumerate(turn.get("tool_calls", []))
        ]
        text = str(turn.get("text", ""))
        return ModelTurn(
            text=text,
            tool_calls=calls,
            usage=self._usage(system, messages, text + json.dumps([c.args for c in calls])),
        )

    @staticmethod
    def _usage(system: str, messages: list[Message], output: str) -> Usage:
        sent = system + "".join(m.model_dump_json() for m in messages)
        return Usage(
            input_tokens=estimate_tokens(sent),
            output_tokens=estimate_tokens(output),
            cost_usd=0.0,
            estimated=True,
        )
