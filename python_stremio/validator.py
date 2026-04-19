import typing
from packaging.version import Version
from .errors import ManifestValidationError

__all__ = ["verify_manifest_schema"]


def verify_manifest_schema(manifest_doc: typing.Any) -> typing.Dict[str, typing.Any]:
    """
    Verifies a Stremio application schema document.
    Raises an ExceptionGroup containing all validation errors if it is disjointed.
    """
    if not isinstance(manifest_doc, dict):
        raise ManifestValidationError("Schema root document must be a dictionary.")

    validation_errors: list[Exception] = []

    def verify_type(target: typing.Any, cls: typing.Type, key: str):
        if not isinstance(target, cls):
            validation_errors.append(
                TypeError(f"Property '{key}' expected {cls.__name__}, got {type(target).__name__}")
            )

    # Core metadata
    for required_prop in ("id", "name"):
        if required_prop not in manifest_doc:
            validation_errors.append(ValueError(f"Missing required property: '{required_prop}'"))
        else:
            verify_type(manifest_doc[required_prop], str, required_prop)

    if "version" not in manifest_doc:
        validation_errors.append(ValueError("Missing required property: 'version'"))
    else:
        v_string = manifest_doc["version"]
        if not isinstance(v_string, str):
            validation_errors.append(TypeError("'version' property must be a string"))
        else:
            try:
                Version(v_string)
            except Exception:
                validation_errors.append(ValueError(f"Invalid semver standard on 'version': {v_string}"))

    # Requirements
    for required_prop in ("resources", "types", "catalogs"):
        if required_prop not in manifest_doc:
            validation_errors.append(ValueError(f"Missing required property: '{required_prop}'"))
        else:
            verify_type(manifest_doc[required_prop], list, required_prop)

    # Catalogs Validation using Structural Pattern Matching
    catalogs = manifest_doc.get("catalogs", [])
    if isinstance(catalogs, list):
        for index, catalog_item in enumerate(catalogs):
            match catalog_item:
                case {"id": str(), "type": str()}:
                    pass
                case _:
                    validation_errors.append(
                        ValueError(f"Invalid catalog structure at catalogs[{index}]. Needs 'id' (str) and 'type' (str)")
                    )

            if "extra" in catalog_item:
                extra_args = catalog_item["extra"]
                if not isinstance(extra_args, list):
                    validation_errors.append(TypeError(f"'catalogs[{index}].extra' needs to be a list"))
                else:
                    for j, ext_config in enumerate(extra_args):
                        match ext_config:
                            case {"name": str()}:
                                pass
                            case _:
                                validation_errors.append(ValueError(f"catalogs[{index}].extra[{j}] missing 'name' (str)"))
                                
                        if "isRequired" in ext_config and not isinstance(ext_config["isRequired"], bool):
                            validation_errors.append(TypeError(f"catalogs[{index}].extra[{j}].isRequired must be boolean"))

            if "extraSupported" in catalog_item:
                verify_type(catalog_item["extraSupported"], list, f"catalogs[{index}].extraSupported")
            if "extraRequired" in catalog_item:
                verify_type(catalog_item["extraRequired"], list, f"catalogs[{index}].extraRequired")

    # Optional Fields
    if manifest_doc.get("idPrefixes") is not None:
        verify_type(manifest_doc["idPrefixes"], list, "idPrefixes")

    if "behaviorHints" in manifest_doc:
        b_hints = manifest_doc["behaviorHints"]
        if not isinstance(b_hints, dict):
            validation_errors.append(TypeError("'behaviorHints' should be dict mapping"))
        else:
            for hp in ("adult", "configurable", "configurationRequired", "p2p"):
                if hp in b_hints and not isinstance(b_hints[hp], bool):
                    validation_errors.append(TypeError(f"'behaviorHints.{hp}' must be boolean truth"))

    if validation_errors:
        raise ExceptionGroup("Stremio application schema failed verification", validation_errors)

    return manifest_doc
