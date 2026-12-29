"""Reader-only LAN bridge. Run with the Reader backend environment."""

import asyncio
import socket
from contextlib import ExitStack

import httpx
import uvicorn
from starlette.requests import Request
from starlette.responses import Response

HOST = "192.168.1.78"
CLIENT = "192.168.1.56"
META = {"/v1/health", "/v1/revision", "/v1/capabilities"}
GET = {
    8880: {"/health", "/v1/voices", "/v1/narration/revision"},
    8881: META,
    8882: META,
}
POST = {8880: "/v1/audio/speech", 8881: "/v1/translate", 8882: "/v1/synthesize"}


async def forward(request):
    port = request.scope["server"][1]
    if request.client.host != CLIENT or request.headers.get("host") != f"{HOST}:{port}":
        return Response(status_code=403)
    path = request.url.path
    if request.scope["query_string"] or request.headers.get("origin"):
        return Response(status_code=403)
    headers = {}
    body = b""
    if request.method == "POST" and path == POST[port]:
        if request.headers.get("content-type") != "application/json":
            return Response(status_code=415)
        size = request.headers.get("content-length", "")
        if (
            not size.isdigit()
            or len(size) > 7
            or int(size) > 1048576
            or "transfer-encoding" in request.headers
        ):
            return Response(status_code=413)
        headers["Content-Type"] = "application/json"
        body = await asyncio.wait_for(request.body(), 10)
    elif request.method != "GET" or path not in GET[port]:
        return Response(status_code=404)
    if port != 8880:
        token = request.headers.get("authorization", "")
        if not token.startswith("Bearer "):
            return Response(status_code=401)
        headers["Authorization"] = token
    async with httpx.AsyncClient(trust_env=False, timeout=390) as client:
        result = await client.request(
            request.method,
            f"http://127.0.0.1:{port}{path}",
            headers=headers,
            content=body,
        )
    return Response(
        result.content,
        result.status_code,
        headers={
            k: v
            for k, v in result.headers.items()
            if k in ("content-type", "x-narration-id", "retry-after")
        },
    )


async def bridge(scope, receive, send):
    try:
        response = await forward(Request(scope, receive))
    except (httpx.HTTPError, TimeoutError, ValueError):
        response = Response(status_code=502)
    await response(scope, receive, send)


if __name__ == "__main__":
    with ExitStack() as stack:
        listeners = []
        for port in GET:
            sock = stack.enter_context(socket.socket())
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((HOST, port))
            listeners.append(sock)
        config = uvicorn.Config(
            bridge,
            interface="asgi3",
            lifespan="off",
            proxy_headers=False,
            ws="none",
            access_log=False,
            log_level="critical",
            limit_concurrency=32,
        )
        uvicorn.Server(config).run(sockets=listeners)
