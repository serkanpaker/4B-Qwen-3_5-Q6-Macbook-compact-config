# 4B Qwen 3.5 Q6: MacBook Compact Config and Local LLM Troubleshooting

This repository documents a MacBook setup using Qwen 3.5 4B Q6 with Ollama, OpenCode, and optional Orca. It combines a local command-line toolkit with the troubleshooting history, reproducible probes, project-scoped fixes, and limits. The Ollama and OpenCode CLI workflow works without Orca; Orca is a supported optional desktop interface for opening the same workspace.

Start with the [problem history and fixes](TROUBLESHOOTING.md), then use the [editable workflow diagrams](WORKFLOWS.drawio) for setup and diagnosis. Preview them as a [three-page PDF](WORKFLOWS.pdf), [local setup image](WORKFLOWS-PAGE-1.png), [troubleshooting image](WORKFLOWS-PAGE-2.png), or [tool-turn bridge evidence image](WORKFLOWS-PAGE-3.png). The [visual check report](VISUAL-CHECK.md) lists the structural and render checks.

## Contents

- [Workflow diagrams](#workflow-diagrams)
- [Problems and solutions](#problems-and-solutions)
- [Requirements and launchers](#requirements)
- [Check the local setup](#check-the-local-setup)
- [Chat with Ollama directly](#chat-with-ollama-directly)
- [Create an OpenCode workspace](#create-and-open-an-opencode-workspace)
- [Run OpenCode with the optional bridge](#run-opencode-with-the-optional-bridge)
- [Test and privacy details](#scope-and-privacy)
- [Full troubleshooting record](TROUBLESHOOTING.md)

## Workflow diagrams

The previews below are embedded from this repository so they appear directly on the GitHub page. Click an image to open the editable three-page Draw.io source.

### Local workflow

[![Local Ollama and OpenCode workflow, with Orca as an optional desktop path](WORKFLOWS-PAGE-1.png)](WORKFLOWS.drawio)

### Troubleshooting map

[![Problems, controlled probes, project-scoped fixes, and evidence limits](WORKFLOWS-PAGE-2.png)](WORKFLOWS.drawio)

### Tool-turn bridge evidence

[![Forced missing-user baseline and repaired terminal fallback](WORKFLOWS-PAGE-3.png)](WORKFLOWS.drawio)

The toolkit has no Python package dependencies. It does not change your global OpenCode configuration, install a model, download model weights, or start an agent automatically. It never prints the contents of your OpenCode config.

## Requirements

- Python 3.9 or newer
- Ollama for the local doctor and direct chat commands
- OpenCode 2 for native OpenCode sessions and generated workspaces
- Orca is optional. If you install it, put its CLI on `PATH` for status checks. If the CLI is absent, the doctor reports that fact and continues normally. You can also use the same generated workspace with Orca's desktop interface.

You provide the Ollama model tag when you run a command. The repository contains no model-specific default. Tested on a MacBook with OpenCode, Ollama, Orca, and Qwen 3.5 4B Q6. No model weights or model files are included.

## Launchers

On macOS, double-click `qwen-local-llm-toolkit.command` to open the interactive menu. From Terminal, use `./qwen-local-llm-toolkit.sh doctor` or `./qwen-local-llm-toolkit.sh --help`. These launchers work without Orca installed.

On Windows, double-click `qwen-local-llm-toolkit.bat` for the interactive menu. The batch launcher also forwards command-line arguments. For scripted commands, use PowerShell with `py -3 toolkit.py doctor` or `py -3 toolkit.py --help`.

On Linux, run `./qwen-local-llm-toolkit.sh` or `python3 toolkit.py --help`.

## Check the local setup

```sh
python3 toolkit.py doctor
python3 toolkit.py doctor --model 'your-local-model:tag'
```

The doctor checks Python, OpenCode, Ollama, and the local Ollama API at `127.0.0.1:11434`. It also reports Orca status when its CLI is available, but a missing Orca command does not make the check fail. It reports the number of local models without printing their names. If you pass `--model`, it reports whether that model is installed. It checks only for the OpenCode config folder and does not read or display config contents.

## Problems and solutions

### Local model setup

**Problem:** The model needed to run through local Ollama before testing it in the OpenCode CLI and optional Orca interface.

**Action:** Imported Qwen 3.5 4B Q6 into Ollama, selected the local Ollama endpoint, and used a 24,576-token context with a 512-token output limit. The toolkit keeps model selection explicit and distributes no weights.

**Outcome:** Short no-tools prompts worked through both standalone and native paths. This verified basic local generation, not tool reliability or long-session behavior.

### Qwen template rejects a request with no plain user turn

**Problem:** The request failed with `Jinja Exception: No user query found in messages.` Qwen 3.5 4B's template rejects a history with no ordinary user query. A tool-result-only user wrapper is one demonstrated failing shape, but an earlier user message can make a normal tool continuation valid.

**Evidence:** The sanitized historical Orca/OpenCode2 transcript contained one ordinary user message, one tool event, then the Jinja error. The saved transcript does not contain the failed HTTP request body, so this order does not prove what Ollama received. A controlled synthetic wrapper-only request returned HTTP 500; adding ordinary user text returned HTTP 200.

A fresh native Orca control used OpenCode 2.4.5, Ollama 0.40.14, and Orca 1.4.292 in an isolated project with a read-only synthetic CSV agent. A loopback-only metadata proxy captured a tool-continuation request with roles `[system, user, assistant, tool]`, one ordinary user turn, one tool call/result, and HTTP 200. A separate ordinary follow-up retained both user turns, and its next tool-result request also returned HTTP 200. The final chat produced the expected synthetic counts and group, with no error and no file changes. The rough message-text estimate was about 9,000 token-equivalents using characters divided by four, not a tokenizer measurement; no compaction or truncation fields were present.

**Resolution status:** The Qwen guard is confirmed, and a normal native Orca tool cycle plus follow-up succeeded. A later forced terminal comparison verified the opt-in bridge when the user turn was deliberately removed. The historical request shape and native client behavior remain unconfirmed. See the [full incident record](TROUBLESHOOTING.md#qwen-template-rejects-a-request-with-no-plain-user-turn), including the terminal-only comparison, and the diagnostic diagram below.

### Long sessions and compaction

**Problem:** Recent successful requests used 24,110, 21,530, and 22,972 combined input/cache-read tokens against the 24,576-token context. Logs also included `nothing to compact`, but available records did not connect every entry to the same model or agent.

**Action:** Enabled automatic compaction in the affected project only. One controlled test preserved a plain user turn and returned HTTP 200; a synthetic continuation also succeeded.

**Resolution status:** The project-level configuration worked in those controlled cases. It is not a general long-session fix or a latency benchmark, and existing chats retain their saved agent choice.

### Repeated file-reading and task execution in Orca

**Problem:** A native Orca chat kept announcing file reads and remained active while using the general build agent with tool activity.

**Fix:** Set the project default to the prompt-writer agent and denied all tool actions. A fresh native Orca chat returned a prompt draft with no tool calls and did not execute the underlying task. The global default and older chat were left unchanged.

**Resolution status:** Routing and loop containment were verified for a fresh project chat. The draft still needed human review, and existing chats keep their stored agent selection.

### Tool-call JSON and final-answer rendering

**Problem:** One invalid-tool-JSON log lacked usable model or agent metadata. A separate bridge experiment reached tool calls but did not render a complete post-tool answer in the native view.

**Action:** Kept bridge experiments out of the portable toolkit and used the no-tools prompt-writer route for prompt drafting.

**Resolution status:** No general fix for malformed tool arguments or post-tool rendering was established. The history records these as open limits.

Read [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for the chronology, exact test conditions, references, and detailed limits.

## Chat with Ollama directly

```sh
python3 toolkit.py chat --model 'your-local-model:tag' --prompt 'Reply with a short local smoke-test message.'
```

This sends one user message to `http://127.0.0.1:11434/api/chat`, with streaming and tool calls disabled. The endpoint is fixed to loopback; redirects are refused. The command does not contact OpenCode, Orca, or a remote provider. Use `--prompt` or pipe text through standard input. No prompt history is saved by the toolkit.

## Create and open an OpenCode workspace

```sh
python3 toolkit.py setup \
  --path ../opencode-scratch \
  --model 'your-local-model:tag' \
  --prompt-writer \
  --auto-compaction
```

The path must be new, and its parent directory must already exist. Setup writes only a project-level `opencode.json`; it does not overwrite an existing folder and does not edit global settings. Start OpenCode directly with the new workspace path:

```sh
opencode ../opencode-scratch
```

Run the workspace directly with OpenCode CLI, or open the same project folder in Orca if you use its desktop interface. The project-level settings are kept with the workspace for either route.

`--prompt-writer` adds an optional `prompt_writer` agent with all tool actions denied. Select it in the OpenCode agent picker when you want prompt drafting. Add `--default-prompt-writer` to also make it the default for this workspace. Add `--auto-compaction` only when you want automatic compaction enabled in this workspace. Both settings are off by default. The generated workspace config uses the model tag you supplied.

## Run OpenCode with the optional bridge

The interactive launcher menu offers **Open an OpenCode session through the optional local tool-turn bridge**. It asks for an installed model tag and an existing project directory, then opens OpenCode in a private terminal server. You can also start it from a terminal:

```sh
python3 toolkit.py bridge --model 'your-local-model:tag' --directory /path/to/project
```

The bridge listens on a randomly assigned `127.0.0.1` port and forwards compatible chat requests only to Ollama at `127.0.0.1:11434`. OpenCode receives the provider configuration through its child-process environment; the toolkit does not write project or global config files. Exit OpenCode or press `Ctrl+C` in the launcher terminal to stop the listener. The bridge is off by default.

When a tool-result continuation has no ordinary user turn, the bridge restores the actual earlier user text only when a matching tool-call ID exists in that bridge process's cache. It keeps an initial system message first and preserves assistant/tool messages and tool results. It does not fabricate text. The cache is in memory, limited to 512 entries, ignores queries over 100,000 characters, and ends when the bridge exits. The bridge logs only startup and restoration status, not prompts, tool output, headers, model credentials, or session IDs.

OpenCode still uses the selected project's and user's existing settings and permissions. The bridge changes only the selected local provider for this session; it does not make tools safe or change their permissions. Review the OpenCode workspace and permission prompts before using tools. Other local processes can reach loopback services while they are running. Python and shell launchers were checked on macOS; Linux and Windows runtime behavior remains unverified.

The bridge option was validated with OpenCode v2.4.5's standalone mode and a synthetic local provider entry. The real-model terminal comparison is recorded separately in the troubleshooting history. Native structured-chat routing through the bridge has not been tested.

## Scope and privacy

All toolkit network requests go to the local Ollama loopback endpoint. The direct chat command sends only the prompt and selected model to that local endpoint. The optional bridge also forwards only the selected OpenAI-compatible model requests to that local endpoint. The doctor makes local status/version checks and does not read config credentials. Setup only creates a new folder chosen by you.

This repository does not include provider CLI adapters. Such adapters can send prompts or task data to external services and need separate provider credentials and explicit routing choices. The toolkit does not require Orca, automatically register workspaces with Orca, launch agents, enable tools globally, or run autonomous workflows.

## Tests

Run the standard-library test suite with:

```sh
python3 -m unittest discover -s tests -v
```

The suite uses `unittest`; it checks the bridge against a synthetic local HTTP/SSE model server and stubs other service boundaries. A local integration smoke test can be run with a model you already have installed:

```sh
python3 toolkit.py chat --model 'your-local-model:tag' --prompt 'Reply exactly: local smoke test passed.'
```

The `.bat` launcher is included but has not been run in a native Windows environment. The Python code and shell launchers are tested on macOS; Windows users should use Python 3.9 or newer and the commands above if the double-click launcher is unavailable.

## Official documentation

- [Qwen3.5-4B model card](https://huggingface.co/Qwen/Qwen3.5-4B) and the [QwenLM GitHub organization](https://github.com/QwenLM)
- [Ollama documentation](https://docs.ollama.com/) and [Ollama source repository](https://github.com/ollama/ollama)
- [OpenCode configuration](https://opencode.ai/docs/config/), [provider setup](https://opencode.ai/docs/providers/), [CLI](https://opencode.ai/docs/cli/), and [source repository](https://github.com/anomalyco/opencode)
- Optional desktop integration: [Orca project site](https://orca.dev/) and [Orca source repository](https://github.com/stablyai/orca)
