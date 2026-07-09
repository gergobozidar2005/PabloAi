# ADR-0030 — Envelope encryption, KMS & key rotation

**Status:** Accepted — closes review missing-ADR (KMS/key management).

## Context
The spec asserted "encryption at rest/in transit" and "per-tenant keys optional"
but defined no key hierarchy, rotation, or how per-tenant keys enable erasure. For
an enterprise/regulated platform this must be concrete: how keys are stored,
rotated, and used to satisfy deletion and residency.

## Decision
Adopt envelope encryption with a managed KMS ([26 — Security Completion §26.4](../architecture/26-security-completion.md#264-kms-encryption--key-rotation)):
- **KMS holds root KEKs** (never exported); **DEKs** encrypt data and are stored
  KEK-wrapped. AES-256 at rest (DB, object storage, backups, caches); TLS 1.2+ in
  transit including service-to-service.
- **Per-tenant DEKs** for enterprise → **crypto-shred** a tenant by destroying its
  DEK (fast erasure complement to the row-level pipeline,
  [§17.9](../architecture/17-data-architecture.md#179-hard-delete--erasure-pipeline-gdpr-grade)).
- **Rotation:** KEKs on schedule + on compromise (DEKs re-wrapped, no data
  re-encrypt); provider/API/signing keys rotated + immediately revocable; JWT
  signing keys rotated with overlapping validity. Automated, audited; expiry alerts
  at 14 days.
- Secrets never given to untrusted sandbox code; the **egress broker** holds them
  ([§18.2](../architecture/04-apis-and-security.md#182-secrets-and-the-egress-broker)).

## Consequences
- **Positive:** standard, auditable key hierarchy; crypto-shredding strengthens
  erasure/residency; rotation is routine, not a project; compromise blast radius
  bounded.
- **Negative:** KMS dependency + per-tenant DEK management adds operational
  complexity; local-first profile uses a simpler local key store (documented
  reduced guarantee).

## Alternatives considered
- **Single global encryption key:** rejected — no crypto-shred, large blast radius.
- **Application-managed keys without KMS:** rejected — weaker custody/rotation/audit.
- **No at-rest encryption locally:** accepted only for the smallest local profile,
  documented as a reduced-assurance mode.
