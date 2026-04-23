import asyncio
import os.path
import traceback
from http import HTTPStatus as status
from urllib.parse import parse_qs
from collections.abc import Callable, Awaitable
from typing import Any

import uvicorn
from blacksheep import Application, Request, json as bs_json, Response, HTMLContent, Content
from blacksheep.client import ClientSession
from blacksheep.settings.json import json_settings

from .utils import serialize_json, deserialize_json
from .validator import verify_manifest_schema
from .errors import ManifestValidationError

json_settings.use(
    loads=deserialize_json,
    dumps=serialize_json,
)

DEFAULT_CENTRAL_API_URL = "https://api.strem.io"

# PEP 695 Modern Type Aliases (Python 3.12+)
type RouteContext = dict[str, Any]
type RouteResponse = dict[str, Any]
type RequestHandler = Callable[[RouteContext], Awaitable[RouteResponse]]


def build_json_response(
    payload: Any,
    status_code: int = status.OK,
    headers: dict[str, str] | None = None,
) -> Response:
    res = bs_json(
        payload,
        status=status_code,
    )

    if headers:
        for k, v in headers.items():
            res.headers.add(k.encode("utf-8"), v.encode("utf-8"))

    return res


class StremioApplication:
    def __init__(
        self,
        app_manifest: dict[str, Any],
        static_directories: list[str] | str | None = None,
        cache_max_age_seconds: int = 0,
        bind_host: str = "0.0.0.0",
        bind_port: int = 7000,
        public_url: str = "",
        server_log_level: str = "info",
    ) -> None:
        """
        Initialize a modernized Stremio Application
        """
        if not isinstance(cache_max_age_seconds, int):
            raise TypeError("cache_max_age_seconds must be an integer")
        if not isinstance(bind_host, str):
            raise TypeError("bind_host must be a string")
        if not isinstance(bind_port, int):
            raise TypeError("bind_port must be an integer")
        
        verify_manifest_schema(app_manifest)

        self.app_manifest = app_manifest
        self.cache_max_age_seconds = cache_max_age_seconds
        self.server_log_level = server_log_level
        self.cache_headers = {
            "cacheMaxAge": "max-age",
            "staleRevalidate": "stale-while-revalidate",
            "staleError": "stale-if-error",
        }

        if len(serialize_json(app_manifest)) > 8192:
            raise ManifestValidationError("Manifest size exceeds 8kb, incompatible with Addon registries.")

        self._web_app = Application()
        self._bind_host = bind_host
        self._bind_port = bind_port
        self._public_url = public_url
        self._route_registry: dict[str, RequestHandler] = {}
        self._landing_page_renderer: Callable[[Request], Awaitable[str]] | None = None

        async def serve_landing(req: Request) -> Response:
            if self._landing_page_renderer:
                return Response(
                    200, content=HTMLContent(await self._landing_page_renderer(req))
                )
            return build_json_response(
                None,
                status.TEMPORARY_REDIRECT,
                {"Location": "https://github.com/craftypythondeveloper/python-stremio"},
            )

        async def serve_manifest() -> Response:
            return build_json_response(self.app_manifest)

        async def dispatch_resource(req: Request, resource: str, type_: str, id_: str) -> Response:
            return await self._dispatch_request(req, resource, type_, id_)

        async def dispatch_resource_extra(
            req: Request, resource: str, type_: str, id_: str, extra_arg: str
        ) -> Response:
            return await self._dispatch_request(req, resource, type_, id_, extra_arg)

        @self._web_app.after_start()
        async def on_server_start() -> None:
            print(f"Stremio App running on http://{self._bind_host}:{self._bind_port}")
            if public_url:
                print(f"Installation Link: stremio://{public_url}/manifest.json")

        self._web_app.use_cors(
            allow_methods="*",
            allow_origins="*",
            allow_headers="*",
        )

        directories = [static_directories] if isinstance(static_directories, str) else static_directories
        if directories:
            for dir_name in directories:
                target_path = os.path.abspath(dir_name)
                print(f"Serving static assets from {target_path}")
                self._web_app.serve_files(
                    target_path,
                    cache_time=cache_max_age_seconds,
                    root_path=os.path.basename(target_path),
                )

        self._web_app.router.add_get("/", serve_landing)
        self._web_app.router.add_get("/manifest.json", serve_manifest)
        self._web_app.router.add_get("/{resource}/{type_}/{id_}.json", dispatch_resource)
        self._web_app.router.add_get(
            "/{resource}/{type_}/{id_}/{extra_arg}.json", dispatch_resource_extra
        )

    async def publish_to_registry(self, manifest_remote_url: str, registry_api_url: str | None = None) -> Any:
        if not isinstance(manifest_remote_url, str):
            raise TypeError("manifest_remote_url requires string value")

        registry_url = registry_api_url if isinstance(registry_api_url, str) else DEFAULT_CENTRAL_API_URL

        async with ClientSession(base_url=registry_url) as client:
            res = await client.post(
                "/api/addonPublish",
                content=Content(
                    b"application/json",
                    data=serialize_json(
                        {"transportUrl": manifest_remote_url, "transportName": "http"}
                    ).encode("utf-8"),
                ),
            )
            return res.json(deserialize_json)

    def register_route(self, resource_type: str, handler_func: RequestHandler) -> None:
        if resource_type in self._route_registry:
            raise ValueError(f"Route for '{resource_type}' is already registered.")
        if not asyncio.iscoroutinefunction(handler_func):
            raise TypeError(f"'{resource_type}' handler must be defined as an async block.")
        
        self._route_registry[resource_type] = handler_func

    def serve_landing_page(self) -> Callable:
        if self._landing_page_renderer:
            raise ValueError("Landing page renderer is already mapped.")
        def decorator(render_func: Callable[[Request], Awaitable[str]]) -> Callable:
            self._landing_page_renderer = render_func
            return render_func
        return decorator

    def on_stream(self) -> Callable[[RequestHandler], RequestHandler]:
        def decorator(handler_func: RequestHandler) -> RequestHandler:
            self.register_route("stream", handler_func)
            return handler_func
        return decorator

    def on_meta(self) -> Callable[[RequestHandler], RequestHandler]:
        def decorator(handler_func: RequestHandler) -> RequestHandler:
            self.register_route("meta", handler_func)
            return handler_func
        return decorator

    def on_catalog(self) -> Callable[[RequestHandler], RequestHandler]:
        def decorator(handler_func: RequestHandler) -> RequestHandler:
            self.register_route("catalog", handler_func)
            return handler_func
        return decorator

    def on_subtitles(self) -> Callable[[RequestHandler], RequestHandler]:
        def decorator(handler_func: RequestHandler) -> RequestHandler:
            self.register_route("subtitles", handler_func)
            return handler_func
        return decorator

    async def _dispatch_request(self, req: Request, resource: str, type_: str, id_: str, extra: str | None = None) -> Response:
        if resource not in self._route_registry:
            return build_json_response({"error": "Bad request - Resource route missing"}, status.BAD_REQUEST)

        parsed_extras = None if extra is None else {k: v[0] if len(v) == 1 else v for k, v in parse_qs(extra).items()}

        try:
            handler_result = await self._route_registry[resource]({
                "id": id_,
                "type": type_,
                "extraArgs": parsed_extras,
            })
        except Exception:
            traceback.print_exc()
            return build_json_response({"error": "Application Error in framework handler"}, status.INTERNAL_SERVER_ERROR)

        if not isinstance(handler_result, dict):
            print(f"CRITICAL: '{resource}' handler must return a mapping payload. Got {type(handler_result)}")
            return build_json_response({"error": "Internal Server Error"}, status.INTERNAL_SERVER_ERROR)

        cache_headers = [f"{v}={handler_result[k]}" for k, v in self.cache_headers.items() if k in handler_result]
        final_headers = {"Cache-Control": f"{', '.join(cache_headers)}, public"} if cache_headers else None

        return build_json_response(payload=handler_result, headers=final_headers)

    def run(self) -> None:
        declared_resources = self.app_manifest.get("resources", [])
        for r_def in declared_resources:
            r_name = r_def.get("name") if isinstance(r_def, dict) else r_def
            if r_name not in self._route_registry:
                print(f"NOTICE: The resource type '{r_name}' is required by the manifest, but lacks a registered route.")

        uvicorn.run(
            self._web_app,
            host=self._bind_host,
            port=self._bind_port,
            headers=(
                ("Cache-Control", f"max-age={self.cache_max_age_seconds}, public"),
                ("X-Powered-By", "StremioApplication Framework"),
            ),
            log_level=self.server_log_level,
        )
