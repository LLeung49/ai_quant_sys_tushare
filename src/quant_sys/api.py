"""Minimal ASGI health endpoint; no data readiness claim."""

import json


async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        while True:
            event = await receive()
            if event["type"] == "lifespan.startup":
                await send({"type": "lifespan.startup.complete"})
            elif event["type"] == "lifespan.shutdown":
                await send({"type": "lifespan.shutdown.complete"})
                return
    if scope["type"] != "http":
        return
    healthy = scope["path"] == "/health" and scope["method"] == "GET"
    body = {"status": "ok", "mode": "offline"} if healthy else {"error": "not_found"}
    await send(
        {
            "type": "http.response.start",
            "status": 200 if healthy else 404,
            "headers": [(b"content-type", b"application/json")],
        }
    )
    await send({"type": "http.response.body", "body": json.dumps(body).encode()})
