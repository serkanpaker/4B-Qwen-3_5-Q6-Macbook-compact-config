# Qwen 3.5 4B Q6: Local Troubleshooting History

This note records the confirmed setup and tests behind the local Qwen troubleshooting work. It is a public project history, not a copy of the private chat or configuration. It omits host paths, account details, session identifiers, prompts, transcripts, credentials, and raw request bodies.

## Test setup

- Tests ran on a MacBook with Orca 1.4.292, OpenCode 2.4.5, and Ollama.
- The local test model was Qwen 3.5 4B Q6, downloaded from Hugging Face as a GGUF and imported into Ollama. Model weights are not bundled with this toolkit. The [official Qwen3.5-4B model card](https://huggingface.co/Qwen/Qwen3.5-4B) describes the base model, not the separate local Q6 test file.
- The effective model configuration used a 24,576-token context limit and a 512-token output limit. `reasoning_effort` was set to `none` for the Qwen model. The configured endpoint was local Ollama.
- A separate scratch Ollama configuration used a 57,344-token context setting. It was a local test configuration, not a replacement for the normal setup and not part of this toolkit.
- No model download was needed during the troubleshooting runs. The model is a test dependency only; this repository does not redistribute weights.

## Chronology

### Download and local Ollama bring-up

The initial setup downloaded a Q6 GGUF from Hugging Face and imported it into Ollama through both the CLI and local API. The setup record does not preserve a download timestamp precise enough to report.

The recorded setup sequence was:

- Download the Q6 GGUF from Hugging Face.
- Import the local file into Ollama with the CLI and local API, then confirm Ollama can load it.
- Begin with an 8,192-token context setting, then create the 24,576-token test configuration.
- Run the isolated CLI launcher before checking the same local Qwen 3.5 4B Q6 model through native OpenCode and Orca.

An isolated OpenCode CLI launcher in a fresh test directory kept early terminal runs separate from the user's configuration. Two reported completions took 5.639 seconds and 5.401 seconds. One cancelled generation returned HTTP 499. These are individual run observations, not a throughput benchmark. A later native OpenCode request measured at 18,552 tokens was accepted by Ollama.

### Native OpenCode failures and initial controls

On December 6–7, 2026, OpenCode logged three Ollama errors with the Qwen model: December 6 at 18:36 and 18:44 UTC, and December 7 at 06:09 UTC. Each saved session contained a nonempty plain user message before the failed request. The request that Ollama rejected was not captured, so the saved conversation does not establish the exact outbound message shape that triggered the error.

The last successful requests before those failures used 24,110, 21,530, and 22,972 tokens when input and cache-read counts were combined. That was close to the configured 24,576-token context window. This made context pressure a plausible lead, but did not prove that truncation caused the errors.

Standalone and native no-tools probes confirmed that the local Qwen model could answer ordinary short requests. A small global model-body setting, `reasoning_effort: none`, was read back in both paths. This established basic generation, not tool correctness or long-session reliability.

### Jinja request-shape probe

The user later encountered this template error again in Orca: `While executing CallExpression at line 79, column 24 ... raise_exception('No user query found in messages.') ... Error: Jinja Exception: No user query found in messages.` The published Qwen3.5-4B chat template contains this guard. A sanitized read of the matching historical Orca/OpenCode2 transcript found three entries in order: one ordinary user message of about 10,000 characters, one tool event, then an error entry. This proves the conversation had a real user turn before the error, but the saved transcript does not contain the outbound HTTP request body. It cannot show whether that user turn was retained in the request Ollama rejected.

A temporary loopback-only proxy forwarded requests to local Ollama and saved metadata only: endpoint class, role order, user-turn categories, tool counts, a rough character-count token estimate, HTTP status, and fixed error classification. It recorded no message text, headers, credentials, or session IDs. The proxy was stopped after testing and did not become a permanent routing layer.

Controlled probes found:

- A fresh native Orca tool cycle sent a continuation request with roles `[system, user, assistant, tool]`, one ordinary user turn, one tool call/result, and HTTP 200. The user query was still present when the tool result was serialized.
- A separate ordinary follow-up appeared in a request with both user turns retained. The next tool-result continuation also returned HTTP 200.
- The final native chat completed with two user turns, two tool events, two assistant replies, and no error. The synthetic answers matched the expected row count, sum, largest group, and value; the test file was unchanged.
- A synthetic user message consisting only of a `<tool_response>…</tool_response>` wrapper returned HTTP 500 with `no user query found in messages`; adding ordinary text returned HTTP 200.

The current [Ollama Qwen renderer](https://github.com/ollama/ollama/blob/main/model/renderers/qwen35.go) contains an analogous validation rule that accepts a user turn unless it is exactly wrapped as a tool response. The official [Qwen3.5-4B chat template](https://huggingface.co/Qwen/Qwen3.5-4B/blob/main/chat_template.jinja) used for this model family contains the matching `raise_exception` guard. The related [Ollama issue #18303](https://github.com/ollama/ollama/issues/18303) describes the tool-only-history failure pattern. Other upstream reports describe a tool-call continuation with no plain user message and context pruning that drops the user turn while retaining tool results ([Ollama issue #17778](https://github.com/ollama/ollama/issues/17778), [Ollama issue #18107](https://github.com/ollama/ollama/issues/18107), [Qwen Code issue #9438](https://github.com/QwenLM/qwen-code/issues/9438)). These sources establish plausible request shapes and the renderer behavior, not the cause of this local incident. The exact failed request body remains unavailable, so neither context exhaustion nor OpenCode message construction is confirmed.

### Qwen template rejects a request with no plain user turn

The reported Orca error comes from Qwen template validation before normal generation. The official [Qwen3.5-4B chat template](https://huggingface.co/Qwen/Qwen3.5-4B/blob/main/chat_template.jinja) searches the submitted history for a `user` message whose trimmed content is not only a `<tool_response>…</tool_response>` wrapper. If no such message exists, it raises `No user query found in messages.` The matching [Ollama Qwen test template](https://github.com/ollama/ollama/blob/main/model/renderers/testdata/qwen38_chat_template.jinja) contains the same guard. Upstream reports describe a tool-only-history failure without truncation and a separate context-truncation path that drops the user query ([issue #18303](https://github.com/ollama/ollama/issues/18303), [issue #18107](https://github.com/ollama/ollama/issues/18107)).

The historical Orca transcript had one ordinary user entry before a tool event and error. The outbound body remains unavailable, so transcript order cannot establish whether the rejected request contained that user turn. Recent successful context counts near 24,576 tokens made pruning plausible, but the failure itself has no measured token count.

In a fresh controlled Orca/OpenCode2 session, the local model completed a read-only tool cycle and a separate user follow-up. The captured requests retained the ordinary user turn alongside assistant and tool messages and returned HTTP 200. This shows that the normal native path can preserve user content in the tested configuration; it does not explain the historical error. No project or global production configuration was changed, and no client fix is established. Do not insert fabricated user text or increase context blindly.

### Forced missing-user reproduction and repaired terminal fallback

A later deterministic comparison used an Orca-managed terminal running OpenCode 2 CLI and the real local Ollama service. The test read a harmless fixture. In the baseline, fault injection removed user-role messages from the tool-result continuation and disabled the repair. The fixture read completed, then Ollama returned HTTP 500 with `Jinja Exception: No user query found in messages.` This reproduces the failure when a tool-only continuation reaches the template.

In the repaired run, the same user-turn removal was injected. A loopback proxy restored the actual earlier user query matched by tool-call ID, placed it after the leading system message, and preserved the assistant/tool messages and result. The terminal displayed the fixture's expected token exactly, and the OpenCode step stopped normally. This was an Orca-managed terminal fallback, not native structured chat. The native Orca route was not routed through this proxy, so the result does not establish a native chat repair or explain the historical outbound body.

The portable bridge is opt-in, model-neutral, loopback-only, and session-scoped through a child-process OpenCode configuration. Its bounded query cache exists only in memory for one run. It does not modify global or project configuration files and does not log prompt text, tool results, headers, or credentials. A local synthetic HTTP/SSE test also checked tool-call ID capture, restoration ordering, preserved tool output, stream termination, and `[DONE]` forwarding.

### Tool adapters and invalid tool JSON

Several Qwen profiles were tried in scratch configurations:

- `qwen_no_tools` used the local Qwen model with a deny-all permission rule. It was used for prompt-only and continuation checks.
- `qwen_cli_bridge` used a two-step limit and a local `provider_cli_bridge` MCP adapter. Native OpenCode sessions recorded successful bridge tool calls through multiple configured backends. A separate bridge experiment was also exercised from an Orca terminal.
- A Claude-specific bridge prototype was also kept in scratch configuration. These bridge experiments remained separate from the final prompt-writer route; the replay described below made no bridge calls.
- The bridge adapter pinned its CLI routes to Codex GPT-6 Luna medium, Claude Haiku 5.5, and Antigravity Gemini 4 Hydrogen medium. These are the CLI-selected route identities; a returned model name was not treated as verified runtime identity. A later tool-call run reached the bridge but did not produce a complete post-tool assistant rendering in the native view, so that route remained only partially verified.
- The global OpenCode configuration also exposed `kaggle`, `huggingface`, and `memory` MCP entries. Those services were not used by the final no-tools prompt-writer replay. Credential values and provider configuration are intentionally omitted.

One December 6 OpenCode log entry mentioned invalid tool JSON, but it had no usable model or agent metadata. The retained records do not tie that entry to the Qwen model, and they do not establish that malformed tool JSON caused the Jinja failures. Bridge calls completed in the recorded tests, but no general reliability claim is made for model-generated tool arguments.

### Context and compaction experiments

The global OpenCode configuration had automatic compaction disabled and pruning enabled. The affected project configuration later enabled `compaction.auto: true`; it did not set an explicit keep budget or buffer. OpenCode’s [configuration documentation](https://opencode.ai/docs/config/) describes these as separate controls.

In a scratch comparison, a long ordinary prompt produced requests of 22,787 tokens with automatic compaction off and 22,754 tokens with it on. After another long user turn, the auto-compaction case sent a smaller request of 12,916 tokens. Metadata showed both a plain summarized user message and the latest plain user message; Ollama returned HTTP 200. This verified that one synthetic compaction request preserved a normal user turn. The bridge-focused test did not return a final user-facing answer after its tool calls, so that run did not verify answer delivery after compaction.

Scratch configurations also tried alternate keep and buffer values, including a 6,144-token retained tail and a 2,048-token candidate. These candidates did not establish a consistent improvement and were not applied to the project configuration. A 57,344-token local model variant was tested separately; the normal Qwen model remained at 24,576 tokens. No sustained throughput or latency benchmark was run.

A deny-all synthetic session completed one literal `Continue` after a successful compaction and retained its test marker. This shows that the tested scratch path could continue in that case. It does not establish that every existing conversation can recover from `nothing to compact`, or that old sessions inherit new project defaults. Existing sessions preserve their stored agent selection.

### Native Orca repeated-read loop and project default

The user reported that a native chat kept repeating a file-reading announcement and remained active. Local session metadata showed the affected recurrence was still using the `build` agent with the Qwen model; it contained 25 assistant messages, 24 compaction records, and repeated read/tool activity. The saved read activity did not prove the exact file contents or establish a model-template cause. The active run was interrupted through OpenCode’s supported session interrupt; its history was preserved.

The OpenCode log contained eight `nothing to compact` entries on December 7. Only one could be matched to the Qwen model; seven lacked model metadata. Three older matches on November 11 were associated with a different local model. These counts do not establish that every reported UI repetition came from the same session or model.

The Qwen Prompt Writer profile already existed in global configuration with the local Qwen model and a deny-all permission rule. The global default agent remained unset. The affected project had previously fallen back to `build` for new sessions. A one-line project-local change set `default_agent` to `qwen_prompt_writer`; the global default was left unchanged. A backup was made before the edit.

A fresh native Orca session launched from the project without an agent or model override persisted `qwen_prompt_writer` and the local Qwen model. It completed with one assistant response, no tool calls, and an idle/done state. The replay produced a prompt draft but did not execute the underlying task. Its scope still needed human review, so this run is evidence for routing and loop containment, not approval of the draft or a general prompt-quality evaluation. The old chat was not resumed or modified.

## Confirmed current state

- The project-local OpenCode default is `qwen_prompt_writer`; the global default is unset.
- The project keeps automatic compaction enabled. No explicit keep or buffer override was adopted.
- The prompt-writer profile is configured for the local Qwen test model and denies tool use.
- The standard local model configuration remains at 24,576 context and 512 output tokens.
- Temporary request-capture and scratch routing experiments were not made permanent. The proxy used for the metadata trace was stopped.
- The Qwen model and its larger-context scratch variant are not bundled with this toolkit.

## Open questions and limits

- The exact outbound body for the historical Jinja failures was not captured. Tool-only follow-up, pruning of the only user turn, and wrapper-only user content are documented failure shapes, but none is confirmed as the cause of the user's native OpenCode/Orca error.
- `nothing to compact` appeared in local logs during the same period, but some records lacked model or agent metadata. The reported long-running UI behavior and that log phrase cannot be attributed to one specific model path across every occurrence.
- Compaction succeeded on controlled synthetic input. An earlier bridge-oriented A/B did not verify a final answer after its tool round; the later forced terminal fallback did. Neither result validates all existing or oversized sessions.
- The single invalid-tool-JSON log entry could not be tied to Qwen. No fix for malformed model tool arguments was established.
- No comprehensive throughput, memory, or latency benchmark was run.
- Public issue reports and upstream code are useful context; they are not evidence that the same bug caused this local incident.

## References

- [Official Qwen3.5-4B model card](https://huggingface.co/Qwen/Qwen3.5-4B). It documents the base model, not the separate Q6 GGUF imported for local testing.
- [Ollama project](https://github.com/ollama/ollama)
- [Ollama Qwen renderer](https://github.com/ollama/ollama/blob/main/model/renderers/qwen35.go)
- [Official Qwen3.5-4B chat template](https://huggingface.co/Qwen/Qwen3.5-4B/blob/main/chat_template.jinja)
- [Ollama issue #18303: tool-only history and missing user query](https://github.com/ollama/ollama/issues/18303)
- [Ollama issue #18107: context truncation and missing user query](https://github.com/ollama/ollama/issues/18107)
- [Ollama issue #17778: Qwen renderer and tool-loop reports](https://github.com/ollama/ollama/issues/17778)
- [Qwen Code issue #9438: user message dropped after tool call](https://github.com/QwenLM/qwen-code/issues/9438)
- [OpenCode project](https://github.com/anomalyco/opencode), [configuration documentation](https://opencode.ai/docs/config/), and [agent permissions documentation](https://opencode.ai/docs/agents/)
- [Orca official documentation](https://orca.dev/docs)
