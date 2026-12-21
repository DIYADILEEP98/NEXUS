"""NEXUS - Request tracing and performance monitoring."""

import json
import logging
import time
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.middleware.security_audit import SecurityAudit

logger = logging.getLogger("uvicorn.error")


class RequestTrackingMiddleware:
    """Assign request IDs and measure API response times."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid4()
        started = time.perf_counter()
        status_code = 500

        state = scope.setdefault("state", {})
        state["request_id"] = request_id

        async def tracked_send(message: Message) -> None:
            nonlocal status_code

            if message["type"] == "http.response.start":
                status_code = message["status"]

                elapsed = (time.perf_counter() - started) * 1000

                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = str(request_id)
                headers["X-Response-Time-Ms"] = f"{elapsed:.2f}"

            await send(message)

        try:
            await self.app(scope, receive, tracked_send)

        finally:
            duration = (time.perf_counter() - started) * 1000

            route = scope.get("route")
            route_path = getattr(route, "path", "unmatched")

            record = {
                "event": "http_request",
                "request_id": str(request_id),
                "method": scope["method"],
                "route": route_path,
                "status_code": status_code,
                "duration_ms": round(duration, 2),
            }

            logger.info(json.dumps(record))

            await SecurityAudit.record(
                request_id=request_id,
                status_code=status_code,
                duration_ms=duration,
                actor_id=state.get("audit_actor_id"),
                method=scope["method"],
                route=route_path,
            )
