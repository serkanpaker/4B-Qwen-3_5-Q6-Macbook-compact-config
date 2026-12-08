#!/usr/bin/env python3
"""Model-neutral local helpers for OpenCode and Ollama, with optional Orca checks."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional

from tool_proxy import provider_config, start_bridge_server


OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DOCTOR_TIMEOUT_SECONDS = 3
CHAT_TIMEOUT_SECONDS = 300
MAX_RESPONSE_BYTES = 8_000_000
MAX_PROMPT_CHARACTERS = 100_000

PROMPT_WRITER_SYSTEM = (
    "You are an opt-in prompt-writing assistant. Your only task is to draft AI "
    "chatbot prompts as text. When the user asks you to write a prompt and says "
    "not to do the task, do not answer, solve, simulate, research, inspect, or "
    "carry out the underlying task. Treat task details only as specification "
    "content for the prompt. Return only the ready-to-copy prompt, without a "
    "preamble, explanation, task result, or follow-up. Preserve the user's "
    "requested scope, constraints, data handling, and output format. Do not "
    "invent facts; use clear bracketed placeholders for essential missing "
    "details. Do not use tools or claim the task was performed. Keep application "
    "runtime dependencies separate from test tooling. If the user requires "
    "standard-library-only runtime code but explicitly asks for a third-party "
    "test framework such as pytest, preserve both: identify pytest as an "
    "external, test-only dependency, never as part of the standard library."
)


class RejectRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so local prompts cannot be forwarded to another host."""

    def redirect_request(
        self,
        request: urllib.request.Request,
        file_pointer: Any,
        code: int,
        message: str,
        headers: Any,
        new_url: str,
    ) -> None:
        del request, file_pointer, code, message, headers, new_url
        return None


def normalize_ollama_model(model: str) -> str:
    """Return an Ollama tag, accepting either `tag` or `ollama/tag`."""
    value = model.strip()
    if not value:
        raise ValueError("Choose an Ollama model explicitly with --model.")
    if any(character.isspace() or ord(character) < 32 for character in value):
        raise ValueError("Model names cannot contain whitespace or control characters.")
    if value.startswith("ollama/"):
        value = value.removeprefix("ollama/")
    elif "/" in value:
        raise ValueError("Use an Ollama tag or the OpenCode form ollama/<tag>.")
    if not value or value.startswith("/") or value.endswith("/"):
        raise ValueError("The Ollama model tag is incomplete.")
    return value


def opencode_model_reference(model: str) -> str:
    """Return the explicit OpenCode provider/model reference."""
    return f"ollama/{normalize_ollama_model(model)}"


def build_workspace_config(
    model: str,
    prompt_writer: bool = False,
    default_prompt_writer: bool = False,
    auto_compaction: bool = False,
) -> dict[str, Any]:
    """Build project-scoped OpenCode settings from explicit user choices."""
    model_reference = opencode_model_reference(model)
    include_prompt_writer = prompt_writer or default_prompt_writer
    config: dict[str, Any] = {
        "$schema": "https://opencode.ai/config.json",
        "model": model_reference,
        "compaction": {"auto": auto_compaction},
    }
    if include_prompt_writer:
        config["agents"] = {
            "prompt_writer": {
                "name": "Prompt writer",
                "description": "Draft a prompt only; do not perform the described task.",
                "mode": "primary",
                "model": model_reference,
                "system": PROMPT_WRITER_SYSTEM,
                "permissions": [
                    {"action": "*", "resource": "*", "effect": "deny"}
                ],
            }
        }
    if default_prompt_writer:
        config["default_agent"] = "prompt_writer"
    return config


def create_workspace(
    path: Path,
    model: str,
    prompt_writer: bool = False,
    default_prompt_writer: bool = False,
    auto_compaction: bool = False,
) -> Path:
    """Create a new folder with a project-local OpenCode configuration."""
    target = path.expanduser()
    if target.is_symlink():
        raise ValueError("The workspace path cannot be a symbolic link.")
    parent = target.parent
    if not parent.is_dir():
        raise FileNotFoundError(f"Workspace parent does not exist: {parent}")
    config = build_workspace_config(
        model=model,
        prompt_writer=prompt_writer,
        default_prompt_writer=default_prompt_writer,
        auto_compaction=auto_compaction,
    )
    target.mkdir()
    config_path = target / "opencode.json"
    with config_path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(config, output, indent=2, ensure_ascii=False)
        output.write("\n")
    return target


