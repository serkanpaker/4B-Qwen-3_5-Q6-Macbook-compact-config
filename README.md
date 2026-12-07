# 4B Qwen 3.5 Q6: MacBook Compact Config and Local LLM Troubleshooting

This repository documents a MacBook setup using Qwen 3.5 4B Q6 with Ollama, OpenCode, and optional Orca. It combines a local command-line toolkit with the troubleshooting history, reproducible probes, project-scoped fixes, and limits. The Ollama and OpenCode CLI workflow works without Orca; Orca is a supported optional desktop interface for opening the same workspace.

Start with the [problem history and fixes](TROUBLESHOOTING.md), then use the [editable workflow diagrams](WORKFLOWS.drawio) for setup and diagnosis. Preview them as a [two-page PDF](WORKFLOWS.pdf), [local setup image](WORKFLOWS-PAGE-1.png), or [troubleshooting image](WORKFLOWS-PAGE-2.png). The [visual check report](VISUAL-CHECK.md) lists the structural and render checks.

The toolkit has no Python package dependencies. It does not change your global OpenCode configuration, install a model, download model weights, or start an agent automatically. It never prints the contents of your OpenCode config.

## Requirements

- Python 3.9 or newer
- Ollama for the local doctor and direct chat commands
- OpenCode 2 for native OpenCode sessions and generated workspaces
- Orca is optional. If you install it, put its CLI on `PATH` for status checks. If the CLI is absent, the doctor reports that fact and continues normally. You can also use the same generated workspace with Orca's desktop interface.

You provide the Ollama model tag when you run a command. The repository contains no model-specific default. Tested on a MacBook with OpenCode, Ollama, Orca, and Qwen 3.5 4B Q6. No model weights or model files are included.

## Launchers

On macOS, double-click `qwen-local-llm-toolkit.command` to open the interactive menu. From Terminal, use `./qwen-local-llm-toolkit.sh doctor` or `./qwen-local-llm-toolkit.sh --help`. These launchers work without Orca installed.

On Windows, double-click `qwen-local-llm-toolkit.bat` for the interactive menu. The batch launcher intentionally takes no command-line arguments. For scripted commands, use PowerShell with `py -3 toolkit.py doctor` or `py -3 toolkit.py --help`.

On Linux, run `./qwen-local-llm-toolkit.sh` or `python3 toolkit.py --help`.

## Check the local setup

```sh
python3 toolkit.py doctor
python3 toolkit.py doctor --model 'your-local-model:tag'
```

The doctor checks Python, OpenCode, Ollama, and the local Ollama API at `127.0.0.1:11434`. It also reports Orca status when its CLI is available, but a missing Orca command does not make the check fail. It reports the number of local models without printing their names. If you pass `--model`, it reports whether that model is installed. It checks only for the OpenCode config folder and does not read or display config contents.

## Problems and solutions

- **Missing user query:** Earlier native requests failed, but their exact rejected request body was not captured. A controlled synthetic message containing only a tool-response wrapper reproduced Ollama's `no user query found in messages` error. Ordinary user text passed, so the reproduction identifies a failure mode, not a proven cause of the earlier incidents.
- **Repeated task execution:** A fresh native Orca chat using a project-default prompt writer with every tool action denied returned a prompt draft without executing the underlying task. This also avoided falling back to the general build agent in that project.
- **Compaction:** Controlled project tests confirmed one compacted request retained a plain user turn and returned successfully. They do not establish that compaction fixes every long-session issue or provide a speed benchmark.

The [full troubleshooting record](TROUBLESHOOTING.md) includes the setup, chronology, tests, references, and unresolved limits.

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

## Scope and privacy

All toolkit network requests go to the local Ollama loopback endpoint. The direct chat command sends only the prompt and selected model to that local endpoint. The doctor makes local status/version checks and does not read config credentials. Setup only creates a new folder chosen by you.

This repository does not include provider CLI adapters. Such adapters can send prompts or task data to external services and need separate provider credentials and explicit routing choices. The toolkit does not require Orca, automatically register workspaces with Orca, launch agents, enable tools globally, or run autonomous workflows.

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
- Optional desktop integration: [Orca project site](https://orca.dev/) and [Orca source repository](https://github.com/stablyai/orca)
