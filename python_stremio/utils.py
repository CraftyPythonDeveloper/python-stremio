import typing

__all__ = ["serialize_json", "deserialize_json"]

try:
    import orjson as _json

    def serialize_json(obj: typing.Any) -> str:
        return _json.dumps(obj).decode("utf-8")

    def deserialize_json(obj: typing.Any) -> typing.Any:
        return _json.loads(obj)

except ImportError:
    try:
        import ujson as _json
    except ImportError:
        import json as _json

    def serialize_json(obj: typing.Any) -> str:
        return _json.dumps(obj)

    def deserialize_json(obj: str | bytes | bytearray) -> typing.Any:
        return _json.loads(obj)
