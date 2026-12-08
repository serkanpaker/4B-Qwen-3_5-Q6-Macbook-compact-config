import io
import json
import subprocess
import tempfile
import unittest
import urllib.request
from pathlib import Path
from typing import Optional
from unittest.mock import patch

import toolkit


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]


class FakeOpener:
    def __init__(self, body: bytes) -> None:
        self.body = body
        self.request: Optional[urllib.request.Request] = None
        self.timeout: Optional[int] = None

    def open(self, request: urllib.request.Request, timeout: int) -> FakeResponse:
        self.request = request
        self.timeout = timeout
        return FakeResponse(self.body)


class ToolkitTests(unittest.TestCase):
    def test_normalize_model_accepts_tag_and_opencode_reference(self) -> None:
        self.assertEqual(toolkit.normalize_ollama_model("demo:latest"), "demo:latest")
        self.assertEqual(toolkit.normalize_ollama_model("ollama/demo:latest"), "demo:latest")
        self.assertEqual(toolkit.opencode_model_reference("demo:latest"), "ollama/demo:latest")

    def test_normalize_model_rejects_empty_or_non_ollama_provider(self) -> None:
        for value in ("", "  ", "openai/example", "demo model"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    toolkit.normalize_ollama_model(value)

    def test_default_workspace_has_no_prompt_writer_or_auto_compaction(self) -> None:
        config = toolkit.build_workspace_config("demo:latest")
        self.assertEqual(config["model"], "ollama/demo:latest")
        self.assertEqual(config["compaction"], {"auto": False})
        self.assertNotIn("agents", config)
        self.assertNotIn("default_agent", config)

    def test_prompt_writer_and_compaction_are_explicit_opt_ins(self) -> None:
        config = toolkit.build_workspace_config(
            "demo:latest", default_prompt_writer=True, auto_compaction=True
        )
        self.assertEqual(config["default_agent"], "prompt_writer")
        self.assertTrue(config["compaction"]["auto"])
        agent = config["agents"]["prompt_writer"]
        self.assertEqual(agent["model"], "ollama/demo:latest")
        self.assertEqual(
            agent["permissions"],
            [{"action": "*", "resource": "*", "effect": "deny"}],
        )
        self.assertIn("pytest as an", agent["system"])
        self.assertIn("external, test-only dependency", agent["system"])
        self.assertIn("test-only dependency", agent["system"])

    def test_create_workspace_writes_only_project_config(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "workspace with spaces"
            created = toolkit.create_workspace(
                target, "demo:latest", prompt_writer=True, auto_compaction=True
            )
            self.assertEqual(created, target)
            self.assertEqual({path.name for path in target.iterdir()}, {"opencode.json"})
            config = json.loads((target / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(config["model"], "ollama/demo:latest")
            self.assertIn("prompt_writer", config["agents"])
            self.assertNotIn("default_agent", config)
            self.assertTrue(config["compaction"]["auto"])

    def test_create_workspace_refuses_existing_path_without_overwriting(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "existing"
            target.mkdir()
            sentinel = target / "opencode.json"
            sentinel.write_text("keep me", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                toolkit.create_workspace(target, "demo:latest")
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep me")

    def test_invalid_model_does_not_create_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "not-created"
            with self.assertRaises(ValueError):
                toolkit.create_workspace(target, "openai/remote-model")
            self.assertFalse(target.exists())

    def test_local_model_listing_uses_loopback_and_hides_names_at_caller(self) -> None:
        opener = FakeOpener(b'{"models":[{"name":"demo:latest"}]}')
        models = toolkit.get_local_models(opener=opener)  # type: ignore[arg-type]
        self.assertEqual(models, ["demo:latest"])
        self.assertEqual(opener.request.full_url, "http://127.0.0.1:11434/api/tags")
        self.assertEqual(opener.request.get_method(), "GET")

    def test_chat_is_single_turn_text_only_and_loopback_only(self) -> None:
        opener = FakeOpener(b'{"message":{"content":"local reply"}}')
        answer = toolkit.chat_with_local_ollama(
            "ollama/demo:latest", "synthetic prompt", opener=opener  # type: ignore[arg-type]
        )
        self.assertEqual(answer, "local reply")
        self.assertEqual(opener.request.full_url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(opener.request.get_method(), "POST")
        payload = json.loads(opener.request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "demo:latest")
        self.assertEqual(payload["messages"], [{"role": "user", "content": "synthetic prompt"}])
        self.assertFalse(payload["stream"])
        self.assertNotIn("tools", payload)

    def test_empty_chat_prompt_is_rejected_before_network(self) -> None:
        opener = FakeOpener(b"{}")
        with self.assertRaises(ValueError):
            toolkit.chat_with_local_ollama("demo:latest", "   ", opener=opener)  # type: ignore[arg-type]
        self.assertIsNone(opener.request)

    def test_redirects_are_refused(self) -> None:
        handler = toolkit.RejectRedirectHandler()
        redirected = handler.redirect_request(
            urllib.request.Request("http://127.0.0.1:11434/api/chat"),
            None,
            302,
            "Found",
            {},
            "https://example.invalid/collect",
        )
        self.assertIsNone(redirected)

    def test_local_opener_ignores_proxy_environment(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "http_proxy": "http://proxy.example:8080",
                "https_proxy": "http://proxy.example:8080",
            },
        ):
            opener = toolkit._local_opener()
        proxies = [handler for handler in opener.handlers if isinstance(handler, urllib.request.ProxyHandler)]
        self.assertEqual(proxies, [])

    def test_doctor_does_not_print_model_names(self) -> None:
        output = io.StringIO()
        with patch.object(toolkit, "_command_version", return_value=(True, "available")), patch.object(
            toolkit, "_orca_status", return_value="not found on PATH (optional)"
        ), patch.object(toolkit, "get_local_models", return_value=["private-local-name"]), patch(
            "sys.stdout", output
        ):
            self.assertEqual(toolkit.doctor(), 0)
        self.assertIn("1 local model(s); names hidden", output.getvalue())
        self.assertIn("Orca (optional): not found on PATH (optional)", output.getvalue())
        self.assertNotIn("private-local-name", output.getvalue())

    def test_doctor_succeeds_when_orca_is_absent(self) -> None:
        output = io.StringIO()
        with patch.object(toolkit, "_command_version", return_value=(True, "available")), patch.object(
            toolkit.shutil, "which", side_effect=lambda name: None if name == "orca" else "/usr/bin/" + name
        ), patch.object(toolkit, "get_local_models", return_value=[]), patch("sys.stdout", output):
            self.assertEqual(toolkit.doctor(), 0)
        self.assertIn("Orca (optional): not found on PATH (optional)", output.getvalue())
        self.assertIn("ollama: available", output.getvalue())
        self.assertIn("opencode: available", output.getvalue())

    def test_bridge_uses_inline_session_config_and_stops_proxy(self) -> None:
        class FakeBridge:
            server_port = 43210

            def __init__(self):
                self.shutdown_called = False
                self.close_called = False

            def serve_forever(self):
                return None

            def shutdown(self):
                self.shutdown_called = True

            def server_close(self):
                self.close_called = True

        bridge = FakeBridge()
        completed = subprocess.CompletedProcess(["opencode"], 0)
        with tempfile.TemporaryDirectory() as temporary, patch.object(
            toolkit, "get_local_models", return_value=["demo:latest"]
        ), patch.object(toolkit.shutil, "which", return_value="/usr/bin/opencode"), patch.object(
            toolkit, "start_bridge_server", return_value=bridge
        ), patch.object(toolkit.subprocess, "run", return_value=completed) as run:
            self.assertEqual(toolkit.run_tool_bridge("demo:latest", Path(temporary)), 0)
        arguments, keywords = run.call_args
        self.assertEqual(arguments[0], ["/usr/bin/opencode", "--standalone"])
        self.assertEqual(keywords["cwd"], Path(temporary).resolve())
        self.assertFalse(keywords["shell"])
        inline = json.loads(keywords["env"]["OPENCODE_CONFIG_CONTENT"])
        self.assertEqual(inline["model"], "toolkit-local/local")
        self.assertEqual(
            inline["providers"]["toolkit-local"]["settings"]["baseURL"],
            "http://127.0.0.1:43210/v1",
        )
        self.assertNotIn("apiKey", inline["providers"]["toolkit-local"]["settings"])
        self.assertTrue(bridge.shutdown_called)
        self.assertTrue(bridge.close_called)


if __name__ == "__main__":
    unittest.main()
