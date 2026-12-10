---
title: KL Property Assistant
emoji: 🏙️
colorFrom: green
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
short_description: Document-grounded Corrective RAG for Kuala Lumpur questions
---

# KL Property Assistant (Corrective RAG)

Ask about Kuala Lumpur property, tenancy, buying costs, neighbourhoods and transport.
Answers come only from the uploaded documents and cite the document, page and clause;
when the documents don't cover a question, the assistant says so instead of guessing.

**Demo login:** use the *Use demo account* button on the sign-in page (staff role, sample KL documents).

Stack: Angular 19 · FastAPI · Qdrant (embedded) · Ollama `phi3` (runs inside this Space, CPU only) ·
BGE embeddings + reranker · Casbin RBAC.

> Runs on free CPU hardware: an answer takes roughly 20–60 seconds, and the Space sleeps
> after inactivity (the first visit after that takes a few minutes to wake up).
> Data is reset when the Space restarts; the sample documents are loaded again automatically.

Source code: see the GitHub repository.
