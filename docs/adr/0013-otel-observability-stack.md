# ADR-0013 — OpenTelemetry-based, vendor-neutral observability

**Status:** Accepted

## Context
Observability is a non-functional invariant (100% of requests traced, every model
call attributable). Agent behavior is non-deterministic and multi-step, so
debugging requires end-to-end causal traces and per-step reasoning detail that
generic APM doesn't capture. We also must avoid lock-in to any one observability
vendor across local and cloud deployments.

## Decision
Standardize on **OpenTelemetry** for traces, metrics, and logs, with `traceId`/
`tenantId`/`goalId` propagated from the gateway through every service, agent step,
and event. Export to a **vendor-neutral** backend (Prometheus/Grafana/Tempo/Loki
self-hosted, or a managed OTLP vendor). The **domain event stream doubles as the
audit/replay log**. Add **AI-specific telemetry**: per-step model/prompt-template/
token/cost/tool/retrieved-doc records, routing-decision rationale, and quality
signals (feedback, eval scores, faithfulness flags).

## Consequences
- **Positive:** full replay/debugging of agent runs; no vendor lock-in; consistent
  across all deploy profiles; cost/audit fall out of the same pipeline.
- **Negative:** instrumentation discipline required everywhere; high event volume
  needs sampling and careful P1-scrubbing to control cost and protect privacy.

## Alternatives considered
- **A single proprietary APM vendor:** rejected — lock-in, weak local-first story,
  poor fit for AI-specific traces.
- **Ad-hoc logging only:** rejected — cannot reconstruct multi-agent causality.
