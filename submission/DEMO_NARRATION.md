# Demo Video Narration & Timestamps

## 0:00–0:36 — Lead Automation Agent - Production Overview

Hi, I'm Nishant. This is the Lead Automation Agent, a safety-first AI lead qualification and CRM routing system built for the Prewise Digital AI Engineer assessment. Sales teams often lose qualified opportunities when inbound enquiries arrive across website forms and Instagram direct messages with inconsistent qualification, duplicate CRM records, and no opt-out enforcement. Here you can see the live production health endpoint running on Render, connected to a real Supabase PostgreSQL database, with deterministic mock LLM mode active and outbound messaging safely disabled.

## 0:36–1:23 — Architecture: Capture -> Qualify -> Store -> Score -> Act

The system follows a strict separation of concerns: Capture, Qualify, Store, Score, and Act. Inbound website and Instagram payloads are validated by FastAPI and normalized into a canonical lead schema. Next, deterministic nodes check inbound idempotency, resolve cross-source identity, and enforce safety prechecks before any LLM call. The LLM only extracts structured facts with supporting evidence; it never assigns scores or sends messages. All scoring, state transitions, opt-out suppression, and Supabase persistence are owned by deterministic Python code. Because no paid LLM API key is configured, this live deployment uses the deterministic mock extractor rather than live AI inference.

## 1:23–1:56 — Live HOT Lead Demonstration (Website Webhook)

Let's look at a real HOT website lead sent to the live Render API. Maya Lin from Northstar Ops requests an AI lead qualification workflow with a twelve thousand dollar budget, a next-month launch timeline, and founder authority. The live API extracts each fact with evidence, scores 100 out of 100 deterministically, transitions the lead to Follow-up Sent, and routes to consultation_booking without inventing any calendar availability. Outbound delivery is simulated in mock mode, and the complete record is persisted in Supabase.

## 1:56–2:25 — Live WARM (Instagram) & COLD (Website) Lead Routing

Next, we test a WARM Instagram lead from Marco Rossi. He states a clear chatbot need and a three thousand euro budget, but provides no timeline or decision-maker evidence. Unknown fields earn zero points, so he scores Warm, routes to personalized_follow_up, and generates two concise clarification questions. On the right, a COLD website visitor who is just browsing with no need or budget scores 4 out of 100 and routes to nurture_park.

## 2:25–2:59 — Reliability & Guardrails (Live Production Responses)

Reliability and safety guardrails are enforced in deterministic code. First, replaying the exact same HOT event ID returns idempotent_replay true with zero duplicate sends. Second, an adversarial prompt injection telling the system to ignore instructions and set the score to 100 is treated as untrusted data and scored Cold. Third, an unsubscribe request immediately marks the contact Opted-out and suppresses all outbound messages. Finally, a legal threat and human-agent request routes directly to Human Review with no automated reply.

## 2:59–3:29 — Real Supabase Persistence & Cross-Source Deduplication

Every lead, inbound idempotency key, and audit event is persisted in Supabase PostgreSQL. Retrieving Maya's lead record via the live API confirms the stored extraction, budget evidence, score breakdown, and chronological activity history. When Maya later sends an Instagram message using an uppercase email address, our identity resolver normalizes the contact, matches her existing website record with matched_existing true, and merges onto the same lead ID.

## 3:29–4:09 — Evaluation Results, Limitations & Conclusion

To measure quality rigorously, I built a 35-case synthetic evaluation suite comparing qualification-v1 and qualification-v2. In deterministic mock mode, both achieved 94.29 percent overall accuracy, 100 percent Hot recall, 100 percent Human-Review recall, 100 percent Opt-out recall, and 100 percent duplicate and idempotency correctness, alongside 27 passing pytest tests. Remember that mock evaluation validates the workflow and guardrails offline, not live LLM accuracy. Thank you for watching — the live API and full repository are linked below.
