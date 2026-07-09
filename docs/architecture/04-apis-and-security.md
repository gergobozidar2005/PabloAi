# 04 — APIs, AuthN/AuthZ, Security & Privacy

Covers spec sections **16–19**: API Strategy, Authentication & Authorization,
Security Architecture, Privacy Considerations.

---

## 16. API Strategy

PabloAI is **API-first**: every capability is reachable programmatically before it
has a UI, and the UI is just another API client. See
[ADR-0008](../adr/0008-api-first-transport-strategy.md).

### Transports (matched to interaction shape)

| Transport | Used for | Why |
|---|---|---|
| **REST/JSON (HTTP)** | CRUD & control operations (sessions, agents, plugins, memory, KB, admin) | Ubiquitous, cacheable, easy to secure/version/document |
| **Server-Sent Events / streaming HTTP** | Streaming a goal's tokens, steps, and progress to clients | Simple, proxy-friendly, unidirectional fits token streaming |
| **WebSocket** | Bidirectional interactive sessions (client interrupts, human-in-the-loop) | When the client must send mid-run signals |
| **Webhooks** | Async notifications outbound to user systems | Standard integration pattern |
| **MCP** | Tool/agent interoperability (consume and, later, expose) | Emerging standard; native to our Tool contract |
| **gRPC (internal, optional)** | High-volume internal service-to-service once split | Efficient, typed; not exposed publicly |

