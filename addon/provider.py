"""Contract for future local or remote model adapters."""
from typing import Protocol


class AIProvider(Protocol):
    def plan(self, prompt: str, scene: dict) -> list[dict]:
        """Return proposed commands. The caller must validate them before use."""
        ...
