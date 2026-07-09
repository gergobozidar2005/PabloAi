# 22 — Operational Readiness

**Phase 2 / M6.** Closes readiness-review **M12** (SLOs/DR/thresholds promised, not
provided). Supplies concrete SLOs/SLAs, error budgets, RPO/RTO per data class,
disaster recovery, backup strategy, monitoring/alert thresholds, runbooks, and
incident response. Builds on [Observability §22–24](05-infrastructure.md#observability)
and [Failure Recovery §29](07-reliability-and-quality.md#29-failure-recovery-strategy).

> Numbers are **V1 targets** (revisited per phase); they are commitments the design
> can meet, and they drive alerting and capacity.

---

## 22.1 SLOs & error budgets

Measured on the control/API plane; agent *quality* SLOs are in
[Evaluation §23](23-evaluation-framework.md).

| SLO | Target (V1) | Window | Error budget |
|---|---|---|---|
| **API availability** (2xx/3xx + intended 4xx over total) | 99.9% | 30 d | 43.2 min/30 d |
| **Goal-submission success** (`202` within budget) | 99.9% | 30 d | — |
| **First-token latency** (single-agent) | p95 ≤ 1.5 s | 30 d rolling | — |
| **Orchestration overhead** (our code, non-model) | p95 ≤ 150 ms | 30 d | — |
| **Retrieval latency** | p95 ≤ 600 ms | 30 d | — |
| **Goal completion** (non-error terminal / started, excl. user cancel) | ≥ 99% | 30 d | — |
| **Durable-state loss** | 0 | always | hard invariant |

- **Error-budget policy:** if a 30-day budget is >50% consumed, non-critical
  releases pause and reliability work is prioritized (a Google-SRE-style policy).
  Budget burn drives alerting (§22.5), not raw resource metrics.
- **V2 raises** API availability to 99.95%.

## 22.2 SLAs (external commitments)

- **Standard tenants:** 99.9% monthly API availability; best-effort support.
- **Enterprise tenants:** 99.95% (multi-cell), signed support response times,
  published maintenance windows, and a status page. SLAs are a **subset** of
  internal SLOs (we run tighter internally than we promise), leaving headroom.

---

## 22.3 RPO / RTO per data class (closes review M12)

| Data class | RPO (max data loss) | RTO (max downtime) | How |
|---|---|---|---|
| **Workflow/goal state, effect ledger** | **≈ 0** | ≤ 15 min | Transactional outbox + synchronous commit + PITR; resume from checkpoint ([§13.7](13-planning-engine.md#137-execution-lifecycle), [ADR-0016](../adr/0016-durable-resumable-workflows.md)) |
| **IAM (tenants/users/keys)** | ≤ 1 min | ≤ 15 min | Synchronous replica + PITR |
| **Sessions/messages/working memory** | ≤ 5 min | ≤ 30 min | PITR; Redis is cache (re-warms) |
| **Long-term memory, KB docs/embeddings** | ≤ 1 h | ≤ 4 h | PITR + object-store snapshots; embeddings re-derivable from source |
| **Cost/audit records** | ≤ 5 min | ≤ 1 h | Partitioned, replicated; audit also mirrored to immutable store |
| **Traces/metrics/logs** | best-effort | best-effort | Observability pipeline (not a system of record) |

RPO≈0 for money/effect-critical state is the load-bearing guarantee; everything
else is tiered to cost.

---

## 22.4 Disaster recovery & backup

- **Backups:** Postgres **PITR** (continuous WAL archiving) + daily base backups;
  object-storage **versioning + cross-region replication** for enterprise/residency
  tenants; nightly logical dumps of small critical tables.
- **Restore is tested**, not assumed: a **monthly automated restore drill** into an
  isolated environment validates RPO/RTO; a failed drill is an incident.
- **Cell isolation** limits blast radius: one cell's failure never takes down
  others ([ADR-0012](../adr/0012-cell-based-scaling.md)); DR routes new work to
  healthy cells where residency permits.
- **Region loss runbook** (§22.6): promote replica / rebuild cell from IaC + PITR;
  documented, rehearsed, with an owner.
- **Backup retention** defines the residual hard-delete latency for erasure
  ([§17.9](17-data-architecture.md#179-hard-delete--erasure-pipeline-gdpr-grade)):
  default 35 days, then backups purged.

---

## 22.5 Monitoring & alert thresholds (concrete)

Alerts fire on **symptoms** (SLO burn) first; resource alerts are secondary. All
alerts are actionable and link a runbook (§22.6).

| Alert | Condition | Severity | Action |
|---|---|---|---|
| API availability burn | error-budget burn rate > 2% / 1 h | **P1** | page on-call |
| First-token latency | p95 > 1.5 s for 10 min | P2 | investigate router/providers |
| Provider failure | one provider error-rate > 20% for 5 min | P2 | Router failover auto; confirm |
| Budget/cost spike | tenant hourly cost > 3× 7-day baseline | P2 | inspect for runaway/abuse |
| Queue backlog | step-queue drain time > 2 s for 10 min | P2 | scale workers |
| DLQ growth | dead-letter rate > 0.1% of events | P2 | inspect poison events |
| Vector latency | KB retrieval p95 > 400 ms | P3 | check pgvector → migration trigger |
| Tenant-isolation probe | any cross-tenant read in synthetic test | **P1/security** | halt + incident |
| Erasure SLA | erasure job pending > 24 h | P2 | compliance follow-up |
| Sandbox saturation | sandbox pool > 90% for 10 min | P2 | scale pool / cap tenant |
| Cert/secret expiry | < 14 days to expiry | P2 | rotate |

Golden signals (RED/USE) per service + **synthetic probes** for J1–J5 journeys
(submit a canned goal end-to-end every minute).

---

## 22.6 Runbooks

Each alert links a runbook with: symptom, dashboards, diagnosis steps, mitigation,
rollback, and escalation. Baseline runbook set (V1):

- **Provider outage / rate-limit storm** → verify Router failover, adjust weights,
  enable local fallback.
- **Cost runaway / suspected abuse** → identify tenant/goal, apply emergency budget
  cap, cancel offending goals, review.
- **Region/cell loss** → promote replica / rebuild from IaC + PITR; reroute.
- **Datastore degradation** → failover to replica; enable read-from-cache
  degradation; throttle writes.
- **DLQ spike** → inspect poison payload, fix consumer, replay from DLQ.
- **Security incident** (isolation probe fail, injection abuse, secret exposure)
  → §22.7.
- **Deploy rollback** → repin previous image + prompt versions; feature-flag off.

Runbooks are living docs, reviewed after every incident (§22.7 post-mortem).

---

## 22.7 Incident response

- **Severity levels:** P1 (user-facing outage / data or security risk — page
  immediately, 15-min ack), P2 (degraded — business-hours page), P3 (minor).
- **On-call rotation** with defined ack/resolve targets and escalation chain.
- **Comms:** status page + tenant notifications for P1; internal incident channel.
- **Security incidents** additionally trigger: containment (revoke/rotate, isolate
  cell/tenant, kill-switch a malicious plugin [§26](26-security-completion.md)),
  forensic capture from the audit log, and regulator/customer notification per DPA
  where required.
- **Blameless post-mortem** within 5 business days for every P1/P2, producing
  action items and runbook updates; recurring causes feed the tech-debt register
  ([§34](09-risks-and-technical-debt.md#34-technical-debt-strategy)).
