# Provider access and recovery

| Route | Observed result | Use in this batch |
|---|---|---|
| KCL arc:lite / arc:chat / arc:apex | Working | Separate answer configurations; arc:apex is the common judge. |
| OpenRouter Nemotron free | Working; zero-price routing and returned cost checked | Complete final answers only. |
| Groq Qwen free | Intermittent output-token-per-minute 429; recovered with bounded retries | Same saved request and original 1,000-token cap; completed answers never regenerated. |
| Google Gemma native non-streaming | Initial high-demand 503; 1 complete recovery answer | Failed attempts retained. Same frozen model/messages and generation parameters. |
| Google Gemma OpenAI-compatible transport | Initial high-demand 503; 1 complete recovery answer | The BN76 clinical request later completed with the original message text and explicit minimal thinking. |
| Google Gemma native SSE | 20 complete answers; intermittent HTTP or in-stream 503 | Same model/messages/minimal thinking. A stream ending in an error is rejected even when HTTP was 200. |
| OpenRouter exact Gemma free | Access check returned 429 from its shared upstream pool | No clinical case call on this route. |
| NVIDIA NIM exact Gemma | Access check timed out | No clinical case call on this route. |

No paid fallback was enabled. Endpoint failures, truncated responses and validation failures remain in the local raw archive. A successful access probe does not guarantee that every subsequent clinical request will complete.

BN60 is a separate generation failure: a repetitive visible fragment reached MAX_TOKENS at the original cap. Its as-returned assessment is separate from completed answers; this is no longer an unresolved HTTP outage. See `GENERATION_FAILURE_ANALYSIS.md`.

Compatibility transport settings follow the [official Google API documentation](https://aistudio.google.com/docs/openai); original clinical message text and explicit minimal thinking were preserved.

Evidence: `provider_checks/history/`, `provider_checks/alternatives/`, `GOOGLE_SMOKE_*.json`, `calls/generation/` and `TRANSPORT_RECOVERY.json`. Header credentials were not recorded.
