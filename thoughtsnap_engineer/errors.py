"""User-facing planning errors."""


class EngineerError(Exception):
    """Base class for expected CLI failures."""


class BriefValidationError(EngineerError):
    """The product brief is missing or contains invalid information."""


class WorkspaceError(EngineerError):
    """A workspace cannot be safely created or inspected."""


class SchemaValidationError(EngineerError):
    """A document does not conform to its schema."""


class DiscoveryError(EngineerError):
    """A repository cannot be safely discovered or a report is invalid."""
