"""Retrieval-augmented generation pipeline.

ingest:   extract text -> normalise -> chunk -> (embed) -> index (PostgreSQL full-text + optional vectors)
retrieve: hybrid search (full-text rank + cosine similarity, fused with reciprocal rank fusion)
answer:   see ``app.ai.help`` and ``app.ai.agent`` — Claude answers from retrieved passages with citations
evaluate: ``python -m app.rag.evaluate`` — retrieval hit-rate and MRR on a fixed question set
"""
