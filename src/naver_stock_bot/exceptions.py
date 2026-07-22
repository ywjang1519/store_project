class StockBotError(Exception):
    """Base exception for expected application failures."""


class ConfigurationError(StockBotError):
    """Raised when required local configuration is missing or invalid."""


class ExternalServiceError(StockBotError):
    """Raised after a remote service request cannot be completed."""


class StorageError(StockBotError):
    """Raised when threshold or audit data cannot be read safely."""


class AuthorizationError(StockBotError):
    """Raised when a Slack user is not allowed to perform an admin action."""