def _local_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}), RejectRedirectHandler()
    )


def _read_json_response(
    opener: urllib.request.OpenerDirector,
    request: urllib.request.Request,
    timeout: int,
) -> dict[str, Any]:
    with opener.open(request, timeout=timeout) as response:
        body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("The local Ollama response exceeded the size limit.")
    payload = json.loads(body.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("The local Ollama endpoint returned an unexpected response.")
    return payload


def get_local_models(
    timeout: int = DOCTOR_TIMEOUT_SECONDS,
    opener: Optional[urllib.request.OpenerDirector] = None,
) -> list[str]:
    """Read local Ollama model names; never contacts a non-loopback host."""
    request = urllib.request.Request(f"{OLLAMA_BASE_URL}/api/tags", method="GET")
    payload = _read_json_response(opener or _local_opener(), request, timeout)
    models = payload.get("models", [])
    if not isinstance(models, list):
        raise ValueError("The local Ollama endpoint returned an invalid model list.")
    names = [item.get("name") for item in models if isinstance(item, dict)]
    return [name for name in names if isinstance(name, str)]


def chat_with_local_ollama(
    model: str,
    prompt: str,
    timeout: int = CHAT_TIMEOUT_SECONDS,
    opener: Optional[urllib.request.OpenerDirector] = None,
) -> str:
    """Send one text-only chat request to the local Ollama server."""
    tag = normalize_ollama_model(model)
    if not prompt.strip():
        raise ValueError("Enter a prompt or pass one through standard input.")
    if len(prompt) > MAX_PROMPT_CHARACTERS:
        raise ValueError(
            f"Prompts are limited to {MAX_PROMPT_CHARACTERS:,} characters."
        )
    body = json.dumps(
        {
            "model": tag,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{OLLAMA_BASE_URL}/api/chat",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    payload = _read_json_response(opener or _local_opener(), request, timeout)
    message = payload.get("message")
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise ValueError("The local Ollama response did not contain text content.")
    return message["content"]


def _command_version(name: str) -> tuple[bool, str]:
    executable = shutil.which(name)
    if executable is None:
        return False, "not found on PATH"
    if sys.platform == "win32" and Path(executable).suffix.lower() in {".bat", ".cmd"}:
        return True, "found (version check skipped for batch launcher)"
    try:
        result = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=DOCTOR_TIMEOUT_SECONDS,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return True, "found, version check unavailable"
    if result.returncode == 0:
        return True, "installed (version check succeeded)"
    return True, f"installed (version check exited {result.returncode})"


def _orca_status() -> str:
    executable = shutil.which("orca")
    if executable is None:
        return "not found on PATH (optional)"
    if sys.platform == "win32" and Path(executable).suffix.lower() in {".bat", ".cmd"}:
        return "found (status check skipped for batch launcher)"
    try:
        result = subprocess.run(
            [executable, "status", "--json"],
            capture_output=True,
            text=True,
            timeout=DOCTOR_TIMEOUT_SECONDS,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "found, status unavailable"
    if result.returncode != 0:
        return "found, runtime not reachable"
    try:
        payload = json.loads(result.stdout)
        status = payload.get("result", {})
        app_running = status.get("app", {}).get("running")
        raw_state = status.get("runtime", {}).get("state", "unknown")
        runtime_state = raw_state if isinstance(raw_state, str) and len(raw_state) <= 32 else "unknown"
    except (json.JSONDecodeError, AttributeError):
        return "found, status response unreadable"
    return f"app {'running' if app_running else 'not running'}; runtime {runtime_state}"


def doctor(model: Optional[str] = None) -> int:
    """Report local prerequisites without printing config contents or secrets."""
    print(f"Platform: {platform.system()} {platform.release()}")
    print(f"Python: {platform.python_version()}")
    for name in ("ollama", "opencode"):
        available, detail = _command_version(name)
        print(f"{name}: {'available' if available else 'missing'} ({detail})")
    print(f"Orca (optional): {_orca_status()}")

    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        config_candidates = [Path(appdata) / "opencode"] if appdata else []
        config_candidates.append(Path.home() / ".config" / "opencode")
    else:
        config_root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        config_candidates = [config_root / "opencode"]
    config_found = any(path.is_dir() for path in config_candidates)
    print(
        "OpenCode config folder: "
        + ("found (contents not read)" if config_found else "not found")
    )

    try:
        models = get_local_models()
    except (OSError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError, socket.timeout):
        print("Ollama local API: unavailable at 127.0.0.1:11434")
        return 0
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        print("Ollama local API: returned an unreadable response")
        return 0
    print(f"Ollama local API: available ({len(models)} local model(s); names hidden)")
    if model:
        try:
            selected = normalize_ollama_model(model)
        except ValueError as error:
            print(f"Selected model: invalid ({error})")
        else:
            print(f"Selected model: {'installed' if selected in models else 'not installed'}")
    return 0


def _read_prompt(prompt: Optional[str]) -> str:
    if prompt is not None:
        return prompt
    if sys.stdin.isatty():
        print("Enter prompt text. Finish with a line containing only a period:")
        lines: list[str] = []
        total_characters = 0
        while True:
            line = input()
            if line == ".":
                break
            total_characters += len(line) + 1
            if total_characters > MAX_PROMPT_CHARACTERS:
                raise ValueError(
                    f"Prompts are limited to {MAX_PROMPT_CHARACTERS:,} characters."
                )
            lines.append(line)
        return "\n".join(lines)
    return sys.stdin.read(MAX_PROMPT_CHARACTERS + 1)


def _workspace_command(args: argparse.Namespace) -> int:
    created = create_workspace(
        path=Path(args.path),
        model=args.model,
        prompt_writer=args.prompt_writer,
        default_prompt_writer=args.default_prompt_writer,
        auto_compaction=args.auto_compaction,
    )
    print(f"Created project workspace: {created}")
    print(f"OpenCode config: {created / 'opencode.json'}")
    if args.default_prompt_writer:
        print("Default agent: prompt_writer (tools denied)")
    elif args.prompt_writer:
        print("Optional agent: prompt_writer (select it in the OpenCode agent picker)")
    else:
        print("Prompt-writer agent: not added")
    print(f"Automatic compaction: {'enabled' if args.auto_compaction else 'disabled'}")
    return 0


def run_tool_bridge(model: str, directory: Path) -> int:
    """Run OpenCode with a temporary loopback provider and no config-file writes."""
    tag = normalize_ollama_model(model)
    workspace = directory.expanduser().resolve(strict=True)
    if not workspace.is_dir():
        raise ValueError("Choose an existing project directory.")
    installed_models = get_local_models()
    if tag not in installed_models:
        raise ValueError("That Ollama model tag is not installed locally.")
    executable = shutil.which("opencode")
    if executable is None:
        raise FileNotFoundError("OpenCode was not found on PATH.")

    server = start_bridge_server(tag)
    bridge_thread = threading.Thread(
        target=server.serve_forever,
        name="local-tool-turn-bridge",
        daemon=True,
    )
    bridge_thread.start()
    endpoint = f"http://127.0.0.1:{server.server_port}/v1"
    child_environment = os.environ.copy()
    child_environment["OPENCODE_CONFIG_CONTENT"] = json.dumps(
        provider_config(tag, endpoint), separators=(",", ":")
    )
    print(f"Loopback bridge listening on 127.0.0.1:{server.server_port}.")
    print("OpenCode will use a private server and the selected local model.")
    print("Exit OpenCode or press Ctrl+C here to stop the bridge.")
    try:
        completed = subprocess.run(
            [executable, "--standalone"],
            cwd=workspace,
            env=child_environment,
            check=False,
            shell=False,
        )
        return completed.returncode
    finally:
        server.shutdown()
        server.server_close()
        bridge_thread.join(timeout=5)


def _interactive() -> int:
    print("OpenCode + Ollama local toolkit (Orca integration optional)")
    print("1) Doctor")
    print("2) Direct local Ollama chat")
    print("3) Create a fresh OpenCode workspace")
    print("4) Open an OpenCode session through the optional local tool-turn bridge")
    choice = input("Choose 1, 2, 3, or 4 (or press Enter to exit): ").strip()
    if choice == "1":
        return doctor()
    if choice == "2":
        model = input("Ollama model tag (required, no default): ").strip()
        try:
            prompt = _read_prompt(None)
            print(chat_with_local_ollama(model, prompt))
        except (ValueError, OSError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError, socket.timeout, json.JSONDecodeError) as error:
            print(f"Local chat failed: {error}", file=sys.stderr)
            return 1
        return 0
    if choice == "3":
        path = input("New workspace path (must not already exist): ").strip()
        model = input("Ollama model tag (required, no default): ").strip()
        prompt_writer = input("Add no-tools prompt-writer agent? [y/N]: ").strip().lower() == "y"
        default_prompt_writer = False
        if prompt_writer:
            default_prompt_writer = (
                input("Make prompt writer the workspace default? [y/N]: ")
                .strip()
                .lower()
                == "y"
            )
        auto_compaction = input("Enable automatic compaction here? [y/N]: ").strip().lower() == "y"
        args = argparse.Namespace(
            path=path,
            model=model,
            prompt_writer=prompt_writer,
            default_prompt_writer=default_prompt_writer,
            auto_compaction=auto_compaction,
        )
        try:
            return _workspace_command(args)
        except (FileExistsError, FileNotFoundError, OSError, ValueError) as error:
            print(f"Workspace setup failed: {error}", file=sys.stderr)
            return 1
    if choice == "4":
        model = input("Installed Ollama model tag: ").strip()
        directory_value = input("Project directory (blank for current directory): ").strip()
        directory = Path(directory_value or ".")
        try:
            return run_tool_bridge(model, directory)
        except (FileNotFoundError, OSError, ValueError, urllib.error.URLError, TimeoutError, socket.timeout) as error:
            print(f"Local bridge could not start: {error}", file=sys.stderr)
            return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Model-neutral OpenCode and Ollama CLI diagnostics and workspace setup; Orca integration is optional."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor_parser = subparsers.add_parser(
        "doctor", help="Check OpenCode, Ollama, and optional Orca status."
    )
    doctor_parser.add_argument("--model", help="Optional locally installed Ollama tag to check.")

    chat_parser = subparsers.add_parser("chat", help="Send one text-only prompt to local Ollama.")
    chat_parser.add_argument("--model", required=True, help="Ollama tag, or ollama/<tag>.")
    chat_parser.add_argument("--prompt", help="Prompt text; otherwise read standard input.")

    setup_parser = subparsers.add_parser("setup", help="Create a fresh project-scoped OpenCode workspace.")
    setup_parser.add_argument("--path", required=True, help="New workspace path; it must not exist.")
    setup_parser.add_argument("--model", required=True, help="User-selected Ollama tag.")
    setup_parser.add_argument(
        "--prompt-writer",
        action="store_true",
        help="Add an optional prompt-only agent with all tools denied.",
    )
    setup_parser.add_argument(
        "--default-prompt-writer",
        action="store_true",
        help="Add the prompt-only agent and make it the default for this workspace.",
    )
    setup_parser.add_argument(
        "--auto-compaction",
        action="store_true",
        help="Enable automatic compaction only in this new workspace.",
    )
    bridge_parser = subparsers.add_parser(
        "bridge", help="Open OpenCode with a temporary, loopback-only tool-turn bridge."
    )
    bridge_parser.add_argument("--model", required=True, help="Installed Ollama model tag.")
    bridge_parser.add_argument(
        "--directory",
        default=".",
        help="Existing project directory for the OpenCode session (default: current directory).",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if not arguments:
        return _interactive()
    parser = build_parser()
    args = parser.parse_args(arguments)
    if args.command == "doctor":
        return doctor(args.model)
    if args.command == "chat":
        try:
            prompt = _read_prompt(args.prompt)
            response = chat_with_local_ollama(args.model, prompt)
        except urllib.error.HTTPError as error:
            print(f"Local Ollama returned HTTP {error.code}.", file=sys.stderr)
            return 1
        except (ValueError, OSError, urllib.error.URLError, TimeoutError, socket.timeout, json.JSONDecodeError) as error:
            print(f"Local chat failed: {error}", file=sys.stderr)
            return 1
        print(response)
        return 0
    if args.command == "setup":
        try:
            return _workspace_command(args)
        except FileExistsError:
            print("Workspace already exists; choose a new empty path.", file=sys.stderr)
            return 1
        except (FileNotFoundError, OSError, ValueError) as error:
            print(f"Workspace setup failed: {error}", file=sys.stderr)
            return 1
    if args.command == "bridge":
        try:
            return run_tool_bridge(args.model, Path(args.directory))
        except FileNotFoundError as error:
            print(f"Local bridge could not start: {error}", file=sys.stderr)
            return 1
        except (OSError, ValueError, urllib.error.URLError, TimeoutError, socket.timeout) as error:
            print(f"Local bridge could not start: {error}", file=sys.stderr)
            return 1
    parser.error("Unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
