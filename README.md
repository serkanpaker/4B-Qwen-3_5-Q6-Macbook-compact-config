# Local LLM Troubleshooting for Orca, OpenCode, and Ollama

Trace and troubleshoot local LLM problems with Ollama and OpenCode. This repository pairs a model-neutral command-line toolkit with a documented history of failures, reproductions, fixes, and limits. OpenCode and Ollama work on their own; Orca is a supported optional desktop interface for opening the same project workspace.

The [troubleshooting history](HISTORY.md) records the original Qwen 3.5 4B Q6 setup, what failed, what reproduced, which project-scoped changes worked, and what remains unconfirmed.

The toolkit has no Python package dependencies. It does not change your global OpenCode configuration, install a model, download model weights, or start an agent automatically. It never prints the contents of your OpenCode config.

## Requirements

- Python 3.9 or newer
- Ollama for the local doctor and direct chat commands
- OpenCode 2 for native OpenCode sessions and generated workspaces
- Orca is optional. If installed, its CLI can be added to `PATH` so the doctor can report its status. Without the CLI, the doctor reports Orca as unavailable and continues normally.

You provide the Ollama model tag when you run a command. The repository contains no model-specific default. Tested on a MacBook with OpenCode, Ollama, Orca, and Qwen 3.5 4B Q6. No model weights or model files are included.

## Launchers

On macOS, double-click `orca-opencode-toolkit.command` to open the interactive menu. From Terminal, use `./orca-opencode-toolkit.sh doctor` or `./orca-opencode-toolkit.sh --help`. These launcher filenames are retained for compatibility and work without Orca installed.

On Windows, double-click `orca-opencode-toolkit.bat` for the interactive menu. The batch launcher intentionally takes no command-line arguments. For scripted commands, use PowerShell with `py -3 toolkit.py doctor` or `py -3 toolkit.py --help`.

On Linux, run `./orca-opencode-toolkit.sh` or `python3 toolkit.py --help`.

## Check the local setup

```sh
python3 toolkit.py doctor
python3 toolkit.py doctor --model 'your-local-model:tag'
```

The doctor checks Python, OpenCode, Ollama, and the local Ollama API at `127.0.0.1:11434`. It also reports Orca status when available, but a missing Orca command does not make the check fail. It reports the number of local models without printing their names. If you pass `--model`, it reports whether that model is installed. It checks only for the OpenCode config folder and does not read or display config contents.

## What failed and what we learned

- Earlier OpenCode requests to local Ollama failed with a missing-user-query error. A controlled synthetic message containing only a tool-response wrapper reproduced that error, but the exact body from the earlier failures was not saved, so the reproduction is a known failure mode rather than a confirmed cause.
- A prompt-writing agent with all tool actions denied completed a fresh native Orca chat without task execution. Its project-level default also avoided falling back to OpenCode's general build agent.
- Automatic compaction worked in controlled project tests. The history does not claim that it fixes every long-session issue or establishes a speed benchmark.

See [HISTORY.md](HISTORY.md) for the chronology, local test setup, references, and unresolved limits.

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

If you use Orca, open the same project folder there. The project-level OpenCode settings apply when the workspace runs through the CLI or your optional Orca setup.

`--prompt-writer` adds an optional `prompt_writer` agent with all tool actions denied. Select it in the OpenCode agent picker when you want prompt drafting. Add `--default-prompt-writer` to also make it the default for this workspace. Add `--auto-compaction` only when you want automatic compaction enabled in this workspace. Both settings are off by default. The generated workspace config uses the model tag you supplied.

## Scope and privacy

All toolkit network requests go to the local Ollama loopback endpoint. The direct chat command sends only the prompt and selected model to that local endpoint. The doctor makes local status/version checks and does not read config credentials. Setup only creates a new folder chosen by you.

This repository does not include provider CLI adapters. Such adapters can send prompts or task data to external services and need separate provider credentials and explicit routing choices. The toolkit does not require Orca, register workspaces with Orca automatically, launch agents, enable tools globally, or run autonomous workflows.

## Tests

Run the standard-library test suite with:

```sh
python3 -m unittest discover -s tests -v
```

The suite uses `unittest`; local HTTP and diagnostic probes are stubbed at their boundaries. A local integration smoke test can be run with a model you already have installed:

```sh
python3 toolkit.py chat --model 'your-local-model:tag' --prompt 'Reply exactly: local smoke test passed.'
```

The `.bat` launcher is included but has not been run in a native Windows environment. The Python code and shell launchers are tested on macOS; Windows users should use Python 3.9 or newer and the commands above if the double-click launcher is unavailable.

## Official documentation

- [Qwen3.5-4B model card](https://huggingface.co/Qwen/Qwen3.5-4B) and the [QwenLM GitHub organization](https://github.com/QwenLM)
- [Ollama documentation](https://docs.ollama.com/) and [Ollama source repository](https://github.com/ollama/ollama)
- [OpenCode configuration docs](https://opencode.ai/docs/config/) and [OpenCode source repository](https://github.com/anomalyco/opencode)
- Optional integration: [Orca project site](https://orca.dev/) and [Orca source repository](https://github.com/stablyai/orca)
