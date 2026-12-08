import io
import json
import threading
from contextlib import redirect_stdout
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from tool_proxy import BridgeServer, QueryCache, repair_tool_only_request


class FakeModelHandler(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, _format, *_args):
        return

    def do_POST(self):
        length = int(self.headers["Content-Length"])
        body = json.loads(self.rfile.read(length))
        self.server.requests.append(body)
        if body.get("stream"):
            if any(message.get("role") == "tool" for message in body["messages"]):
                events = [
                    b'data: {"choices":[{"delta":{"content":"fixture-value"},"finish_reason":null}]}\n\n',
                    b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n',
                    b"data: [DONE]\n\n",
                ]
            else:
                events = [
                    b'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"fixture-call-1","type":"function","function":{"name":"read","arguments":"{}"}}]},"finish_reason":null}]}\n\n',
                    b'data: {"choices":[{"delta":{},"finish_reason":"tool_calls"}]}\n\n',
                    b"data: [DONE]\n\n",
                ]
            payload = b"".join(events)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        payload = json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class ToolProxyTests(unittest.TestCase):
    def test_cache_is_scoped_bounded_and_skips_oversized_queries(self):
        cache = QueryCache(max_entries=2)
        cache.remember("id-1", "private prompt A", "session-A")
        cache.remember("id-1", "private prompt B", "session-B")
        self.assertEqual(cache.find([{"role": "tool", "tool_call_id": "id-1"}], "session-A"), "private prompt A")
        self.assertEqual(cache.find([{"role": "tool", "tool_call_id": "id-1"}], "session-B"), "private prompt B")
        cache.remember("id-2", "second")
        cache.remember("id-3", "third")
        self.assertEqual(cache.find([{"role": "tool", "tool_call_id": "id-1"}]), "")
        cache.remember("id-large", "x" * 100_001)
        self.assertEqual(cache.find([{"role": "tool", "tool_call_id": "id-large"}]), "")

    def test_repair_keeps_system_first_and_preserves_tool_result(self):
        cache = QueryCache()
        cache.remember("call-1", "Read the fixture and report its value.")
        body = {
            "messages": [
                {"role": "system", "content": "system prompt"},
                {"role": "assistant", "tool_calls": [{"id": "call-1"}]},
                {"role": "tool", "tool_call_id": "call-1", "content": "fixture-value"},
            ]
        }
        repaired, actual_query = repair_tool_only_request(body, cache)
        self.assertTrue(repaired)
        self.assertEqual(actual_query, "Read the fixture and report its value.")
        self.assertEqual([message["role"] for message in body["messages"]], ["system", "user", "assistant", "tool"])
        self.assertEqual(body["messages"][1]["content"], "Read the fixture and report its value.")
        self.assertEqual(body["messages"][-1]["content"], "fixture-value")

    def test_repair_preserves_query_whitespace(self):
        exact_query = "  keep surrounding spaces\n"
        cache = QueryCache()
        cache.remember("call-whitespace", exact_query)
        body = {"messages": [{"role": "tool", "tool_call_id": "call-whitespace"}]}
        repaired, actual_query = repair_tool_only_request(body, cache)
        self.assertTrue(repaired)
        self.assertEqual(actual_query, exact_query)
        self.assertEqual(body["messages"][0]["content"], exact_query)

    def test_unmatched_tool_turn_is_left_unchanged(self):
        body = {"messages": [{"role": "tool", "tool_call_id": "unknown", "content": "result"}]}
        original = json.loads(json.dumps(body))
        self.assertEqual(repair_tool_only_request(body, QueryCache()), (False, ""))
        self.assertEqual(body, original)

    def test_http_stream_remembers_call_restores_query_and_preserves_sse(self):
        FakeModelHandler.requests = []
        upstream = ThreadingHTTPServer(("127.0.0.1", 0), FakeModelHandler)
        upstream.requests = []
        upstream_thread = threading.Thread(target=upstream.serve_forever, daemon=True)
        upstream_thread.start()
        bridge = BridgeServer("test-model:latest", upstream.server_port)
        bridge_thread = threading.Thread(target=bridge.serve_forever, daemon=True)
        bridge_thread.start()
        base = f"http://127.0.0.1:{bridge.server_port}"
        try:
            with urlopen(f"{base}/v1/models", timeout=3) as response:
                model_list = json.loads(response.read())
            self.assertEqual(model_list["data"][0]["id"], "test-model:latest")

            initial = {
                "model": "test-model:latest",
                "stream": True,
                "messages": [
                    {"role": "system", "content": "system prompt"},
                    {"role": "user", "content": "Read the fixture and report its value."},
                ],
            }
            wrong_model = dict(initial, model="another-model:latest")
            wrong_model_request = Request(
                f"{base}/v1/chat/completions",
                data=json.dumps(wrong_model).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(HTTPError) as error:
                urlopen(wrong_model_request, timeout=3)
            self.assertEqual(error.exception.code, 400)
            self.assertEqual(upstream.requests, [])

            first_request = Request(
                f"{base}/v1/chat/completions",
                data=json.dumps(initial).encode(),
                headers={
                    "Content-Type": "application/json",
                    "x-opencode-session-id": "test-session",
                },
                method="POST",
            )
            with urlopen(first_request, timeout=3) as response:
                first_sse = response.read()
            self.assertIn(b"[DONE]", first_sse)

            continuation = {
                "model": "test-model:latest",
                "stream": True,
                "messages": [
                    {"role": "system", "content": "system prompt"},
                    {"role": "assistant", "tool_calls": [{"id": "fixture-call-1"}]},
                    {"role": "tool", "tool_call_id": "fixture-call-1", "content": "fixture-value"},
                ],
            }
            second_request = Request(
                f"{base}/v1/chat/completions",
                data=json.dumps(continuation).encode(),
                headers={
                    "Content-Type": "application/json",
                    "x-opencode-session-id": "test-session",
                },
                method="POST",
            )
            safe_log = io.StringIO()
            with redirect_stdout(safe_log):
                with urlopen(second_request, timeout=3) as response:
                    second_sse = response.read()
            self.assertIn(b"fixture-value", second_sse)
            self.assertIn(b'"finish_reason":"stop"', second_sse)
            self.assertTrue(second_sse.endswith(b"data: [DONE]\n\n"))
            self.assertEqual(
                safe_log.getvalue(),
                "Restored a real user turn for a matching tool result.\n",
            )

            forwarded = upstream.requests[1]["messages"]
            self.assertEqual([message["role"] for message in forwarded], ["system", "user", "assistant", "tool"])
            self.assertEqual(forwarded[1]["content"], "Read the fixture and report its value.")
            self.assertEqual(forwarded[-1]["content"], "fixture-value")
            self.assertEqual(upstream.server_address[0], "127.0.0.1")
            self.assertEqual(bridge.server_address[0], "127.0.0.1")
        finally:
            bridge.shutdown()
            bridge.server_close()
            bridge_thread.join(timeout=3)
            upstream.shutdown()
            upstream.server_close()
            upstream_thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
