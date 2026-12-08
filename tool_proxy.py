#!/usr/bin/env python3
"""Opt-in loopback bridge that restores real user turns for tool continuations."""

from __future__ import annotations

import hashlib
import http.client
import json
import threading
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional
from urllib.parse import urlsplit


UPSTREAM_HOST = "127.0.0.1"
UPSTREAM_PORT = 11434
MAX_BODY_BYTES = 16 * 1024 * 1024
MAX_SSE_EVENT_BYTES = 1024 * 1024
MAX_QUERY_CHARACTERS = 100_000
MAX_CACHE_ENTRIES = 512
MAX_CALL_ID_CHARACTERS = 512


def text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            item.get("text", "")
            for item in content
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        ]
        return "\n".join(part for part in parts if part.strip())
    return ""


def latest_user_query(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if isinstance(message, dict) and message.get("role") == "user":
            query = text_from_content(message.get("content"))
            if query.strip():
                return query
    return ""


def has_user_text(messages: list[dict[str, Any]]) -> bool:
    return any(
        isinstance(message, dict)
        and message.get("role") == "user"
        and bool(text_from_content(message.get("content")).strip())
        for message in messages
    )


def _session_scope(headers: Any) -> str:
    """Use a recognized session header when present; never log or persist it."""
    for name in ("x-opencode-session-id", "x-opencode-session", "x-session-id"):
        value = headers.get(name)
        if isinstance(value, str) and value.strip():
            return hashlib.sha256(value.strip().encode("utf-8")).hexdigest()
    return "process"


class QueryCache:
    """Bounded, per-server mapping from tool-call IDs to actual user turns."""

    def __init__(self, max_entries: int = MAX_CACHE_ENTRIES) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be positive")
        self._queries: OrderedDict[tuple[str, str], str] = OrderedDict()
        self._max_entries = max_entries
        self._lock = threading.Lock()

    def remember(self, call_id: str, query: str, scope: str = "process") -> None:
        if (
            not call_id
            or len(call_id) > MAX_CALL_ID_CHARACTERS
            or not query
            or len(query) > MAX_QUERY_CHARACTERS
        ):
            return
        key = (scope, call_id)
        with self._lock:
            self._queries[key] = query
            self._queries.move_to_end(key)
            while len(self._queries) > self._max_entries:
                self._queries.popitem(last=False)

    def find(self, messages: list[dict[str, Any]], scope: str = "process") -> str:
        with self._lock:
            for message in reversed(messages):
                if not isinstance(message, dict) or message.get("role") != "tool":
                    continue
                call_id = message.get("tool_call_id")
                key = (scope, call_id) if isinstance(call_id, str) else None
                if key is not None and key in self._queries:
                    self._queries.move_to_end(key)
                    return self._queries[key]
        return ""

    def remember_calls(self, calls: Any, query: str, scope: str = "process") -> None:
        if not isinstance(calls, list):
            return
        for call in calls:
            if isinstance(call, dict) and isinstance(call.get("id"), str):
                self.remember(call["id"], query, scope)


def repair_tool_only_request(
    body: dict[str, Any], cache: QueryCache, scope: str = "process"
) -> tuple[bool, str]:
    messages = body.get("messages")
    if not isinstance(messages, list) or has_user_text(messages):
        return False, ""
    query = cache.find(messages, scope)
    if not query:
        return False, ""
    insertion_index = (
        1
        if messages and isinstance(messages[0], dict) and messages[0].get("role") == "system"
        else 0
    )
    messages.insert(insertion_index, {"role": "user", "content": query})
    return True, query


def _capture_sse_event(event: bytes, cache: QueryCache, query: str, scope: str) -> None:
    for raw_line in event.splitlines():
        if not raw_line.startswith(b"data:"):
            continue
        data = raw_line[5:].strip()
        if not data or data == b"[DONE]":
            continue
        try:
            chunk = json.loads(data)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        choices = chunk.get("choices", []) if isinstance(chunk, dict) else []
        for choice in choices if isinstance(choices, list) else []:
            delta = choice.get("delta", {}) if isinstance(choice, dict) else {}
            if isinstance(delta, dict):
                cache.remember_calls(delta.get("tool_calls"), query, scope)


class BridgeServer(ThreadingHTTPServer):
    """HTTP server whose listener and upstream are fixed to loopback."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, model: str, upstream_port: int = UPSTREAM_PORT) -> None:
        self.model = model
        self.upstream_port = upstream_port
        self.query_cache = QueryCache()
        super().__init__(("127.0.0.1", 0), BridgeHandler)


class BridgeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, _format: str, *_args: Any) -> None:
        # Request paths, prompts, tool results, and headers are not logged.
        return

    def do_GET(self) -> None:
        if urlsplit(self.path).path != "/v1/models":
            self.send_error(404)
            return
        payload = json.dumps(
            {
                "object": "list",
                "data": [{"id": self.server.model, "object": "model", "owned_by": "local"}],
            },
            separators=(",", ":"),
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/v1/chat/completions":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_error(400, "invalid content length")
            return
        if length <= 0 or length > MAX_BODY_BYTES:
            self.send_error(413, "request body size is outside the accepted range")
            return
        try:
            body = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_error(400, "request body is not valid JSON")
            return
        if not isinstance(body, dict) or not isinstance(body.get("messages"), list):
            self.send_error(400, "request body must contain a messages array")
            return
        if any(not isinstance(message, dict) for message in body["messages"]):
            self.send_error(400, "every message must be an object")
            return
        if body.get("model") != self.server.model:
            self.send_error(400, "request model does not match the selected local model")
            return

        scope = _session_scope(self.headers)
        messages = body["messages"]
        query = latest_user_query(messages)
        if not query:
            repaired, query = repair_tool_only_request(body, self.server.query_cache, scope)
            if repaired:
                print("Restored a real user turn for a matching tool result.", flush=True)

        outgoing = json.dumps(body, separators=(",", ":")).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "*/*",
        }
        upstream = http.client.HTTPConnection(
            UPSTREAM_HOST, self.server.upstream_port, timeout=900
        )
        try:
            upstream.request("POST", "/v1/chat/completions", body=outgoing, headers=headers)
            response = upstream.getresponse()
        except (OSError, http.client.HTTPException) as error:
            upstream.close()
            self.send_error(502, f"loopback model service unavailable ({type(error).__name__})")
            return

        if response.status != 200:
            payload = response.read(MAX_BODY_BYTES + 1)
            if len(payload) > MAX_BODY_BYTES:
                payload = b'{"error":{"message":"upstream error response exceeded size limit"}}'
                status = 502
            else:
                status = response.status
            self.send_response(status, response.reason)
            self.send_header("Content-Type", response.getheader("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            upstream.close()
            return

        if body.get("stream") is True:
            self._stream_response(response, upstream, query, scope)
            return

        payload = response.read(MAX_BODY_BYTES + 1)
        upstream.close()
        if len(payload) > MAX_BODY_BYTES:
            self.send_error(502, "upstream response exceeded size limit")
            return
        try:
            decoded = json.loads(payload)
        except (json.JSONDecodeError, UnicodeDecodeError):
            decoded = {}
        choices = decoded.get("choices", []) if isinstance(decoded, dict) else []
        for choice in choices if isinstance(choices, list) else []:
            message = choice.get("message", {}) if isinstance(choice, dict) else {}
            if isinstance(message, dict):
                self.server.query_cache.remember_calls(
                    message.get("tool_calls"), query, scope
                )
        self.send_response(response.status, response.reason)
        self.send_header("Content-Type", response.getheader("Content-Type", "application/json"))
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _stream_response(
        self,
        response: http.client.HTTPResponse,
        upstream: http.client.HTTPConnection,
        query: str,
        scope: str,
    ) -> None:
        self.send_response(response.status, response.reason)
        self.send_header("Content-Type", response.getheader("Content-Type", "text/event-stream"))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        event_buffer = bytearray()
        try:
            while True:
                chunk = response.read1(8192)
                if not chunk:
                    break
                self.wfile.write(f"{len(chunk):X}\r\n".encode("ascii"))
                self.wfile.write(chunk)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
                event_buffer.extend(chunk)
                while b"\n\n" in event_buffer or b"\r\n\r\n" in event_buffer:
                    separator = b"\r\n\r\n" if b"\r\n\r\n" in event_buffer else b"\n\n"
                    event, _, rest = event_buffer.partition(separator)
                    _capture_sse_event(event, self.server.query_cache, query, scope)
                    event_buffer = bytearray(rest)
                if len(event_buffer) > MAX_SSE_EVENT_BYTES:
                    event_buffer.clear()
            if event_buffer:
                _capture_sse_event(bytes(event_buffer), self.server.query_cache, query, scope)
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass  # The downstream client ended the session; close the upstream below.
        finally:
            upstream.close()


def start_bridge_server(model: str, upstream_port: int = UPSTREAM_PORT) -> BridgeServer:
    return BridgeServer(model, upstream_port)


def provider_config(model: str, base_url: str) -> dict[str, Any]:
    """Return project/session-only OpenCode config for one compatible model."""
    return {
        "$schema": "https://opencode.ai/config.json",
        "model": "toolkit-local/local",
        "providers": {
            "toolkit-local": {
                "name": "Local model through tool-turn bridge",
                "package": "@opencode/ai/providers/openai-compatible",
                "settings": {"baseURL": base_url},
                "models": {
                    "local": {
                        "modelID": model,
                        "capabilities": {
                            "tools": True,
                            "input": ["text"],
                            "output": ["text"],
                        },
                    }
                },
            }
        },
    }
