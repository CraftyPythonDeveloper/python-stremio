from .errors import ManifestValidationError, StremioBaseError
from .validator import verify_manifest_schema
from .utils import serialize_json, deserialize_json
from .core import StremioApplication

__all__ = [
    "ManifestValidationError",
    "StremioBaseError",
    "verify_manifest_schema",
    "serialize_json",
    "deserialize_json",
    "StremioApplication",
]

__version__ = "0.1.0"
__copyright__ = "Copyright (c) 2025 craftypythondeveloper"
