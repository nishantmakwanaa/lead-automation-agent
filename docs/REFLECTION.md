# Half-Page Reflection

## What worked well
Separating LLM extraction from deterministic policy, scoring, state transitions, and outbound delivery eliminated an entire class of prompt-injection and hallucination risks. Using an explicit 12-node LangGraph workflow made every decision observable, testable, and auditable without multi-agent overhead. Building the 35-case evaluation harness early also surfaced three real bugs during development: missing-budget leads scoring as Hot, plural abuse terms bypassing the safety precheck, and low-score Cold leads unnecessarily routing to Human Review.

## Measured latency and estimated cost
In deterministic mock mode (`MockDeterministicLLMAdapter`, 35 synthetic cases), median end-to-end workflow latency was **~7.8–8.8 ms** (p95 **~11.8–26.9 ms**). Using `gpt-4o-mini` pricing assumptions ($0.15/1M input tokens, $0.60/1M output tokens), estimated cost per lead is **$0.000046–$0.000050** (~$0.05 per 1,000 leads), with bypassed policy cases incurring zero LLM cost. Live OpenAI API calls will add network latency (typically 400–1,200 ms) and slightly higher token counts due to full prompt framing.

## Limitations
1. **Mock vs. live LLM**: Without a configured `LLM_API_KEY`, evaluation runs against `MockDeterministicLLMAdapter`, which validates the workflow, rubric, and guardrails but does not measure live LLM extraction accuracy on unseen phrasing.
2. **Mocked external integrations**: Outbound messaging and consultation booking are mocked by default (`OUTBOUND_ENABLED=false`) and do not connect to live Instagram Graph API or Google Calendar.
3. **Rule-based precheck**: Regex-based safety prechecks are fast and deterministic, but subtle sarcasm or non-English complaints would benefit from a lightweight classifier or human-review fallback.

## Next steps
1. Run `lead-eval` against live `gpt-4o-mini` / `gpt-4.1-mini` with a funded API key and compare against the mock baseline.
2. Add a Supabase migration SQL file and run integration tests against a staging Postgres instance.
3. Wire optional Langfuse tracing spans around `extract_qualification_data` with PII redaction enabled.
4. Add a lightweight operator dashboard for reviewing the `Handed Over` queue and feeding corrections back into `data/eval_dataset_v1.json`.
