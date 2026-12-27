"""One-click prompt presets for the floating command bar."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PromptPreset:
    """Quick refinement action rendered as a one-click pill in the command bar.

    Attributes:
        preset_id: Stable lowercase identifier.
        label: Short button label shown in the UI.
        command: Instruction text sent to the active LLM provider.
        shortcut_index: Optional 1-based hotkey index (``Alt+1`` .. ``Alt+9``).
    """

    preset_id: str
    label: str
    command: str
    shortcut_index: int | None = None


DEFAULT_PRESETS: tuple[PromptPreset, ...] = (
    PromptPreset(
        preset_id="fix_grammar",
        label="Fix Grammar",
        command="Fix grammar, spelling, and punctuation while preserving the original tone and meaning.",
        shortcut_index=1,
    ),
    PromptPreset(
        preset_id="professional",
        label="Professional",
        command="Rewrite this in a clear, concise, professional tone.",
        shortcut_index=2,
    ),
    PromptPreset(
        preset_id="concise",
        label="Concise",
        command="Shorten this text significantly while keeping every key fact.",
        shortcut_index=3,
    ),
    PromptPreset(
        preset_id="bullets",
        label="Bullets",
        command="Convert this text into clean, scannable bullet points.",
        shortcut_index=4,
    ),
    PromptPreset(
        preset_id="explain",
        label="Explain",
        command="Explain this text clearly in simple, plain English.",
        shortcut_index=5,
    ),
)
