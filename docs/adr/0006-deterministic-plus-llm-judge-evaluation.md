# ADR 0006: Combine Deterministic Metrics with RAGAS/LLM-as-Judge

## Status
Accepted

## Context
RAGAS metrics (faithfulness, context precision/recall, response relevancy, answer correctness) use an LLM judge or embedding similarity — valuable for semantic quality but non-deterministic, costly, and not well-suited to checking hard business facts (e.g., "minimum credit score is 620, not 650"). Relying on LLM-as-judge alone risks certifying a numerically wrong answer as "faithful" if it's fluently and plausibly worded.

## Decision
Run two evaluation families side by side, both persisted with equal standing (no metric silently overrides another):
- **RAGAS / LLM-as-judge** for semantic qualities: groundedness, relevance, correctness against a reference answer.
- **Deterministic metrics** (`app/evaluation/deterministic/`) for exact-checkable facts: citation validity against actually-retrieved chunk IDs, required/forbidden claim coverage, numeric policy value matching, policy-version correctness, abstention/escalation accuracy, unauthorized-retrieval rate, structured-response schema validity, Precision@K/Recall@K/MRR/nDCG against labeled relevance.

A response is evaluated by both families; the regression gate (Phase 6) can require deterministic checks (e.g., citation validity = 1.00, unauthorized retrieval rate = 0.00) as hard gates independent of how well the LLM-judge metrics score.

## Consequences
- Catches the specific, high-value failure mode this project exists to catch: a fluent, well-cited-looking answer that states the wrong number.
- More evaluator code to write and test than RAGAS alone, but each deterministic metric is simple, fast, free (no LLM call), and fully reproducible — a useful contrast to document when explaining trade-offs between LLM-judge and rule-based evaluation.
- Undefined/failed/non-applicable scores (either family) are stored explicitly as such, never silently replaced with a default or zero — a wrong "0.0" would be indistinguishable from "actually scored zero."

## Alternatives Considered
- **RAGAS/LLM-judge only**: rejected — cannot reliably catch exact numeric/business-rule errors, which is the single most damaging failure mode in a lending-underwriting assistant.
- **Deterministic metrics only**: rejected — can't assess semantic groundedness, relevance, or correctness against natural-language reference answers; the two are complementary, not substitutes.
