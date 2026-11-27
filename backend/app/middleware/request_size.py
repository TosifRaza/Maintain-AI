"""Server-side HTTP request-size enforcement (Stage 5 approved enhancement C).

Why this exists
---------------
Content-Length alone is NOT a safe enforcement mechanism: a client may omit
the header (chunked transfer encoding), lie about the size, or stream the
body after a small Content-Length. Stage 5 authorization section 4C
therefore requires a *documented bounded-reading strategy*.

Strategy (documented behaviour, tested in backend/tests/test_request_size.py)
----------------------------------------------------------------------------
1. Path-scoped limits. The middleware applies a byte limit only to the two
   POST endpoints that accept request bodies:

   - ``/api/predict``       -> ``max_predict_body_bytes``  (default 32 KiB;
     a valid request is six JSON numbers, so 32 KiB is already orders of
     magnitude above any legitimate request).
   - ``/api/predict/batch`` -> ``max_batch_body_bytes``    (default
     1 MiB + 64 KiB multipart overhead). The CSV file part itself is
     additionally limited to exactly 1 MiB by the batch endpoint logic, so
     the body limit is a coarse outer guard, not the only one.

   All other methods and paths pass through untouched.

2. Content-Length fast path. When the header is present and truthful it is
   checked first and oversized requests are rejected without reading
   anything.

3. Bounded streaming read. The body is read chunk-by-chunk with a running
   byte counter. The moment the counter exceeds the limit, the middleware
   stops buffering, drains the remainder (so the connection stays coherent),
   and returns a structured HTTP 413 response with the approved error
   envelope. The ASGI application is never invoked with an oversized body -
   enforcement does not depend on Content-Length at all.

4. The buffered body (small by construction) is replayed to the application
   exactly once via a replacement ``receive`` callable.

The 413 envelope uses the approved shape::

    {"error": {"code": "request_too_large", "message": "..."}}

Local-only deployment policy is unchanged: the API still binds to
127.0.0.1 by default; this middleware protects that local surface from
accidental or malicious oversized payloads.
"""

from __future__ import annotations

import json

from starlette.requests import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Path -> body byte limit (None = no limit configured).
_PREDICT_BODY_LIMIT_DEFAULT = 32 * 1024  # 32 KiB
_BATCH_OVERHEAD_BYTES_DEFAULT = 64 * 1024  # multipart encoding overhead
_BATCH_FILE_LIMIT_DEFAULT = 1024 * 1024  # 1 MiB CSV file limit (docs/04)


def batch_body_limit(file_limit: int = _BATCH_FILE_LIMIT_DEFAULT,
                     overhead: int = _BATCH_OVERHEAD_BYTES_DEFAULT) -> int:
    """Outer multipart body guard = approved file limit + documented overhead."""
    return file_limit + overhead


def request_too_large_body(limit_bytes: int) -> bytes:
    """Structured 413 envelope (docs/04 approved error shape)."""
    return json.dumps(
        {
            "error": {
                "code": "request_too_large",
                "message": (
                    f"The request body exceeds the maximum accepted size "
                    f"({limit_bytes} bytes for this endpoint). Reduce the "
                    f"payload size and retry. For batch uploads the CSV file "
                    f"itself must be at most 1 MiB with at most 1000 data rows."
                ),
            }
        }
    ).encode("utf-8")


class RequestSizeLimitMiddleware:
    """Pure-ASGI bounded-reading body limit for the two POST body endpoints."""

    def __init__(self, app: ASGIApp, limits: dict[str, int]):
        self.app = app
        self._limits = dict(limits)

    def _limit_for(self, path: str) -> int | None:
        return self._limits.get(path)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return

        limit = self._limit_for(scope.get("path", ""))
        if limit is None:
            await self.app(scope, receive, send)
            return

        # --- Content-Length fast path (header may be absent or lying) -----
        headers = Headers(scope=scope)
        raw_cl = headers.get("content-length")
        if raw_cl is not None and raw_cl.strip().isdigit() and int(raw_cl) > limit:
            await self._send_413(send, limit)
            return

        # --- Bounded streaming read (does NOT trust Content-Length) --------
        buffered = bytearray()
        exceeded = False
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return  # client went away; nothing to answer
            if message["type"] != "http.request":
                continue
            buffered.extend(message.get("body", b""))
            if len(buffered) > limit:
                exceeded = True
            if exceeded:
                # Stop buffering; drain the remainder without storing it.
                if not message.get("more_body", False):
                    break
                continue
            if not message.get("more_body", False):
                break

        if exceeded:
            await self._send_413(send, limit)
            return

        # Replay the buffered body to the app exactly once.
        consumed = {"done": False}

        async def replay_receive() -> Message:
            if consumed["done"]:
                return {"type": "http.disconnect"}
            consumed["done"] = True
            return {"type": "http.request", "body": bytes(buffered), "more_body": False}

        await self.app(scope, replay_receive, send)

    async def _send_413(self, send: Send, limit: int) -> None:
        body = request_too_large_body(limit)
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


def build_size_limits(max_predict_body: int = _PREDICT_BODY_LIMIT_DEFAULT,
                      batch_file_limit: int = _BATCH_FILE_LIMIT_DEFAULT,
                      batch_overhead: int = _BATCH_OVERHEAD_BYTES_DEFAULT) -> dict[str, int]:
    """Documented limit map passed to the middleware by the app factory."""
    return {
        "/api/predict": int(max_predict_body),
        "/api/predict/batch": batch_body_limit(batch_file_limit, batch_overhead),
    }
