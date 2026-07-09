# 26 — Security Completion

**Phase 2 / M10.** Completes the security design beyond the layered overview in
[§18 Security Architecture](04-apis-and-security.md#18-security-architecture): a
STRIDE threat model, explicit trust boundaries, secret/KMS/rotation strategy,
supply-chain & dependency policy, and a secure SDLC. Key-management decision
recorded in [ADR-0030](../adr/0030-kms-and-key-management.md). Builds on
[ADR-0009](../adr/0009-authz-rbac-plus-capability-tokens.md),
[ADR-0011](../adr/0011-sandboxed-untrusted-execution.md),
[ADR-0025](../adr/0025-prompt-injection-posture-capability-boundary.md).

---

## 26.1 Trust boundaries

```mermaid
flowchart TB
  subgraph Untrusted
    U[Users / API clients]
    EXTC[Retrieved docs · tool outputs · web pages]
    PLUG[3rd-party plugins / code]
  end
  subgraph Edge["Boundary 1 — Edge"]
    GW[Gateway: TLS, authN, rate-limit]
  end
  subgraph Control["Boundary 2 — Control plane (authZ, tenant scope)"]
    ORCH[Orchestrator / services]
  end
  subgraph Exec["Boundary 3 — Sandbox (untrusted execution)"]
    SBX[Code / browser / tool sandboxes]
    BRK[Egress broker]
  end
  subgraph Data["Boundary 4 — Data (RLS, encryption)"]
    DB[(Stores)] ; SEC[(Secrets/KMS)]
  end
  U --> GW --> ORCH --> DB
  ORCH --> SBX
  EXTC -. untrusted content .-> ORCH
  PLUG --> SBX --> BRK --> DB
  SBX -. no direct egress .- BRK
  ORCH --> SEC
```

Four boundaries: **Edge** (authN/TLS/rate-limit), **Control** (authZ + tenant
scope), **Sandbox** (untrusted execution isolation + egress broker), **Data**
(RLS + encryption + secrets). Every arrow crossing a boundary is authenticated and
least-privilege. Zero-trust between services (mutual auth internally).

---

## 26.2 STRIDE threat model

| STRIDE | Threats | Controls |
|---|---|---|
| **Spoofing** | Forged identity, stolen tokens, agent impersonation | OIDC/OAuth2, short-lived JWTs, hashed revocable API keys, per-goal workload identities, mutual service auth ([§17 AuthN](04-apis-and-security.md#17-authentication--authorization)) |
| **Tampering** | Altered requests, poisoned memory/KB, modified events | TLS everywhere; input/output schema validation; provenance + trust tags on memory ([§14.8](14-working-memory-consistency.md#148-provenance--poisoning-resistance)); immutable audit; signed plugins |
| **Repudiation** | "I didn't do that" | Immutable, tenant-scoped audit log of authz decisions, tool side-effects, admin actions ([§17.3](17-data-architecture.md), [§19](19-event-catalog.md)); trace/correlation IDs |
| **Information disclosure** | Cross-tenant leak, secret exfiltration, prompt-injection data theft | RLS + tenant scoping + isolation tests; **egress broker holds secrets, not tool code** ([§18.2](04-apis-and-security.md#182-secrets-and-the-egress-broker)); encryption at rest/in transit; capability-scoped data access; log P1-scrubbing |
| **Denial of service** | Cost bombs, request floods, sandbox exhaustion | Rate limits, per-tenant budgets & concurrency caps, circuit breakers, timeouts, sandbox pool caps ([§16.4](16-capacity-and-cost-model.md#164-compute-sizing-workers--services), [§24](24-cost-governance.md)) |
| **Elevation of privilege** | Injection→tool-scope escalation, sandbox escape, authz bypass | **Capability tokens as the boundary** ([ADR-0025](../adr/0025-prompt-injection-posture-capability-boundary.md)); human gates on `Dangerous` effects; strong sandbox isolation (gVisor/microVM); central deny-by-default policy engine; least privilege per action |

The **top AI-specific threats** (prompt injection, tool abuse, memory poisoning,
agent recursion, cost exhaustion) each map to a control above and to the specific
mechanisms in §14/§15/§18/§24 — none rely on the model behaving.

---

## 26.3 Secret management

- Secrets (provider keys, DB creds, signing keys, tenant integration creds) live
  **only in a secrets manager** (cloud) / local keychain (local) — never in DB,
  repo, images, or logs.
- **Injected just-in-time**, scoped to the workload; **never handed to untrusted
  sandbox code** — the **egress broker** makes credentialed outbound calls on a
  tool's behalf ([§18.2](04-apis-and-security.md#182-secrets-and-the-egress-broker)).
- **Secret-scanning** is a hard CI gate; a detected secret blocks merge.
- Per-tenant integration secrets are encrypted with per-tenant keys (§26.4).

---

## 26.4 KMS, encryption & key rotation

Recorded in [ADR-0030](../adr/0030-kms-and-key-management.md).

- **Envelope encryption:** a KMS holds root **Key-Encryption-Keys (KEKs)**;
  **Data-Encryption-Keys (DEKs)** encrypt data at rest and are themselves stored
  KEK-encrypted. KMS never exposes KEKs.
- **At rest:** DB, object storage, backups, and caches encrypted (AES-256).
  **Per-tenant DEKs** for enterprise → a tenant's data can be
  cryptographically shredded by destroying its DEK (fast erasure complement to
  [§17.9](17-data-architecture.md#179-hard-delete--erasure-pipeline-gdpr-grade)).
- **In transit:** TLS 1.2+ everywhere, including service-to-service.
- **Rotation:** KEKs rotated on schedule (e.g., annually) and on suspected
  compromise; DEKs re-wrapped without re-encrypting data; provider API keys and
  signing keys rotated on schedule and revocable immediately; JWT signing keys
  rotated with overlapping validity. Rotation is automated and audited;
  cert/secret-expiry alerts at 14 days ([§22.5](22-operational-readiness.md#225-monitoring--alert-thresholds-concrete)).

---

## 26.5 Supply-chain security

- **Signed builds + provenance** (SLSA-style): the same signed artifact is promoted
  staging→prod; image signatures verified at deploy.
- **SBOM** generated per build; dependency inventory tracked.
- **Plugin supply chain:** marketplace plugins are **signed**, scanned, and
  behavior-tested in a sandbox before listing; a **kill-switch** can revoke a
  malicious plugin across all tenants ([§31 marketplace](06-extensibility.md#plugin--agent-marketplaces-core-capability)).
- **Provenance for models/prompts:** every output is attributable to a model +
  `promptTemplateId@version` (audit).

---

## 26.6 Dependency policy

- **Pinned** dependencies (lockfiles); reproducible builds.
- **Automated dependency & vulnerability scanning** in CI; a high/critical CVE
  blocks release; a bounded SLA to patch (e.g., critical ≤ 72 h).
- **Minimal dependencies** for the core/contracts (fewer supply-chain surfaces);
  new dependencies require review (license + maintenance + security posture).
- Regular dependency-update cadence (part of the tech-debt paydown budget,
  [§34](09-risks-and-technical-debt.md#34-technical-debt-strategy)).

---

## 26.7 Secure SDLC

Security is continuous, not a phase:
1. **Design:** threat-model new features against §26.2; new trust boundaries get an
   ADR.
2. **Build:** strict typing, SAST, secret-scanning, dependency scanning in CI
   (hard gates).
3. **Test:** adversarial/red-team evals (injection, jailbreak, malicious tool
   output, [§23.4](23-evaluation-framework.md#234-what-gets-evaluated)); tenant-
   isolation tests; the `/security-review` gate on changes.
4. **Release:** signed artifacts, provenance, SBOM; canary + rollback.
5. **Operate:** immutable audit, anomaly detection, incident response
   ([§22.7](22-operational-readiness.md#227-incident-response)), rotation, restore
   drills.
6. **Learn:** blameless post-mortems feed controls and the golden/adversarial sets
   (every incident becomes a test).

**Compliance readiness** (SOC 2 / GDPR) maps onto these controls — audit stream,
RBAC, deletion/export, residency, key management — without redesign
([§19 Privacy](04-apis-and-security.md#19-privacy-considerations)); certification is
a business milestone.
