__all__ = ["StremioBaseError", "ManifestValidationError"]

class StremioBaseError(Exception):
    """Absolute base class for Stremio framework errors."""
    pass

class ManifestValidationError(StremioBaseError):
    """Raised when an application manifest schema fails verification."""
    pass