Default public API is **REST + SSE**. GraphQL is intentionally deferred (adds
schema/complexity we don't yet need; revisit if clients demand flexible reads).

### API design rules

- **Versioned** (`/v1`), additive-by-default; breaking changes → new version with
  a documented deprecation window.
- **Contract-first**: OpenAPI spec is the source of truth; client SDKs and docs
  are generated from it. Same discipline for the internal event schema (a schema
  registry).
- **Consistent envelopes**: standard error shape, pagination, idempotency keys on
  mutating calls, and correlation IDs echoed for tracing.
- **Async-first for long work**: submitting a goal returns a handle immediately;
  progress via stream or polling. Never hold a request open for a 20-minute
  workflow.
- **Rate limits & quotas** per tenant/key, surfaced in headers.
- **Public vs. internal**: a curated, stable **public API** (SemVer, supported)
  and a broader internal API. Extensions target the public surface only.

---

## 17. Authentication & Authorization

### Authentication

- **Human users**: OIDC / OAuth2 (support "sign in with" providers + email);
  short-lived access tokens (JWT) + refresh tokens; MFA supported. In local mode,
  a local account / device credential.
- **Machine/API clients**: API keys and OAuth2 client-credentials; keys are
  scoped, revocable, and hashed at rest.
- **Agents/tools/services**: short-lived **workload identities** minted per
  goal/step (not long-lived shared secrets). A tool acts *as* a constrained
  delegate of the user, never with ambient god-rights.
- **Sessions**: server-side session records enable revocation; tokens carry
  tenant + subject + scopes + expiry.

### Authorization

- **RBAC** as the baseline (roles: owner/admin/member/viewer per tenant, plus
  platform roles), layered with **resource-scoped permissions** (per session,
  agent, plugin, KB collection). Model is **deny-by-default**.
- **Scoped delegation for tools/agents**: when an agent invokes a tool, it passes
  a **capability token** granting exactly the scopes needed (e.g., "read this KB
  collection," "write to this workspace path") — least privilege per action, not
  per user. This is the linchpin of safe tool use.
- **Policy as data**: authorization decisions run through a central policy engine
  (embedded rules initially; can adopt OPA/Cedar later) so policy is testable and
  auditable, not scattered `if` statements.
- **Human-in-the-loop as an authorization gate**: high-impact actions (spend over
  budget, external side-effects, code write-back) can require explicit user
  approval before execution — configurable per tenant/agent/tool.

See [ADR-0009](../adr/0009-authz-rbac-plus-capability-tokens.md).

---

## 18. Security Architecture

Security is a **non-negotiable invariant** (Overview §4), not a phase. Threat
model spans a hostile world: prompt injection, malicious tools/plugins,
compromised model output, multi-tenant leakage, and secret exfiltration.

### Defense-in-depth layers

```mermaid
flowchart TB
    A[Edge: TLS, WAF, rate-limit, authN] --> B[AuthZ: RBAC + capability tokens, deny-by-default]
    B --> C[Tenant isolation: RLS, scoped repositories]
    C --> D[Untrusted-execution sandbox: code, browser, tools]
    D --> E[Data protection: encryption at rest/in transit, secrets manager]
    E --> F[Audit & detection: immutable audit log, anomaly alerts]
```

### Key controls

| Threat | Control |
|---|---|
| **Prompt injection / jailbreak via content or tool output** | **Treated as an unsolved, containable risk — not a solved one. See [§18.1](#181-prompt-injection-threat-model--honest-posture).** Containment (not prevention): capability-scoped tools, human gates on side effects, output validation, boundary-tagging — the security boundary is capability enforcement, never the prompt |
| **Malicious/buggy tools & plugins** | Run in **sandboxes** (network egress allow-list, filesystem jail, CPU/mem/time limits, no host access); least-privilege capability tokens; signed & reviewed marketplace plugins; per-tool resource + cost quotas |
| **Code execution abuse** | Ephemeral, isolated executors (gVisor/microVM/container-per-job), no persistent state, egress control, syscall filtering |
| **Cross-tenant leakage** | `tenant_id` mandatory + RLS + repository guard + tests that assert isolation; separate cache namespaces; tenant tag on every event |
| **Secret exfiltration** | Secrets only in a secrets manager, never logged; automatic secret-scanning in CI; **secrets are NOT handed to untrusted tool code — an egress broker holds the credential and makes the outbound call on the tool's behalf. See [§18.2](#182-secrets-and-the-egress-broker).** Egress allow-lists on sandboxes |
| **Model output causing harm** | Output validation/schema-checking before acting; side-effecting actions require validated structured output, not free text |
| **Supply chain** | Pinned dependencies, SBOM, dependency scanning, signed builds, provenance for plugins |
| **DoS / cost bombs** | Rate limits, per-tenant budgets & concurrency caps, circuit breakers, timeouts everywhere |
| **AuthZ bypass** | Central policy engine, deny-by-default, negative tests, periodic access review |

### 18.1 Prompt injection: threat model & honest posture

**Resolves review blocker C6.** The previous text implied "boundary-tag untrusted
content" *solves* prompt injection. It does not. We restate the posture honestly,
because false assurance here is itself a security defect. Decision recorded in
[ADR-0025](../adr/0025-prompt-injection-posture-capability-boundary.md).

**Threat model.** Any content that reaches a model's context can attempt to
redirect the model's behaviour: retrieved documents (RAG), tool/API outputs, web
pages the Browser agent reads, user-uploaded files, prior memory, and content
authored by *other* users/tenants in shared corpora. An attacker's goal is to make
an agent (a) call a tool it shouldn't, (b) exfiltrate data via an allowed channel,
(c) escalate scope, or (d) corrupt memory for future runs ("stored" injection).
This is a live, **unsolved research problem**: current LLMs do **not** reliably
distinguish instructions from data, and **delimiters/system-prompt hardening are
bypassable**. We assume injection attempts *will sometimes succeed at the model
layer* and design so that success there does not become harm.

**Why capability-based security is the true boundary.** Since we cannot trust the
model to refuse a malicious instruction, security **cannot** live in the prompt.
It lives in what the model is *allowed to cause*:

- An agent can only invoke tools on its `allowedTools` allow-list, and each tool
  call is checked against the **capability tokens** in `RequestContext`
  ([§17](#17-authentication--authorization),
  [ADR-0009](../adr/0009-authz-rbac-plus-capability-tokens.md)). A model
  "convinced" to exfiltrate data still holds no capability to reach an unapproved
  destination — the Tool Runtime denies it (`CAPABILITY_MISSING`) **regardless of
  what the prompt says.**
- **Side-effecting/`Dangerous` actions require a human gate**
  ([§15](15-side-effects-idempotency.md)) — injection cannot autonomously spend
  money, delete prod, or send on the user's behalf without an approval the attacker
  cannot forge.
- **Least privilege per action** bounds blast radius: a compromised step can do
  only what its narrow, scoped token permits, for that one call.

This is defense-in-depth with the load-bearing layer being **enforcement outside
the model**, not persuasion inside it.

**Layered mitigations (reduce likelihood; do not eliminate it):**
1. **Trust tagging & boundary marking** — all non-system content is `Untrusted`
   ([§12](12-core-contracts.md)) and clearly demarcated in context. Reduces naive
   attacks; not a guarantee.
2. **Provenance & least-context** — retrieve only what's needed; never blend
   untrusted content into the system-instruction channel.
3. **Output validation** — side-effecting decisions must be **structured output
   validated against a schema**, not free-form model text; an out-of-policy
   tool/argument is rejected before execution.
4. **Injection detection** — heuristic + classifier screening of retrieved/tool
   content for known injection patterns, as a *tripwire* (raises risk score →
   stricter gating), explicitly **not** a wall.
5. **Stored-injection defense** — untrusted session data cannot auto-promote into
   durable memory without validation ([§14.8](14-working-memory-consistency.md#148-provenance--poisoning-resistance)),
   limiting persistent poisoning.
6. **Anomaly detection & audit** — every tool call is audited; unusual
   capability-use patterns alert; a compromised run is detectable after the fact.

**Residual risk (stated plainly):** an injection that stays *within* an agent's
already-granted, non-gated capabilities can still cause in-scope harm (e.g., a
Research agent with web-read summarizing attacker-controlled text misleadingly).
We accept and monitor this residual: we bound it with least privilege, gate all
external side effects, and detect via audit — but we do **not** claim it is
eliminated. Tenants handling sensitive data are advised to use **local-only
routing** and to keep `Dangerous` tools human-gated. This honesty is the point:
teams must design assuming injection can occur, not assuming it was prevented.

### 18.2 Secrets and the egress broker

**Resolves review issue M8.** A sandboxed tool that calls an external API needs a
credential *and* network egress — naively handing both to untrusted code lets it
exfiltrate the very secret. Resolution: **untrusted code never receives long-lived
secrets.** An **egress broker** (a small trusted proxy) holds credentials in the
secrets manager and makes the outbound call on the tool's behalf:

- The tool asks the broker to call `POST https://api.example.com/...`; the broker
  injects the credential, enforces the **egress allow-list** and per-tool/tenant
  rate + cost quotas, strips/*does not return* the raw credential, and returns only
  the response.
- The sandbox's own egress is **default-deny**; the broker is its only path out.
  So even a fully compromised tool cannot send the secret anywhere — it never had
  it, and it cannot reach an unapproved host.
- Short-lived, narrowly-scoped tokens are used where a provider supports them (OAuth
  client-credentials, STS), minting per-call via the broker.

This makes the capability model actually hold for the credential-plus-egress case,
rather than assuming the sandbox boundary alone suffices.

### Secure-by-default posture

- Encryption in transit (TLS 1.2+ everywhere, including internal) and at rest
  (DB, object storage, backups). Per-tenant encryption keys optional for
  enterprise.
- **No trust in the network** (assume zero-trust between services): authenticate
  service-to-service calls.
- **Immutable audit log** of security-relevant events (auth, authz decisions,
  data access, admin actions, tool side-effects) — append-only, tenant-scoped,
  exportable.
- Security is verified continuously: SAST/DAST, dependency & secret scanning, and
  a `/security-review` gate on changes (see [CI/CD](07-reliability-and-quality.md)).

See [ADR-0011](../adr/0011-sandboxed-untrusted-execution.md).

---

## 19. Privacy Considerations

Privacy is a product feature (persona **Nora**, tenet "the user owns their
data"), and a prerequisite for regulated adoption.

### Principles

- **Data minimization**: collect and retain only what a capability needs;
  configurable retention per data class; auto-expiry of ephemeral data.
- **User ownership & control**:
  - **Export**: full, machine-readable export of a user's/tenant's messages,
    memory, and knowledge.
  - **Delete**: audited **hard-delete** that propagates to primary store, caches,
    vector indexes, backups (within the backup window), and derived memory.
  - **Inspect & correct**: users can view and edit their memory/knowledge.
- **Local-first / on-prem option**: sensitive users/tenants can run fully local
  (Ollama models, local object storage) so **no data leaves the machine/VPC** —
  a first-class deployment mode, not an afterthought (see
  [Infrastructure](05-infrastructure.md)).
- **Data residency**: tenants pinned to a region/cell; data (and optionally
  model inference) stays in-region.
- **Third-party model disclosure**: it must be explicit and controllable which
  provider a given call goes to; tenants can restrict routing to approved
  providers (e.g., "no data to provider X," "local-only for PII").
- **PII handling**: detection/redaction options before content is sent to
  external providers or written to logs; logs are P1-scrubbed by default.

### Compliance readiness

The architecture is designed so **GDPR/CCPA** (right to access/erasure/portability,
lawful basis, DPA) and **SOC 2** (audit log, access control, change management,
monitoring) controls map onto existing mechanisms — audit stream, RBAC, deletion
pipeline, data map, residency — **without redesign**. Formal certification is a
business milestone (see [Roadmap](10-roadmap.md)), but the controls exist from V1.

See [ADR-0010](../adr/0010-local-first-and-cloud-parity.md) and Privacy items in
[Open Questions](11-open-questions-and-recommendations.md).
