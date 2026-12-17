"""Framework-agnostic domain errors for options-copilot core."""

from __future__ import annotations


class OptionsCopilotError(Exception):
    """Base error for all domain errors in options-copilot."""


class ConfigurationError(OptionsCopilotError):
    """Raised when runtime configuration violates a required startup invariant."""


class MarketProfileValidationError(OptionsCopilotError):
    """Raised when a market profile YAML fails schema, regex, or go_live validation."""

    def __init__(self, *, file_name: str, field: str, reason: str) -> None:
        self.file_name = file_name
        self.field = field
        self.reason = reason
        super().__init__(f"Invalid market profile '{file_name}' (field '{field}'): {reason}")


class MarketUnavailableError(OptionsCopilotError):
    """Raised identically for unknown, disabled, or non-live markets (anti-enumeration)."""

    code: str = "MARKET_NOT_FOUND"
    message: str = "Market not found."

    def __init__(self) -> None:
        super().__init__(self.message)


class UnderlyingNotFoundError(OptionsCopilotError):
    """Raised when an underlying cannot be resolved (generic message, no ticker echoed)."""

    code: str = "UNDERLYING_NOT_FOUND"
    message: str = "Underlying not found."

    def __init__(self) -> None:
        super().__init__(self.message)
