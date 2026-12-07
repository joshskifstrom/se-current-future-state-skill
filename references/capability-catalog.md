# Twilio capability catalog

> **Index, not proof.** Every build re-verifies each claim live against the sources in `sources-policy.md`, and `validate.py` fails on any check not dated today. Update this file whenever a live check finds something new.

Pain → capability → outcome, at the level an exec or architect needs. **Validated**
rows were checked against twilio.com/docs through the twilio-docs MCP on the date
shown. **Unvalidated** rows must be checked with the MCP before they go into a
customer document. Once checked, record the URL and date here so the catalog keeps
growing.

Copy the `what` text (trimmed to the account's context) into `account.capabilities[]`.

## Validated (2026-11-30)

Re-verified 2026-11-30. Additions: ConversationRelay TTS = Google/Amazon/ElevenLabs, STT = Google/Deepgram; CI Rule Execution webhook, ≤5 operators per rule; Orchestrator channels: voice call, recording, SMS, RCS, WhatsApp, chat (classic bridge). **Not yet available: Voice - Conference, Email, Video**. Voice Insights call summary `disconnected_by` = who hung up.


| ID | Capability | What it does (doc-backed) | Typical pains it answers | Docs |
|---|---|---|---|---|
| CAP_PV | Programmable Voice | Inbound and outbound PSTN/SIP calling, TwiML, status callbacks | Telephony foundation | https://www.twilio.com/docs/voice |
| CAP_CR | ConversationRelay | Real-time STT (Google, Deepgram) and TTS (Google, Amazon, ElevenLabs) over WebSocket to your own LLM app; interruption handling; DTMF detection (`dtmf` message) **and** outbound digits (`sendDigits`); multi-language | Extra media hops (WebRTC rooms, media-stream plumbing), latency, IVR navigation for outbound bots, vendor sprawl | https://www.twilio.com/docs/voice/conversationrelay |
| CAP_TAC | Twilio Agent Connect (TAC) | Python/TypeScript SDK connecting an existing LLM agent to Twilio channels, Conversation Memory and Orchestrator; packages for AWS (Strands/Bedrock), Microsoft Foundry and Google Cloud; escalation to Flex. Was called "Twilio AI connector" on calls. | "We already have an agent; how do we plug it in?" | https://www.twilio.com/docs/conversations/agent-connect/overview |
| CAP_COR | Conversation Orchestrator | Captures voice, SMS and WhatsApp traffic into conversations (capture rules, TwiML or API); grouping types: by participant addresses + channel (default), by addresses, by profile (recommended for production). **Grouping type can't be changed after creation.** Links a memory store and intelligence configs. | Fragmented interactions, configuring analysis across many numbers | https://www.twilio.com/docs/conversations/orchestrator/concepts/core |
| CAP_CI | Conversation Intelligence | GenAI language operators: Twilio-authored (Sentiment, Summary, and others) or custom (prompt + TEXT, JSON or CLASSIFICATION output + parameters); run real-time or post-conversation; context from Memory and Enterprise Knowledge; versioned (pin a version). Defaults to GPT-5.4-mini (Summary uses GPT-4o-mini). | No visibility into calls, manual QA, compliance checks, bot scoring | https://www.twilio.com/docs/conversations/intelligence/language-operators |
| CAP_CINS | Conversation Insights (**public beta**) | Aggregation API across conversations; register numeric custom-operator fields as custom measures (Sum/Avg/Min/Max). 3 custom measure slots by default; not backfilled; data available about 15 minutes after events. Not HIPAA- or PCI-eligible. | "Macro view, not call by call"; AI vs. human comparisons | https://www.twilio.com/docs/conversations/intelligence/conversation-insights |
| CAP_MEM | Conversation Memory | Unified profile per customer: traits and identifiers (factual) plus observations and summaries (conversational); identity resolution across channels with priority (user_id > email > phone); Recall API (semantic + lexical) mid-conversation; observation reconciliation | Callers start over, no context on handoff, lead enrichment | https://www.twilio.com/docs/conversations/memory |
| CAP_EK | Enterprise Knowledge | Org-wide knowledge base (URLs, PDFs, text) searched at runtime to ground agents and operators | Agents or operators lack policy and product context | https://www.twilio.com/docs/conversations/memory/key-terms |
| CAP_VI | Voice Insights Advanced Features | Time-series call metrics (jitter, packet loss, MOS, RTT), call progress events, call summaries (incl. who hung up), Voice Insights API, Annotations. **Data kept 30 days.** Extra cost. | Call quality, why calls fail, duration and transfer analytics | https://www.twilio.com/docs/voice/voice-insights/advanced-features |
| CAP_VI_TRUST | Voice Insights: Trust & Engagement Insights | Answer-rate heatmap, call answer funnel (Short < 6 s, Engaged > 60 s), human-answer rate with AMD, filters by Voice Integrity and Branded Calling | Outbound answer rates, separating short and no-engagement calls | https://www.twilio.com/docs/voice/voice-insights/voice-insights-trust-engagement-insights |
| CAP_ES | Event Streams | Subscribe to Twilio events; sinks: webhook, Amazon Kinesis, Segment | Long-term retention, own warehouse/observability (Dynatrace, Datadog) | https://www.twilio.com/docs/events/event-streams/sink-resource |
| CAP_TRUST | Voice Trust (SHAKEN/STIR, Voice Integrity, Branded Calling, CNAM) | A-level attestation signing; registers numbers with US carrier analytics (T-Mobile, Verizon, AT&T) to reduce spam labels; brand name and logo on supported devices | Low answer rates, spam labeling, carrier blocking | https://www.twilio.com/docs/voice/spam-monitoring-with-voiceintegrity |

## Validated (2026-12-01)

Added for an AI warm-transfer use case. Also re-confirmed on 2026-12-01: ConversationRelay `<Parameter>` → `customParameters` in the setup message; `end` message with `handoffData` → `<Connect action>` callback for the transfer; Dial `callerId` may be the To/From of the current call (not for inbound SIP); Voice Recording external storage (AWS S3, per sub account, no Twilio copy, error 53611 if creds are missing); Orchestrator active capture via `conversationConfiguration` on `<ConversationRelay>` (don't also use voice capture rules: double STT).

| ID | Capability | What it does (doc-backed) | Typical pains it answers | Docs |
|---|---|---|---|---|
| CAP_CRI | Conversation Relay Insights (Voice Insights) | Dashboard and per-call summary for ConversationRelay: response time split into network / STT / application / TTS, interruptions, silent calls, top errors, virtual vs. human agent. **Requires Voice Insights Advanced Features.** Not HIPAA eligible. | "Is the latency us or Twilio?", spotting degraded runs of AI calls | https://www.twilio.com/docs/voice/voice-insights/conversation-relay-insights-dashboard |
| CAP_MSG | Programmable Messaging (SMS) | Messages API + Messaging Services; US 10DLC requires A2P 10DLC brand + campaign registration (toll-free and short code are separate programs) | Text fallback, continue-by-text, follow-ups | https://www.twilio.com/docs/messaging/compliance/a2p-10dlc |

## Unvalidated: check with the MCP before use

| Capability | Typical pains |
|---|---|
| MMS, RCS, WhatsApp (SMS now validated as CAP_MSG) | Rich follow-ups, omnichannel |
| Verify | OTP, account security, authentication in IVR or agent flows |
| Lookup v2 | Line type, SIM swap, fraud, number validation before outreach |
| Flex + TaskRouter | Human contact center, AI-to-human escalation and routing |
| Studio | Low-code call and message flows |
| Elastic SIP Trunking / Interconnect | BYO carrier and PBX connectivity |
| SendGrid / Twilio Email | Email channel |
| Segment | CDP, identity across web and app (note: a heavy lift if the only need is phone-number identity) |
| PII redaction in Orchestrator | **Roadmap; do not publish dates** |
