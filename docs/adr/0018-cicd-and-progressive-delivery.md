# ADR-0018 — CI/CD with progressive delivery

**Status:** Accepted

## Context
A small team must ship continuously without breaking a security- and cost-
sensitive platform, across multiple deployment profiles, with schema migrations
and non-deterministic AI components. Manual, big-bang releases don't fit.

## Decision
**Trunk-based development with small PRs** through a gated pipeline: lint/
typecheck → **security (SAST, dependency scan, secret-scan, SBOM)** → unit +
contract → integration → **AI eval + cost gate (recorded providers)** → build +
**sign** images → deploy to **staging (smoke/E2E/synthetic probes)** → **canary →
progressive rollout** with **automated rollback on SLO/error-budget burn**.
Heavier suites (live-provider evals, load/chaos) run **nightly**. **Feature flags**
decouple deploy from release; DB migrations are **expand→migrate→contract**
(zero-downtime, reversible); the **same signed image** promotes staging→prod; IaC
changes go through the same pipeline; secrets come from the secrets manager (never
the repo). The V2 marketplace submission pipeline reuses these stages for plugins.

## Consequences
- **Positive:** fast, safe, continuous delivery; quality/security/cost enforced as
  gates; safe rollouts with automatic rollback; reproducible artifacts.
- **Negative:** upfront investment in pipeline, ephemeral environments, and eval
  infrastructure; discipline to keep the pipeline fast (<~15 min to the eval gate).

## Alternatives considered
- **Manual/periodic releases:** rejected — slow, error-prone, poor rollback.
- **Deploy without eval/cost gates:** rejected — AI regressions would reach
  production undetected.
- **Long-lived release branches:** rejected — merge pain, slower feedback.
