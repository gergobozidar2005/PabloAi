# ADR-0007 — Hybrid retrieval + re-ranking + citations for RAG

**Status:** Accepted

## Context
Grounded, trustworthy answers require good retrieval. Pure vector search misses
exact terms, IDs, and rare tokens; pure keyword search misses paraphrase and
semantics. Ungrounded answers (hallucinations, wrong citations) erode trust
(Risk R9). Retrieval quality is often treated as unmeasurable "vibes."

## Decision
Standardize the RAG path on **hybrid retrieval** (dense vector + sparse BM25,
fused) → **re-ranking** (cross-encoder/LLM, budget-permitting) → **context
assembly with citations**, with **ACLs enforced at query time** and retrieved
content **boundary-tagged as untrusted**. Ingestion is structure-aware chunking
with parent-child links, content hashing (dedupe/incremental), and versioning.
Retrieval quality is **measured** via an eval set (recall@k, precision@k,
faithfulness, citation correctness) wired into CI.

Advanced techniques (query rewriting, parent-doc expansion, GraphRAG, agentic
retrieval) are staged in later, not all at MVP.

## Consequences
- **Positive:** higher answer quality and trust; measurable regressions caught in
  CI; safe against injection via retrieved content.
- **Negative:** hybrid + re-rank adds latency and cost per query (mitigated by
  routing the re-ranker and caching retrieval results); maintaining eval sets is
  ongoing work.

## Alternatives considered
- **Vector-only retrieval:** rejected — misses exact-match and keyword queries.
- **No re-ranking:** acceptable at MVP; added in V1 for quality.
- **Trust retrieved content implicitly:** rejected — prompt-injection vector
  (Risk R2).
