---
id: CR-RAG-001
title: RAG and Prompt Tenant Isolation
severity: blocker
applies_to: [all-agents, ai-services, retrieval, embeddings, vector-store]
---
# CR-RAG-001: RAG and Prompt Tenant Isolation

## Statement
Every stage of a Retrieval-Augmented Generation (RAG) pipeline—ingestion, chunking, embedding metadata, vector/keyword retrieval, reranking, prompt assembly, caching and model telemetry—must enforce strict tenant and permission isolation.

## Rationale
In RAG systems, cross-tenant leakage happens subtly: an unfiltered nearest-neighbor vector search, a shared semantic cache, or an indirect prompt injection embedded in a retrieved document can expose confidential tenant data even when the primary SQL database is properly isolated.

## MUST
- Tag every indexed document and chunk with immutable `tenantId` (and document-level ACL/visibility metadata where applicable) at ingestion time.
- Enforce mandatory pre-filtering by the authenticated `tenantId` (and caller permissions) inside the vector store / search engine query—never post-filter an unscoped top-K result set.
- Prefer physical or logical partition isolation (separate collection, namespace or partition key per tenant) in addition to metadata filtering.
- Namespace any semantic cache, prompt cache or conversation memory store by `tenantId` and user/permission scope.
- Treat all retrieved text as untrusted data: wrap retrieved chunks in clear structural delimiters, separate system instructions from retrieved context, and sanitize or reject prompt-injection attempts.
- Validate that every citation or entity reference returned by the model belongs to the retrieved, tenant-authorized chunk set before returning it to the caller.
- Support complete tenant deletion ("right to be forgotten") across raw documents, chunks, embeddings, indices and caches.

## MUST NOT
- Run a global vector similarity search without a mandatory `tenantId` filter, or filter results only after retrieving top-K candidates.
- Mix documents from different tenants in the same prompt context, fine-tuning batch (unless explicitly anonymized and consented), or shared semantic cache.
- Allow retrieved document text to trigger privileged tool calls or override system-level security/tenancy instructions.
- Log raw prompts containing sensitive tenant data or PII to unencrypted or cross-tenant observability sinks.

## Examples
**Compliant**
```python
results = vector_store.search(
    namespace=f"tenant_{auth.tenant_id}",
    query_vector=embed(query),
    filter={"tenant_id": auth.tenant_id, "acl_roles": {"$in": auth.roles}},
    top_k=5,
)
```
**Violating**
```python
# Global search followed by post-filtering: leaks existence, degrades recall, easy to bypass
raw = vector_store.search(query_vector=embed(query), top_k=20)
results = [r for r in raw if r.metadata.get("tenant_id") == request.tenant_id]
```

## How agents verify
- Inspect ingestion pipelines and vector queries to confirm `tenantId` is indexed and applied as a mandatory pre-filter sourced from the verified auth context.
- Check prompt templates for structural separation between system instructions and untrusted retrieved context.
- Run an automated negative test: index a unique sentinel phrase under Tenant B, query for it as Tenant A, and assert zero retrieved chunks and zero leakage in the generated answer.

## Exceptions process
Shared public/global knowledge bases (e.g., product documentation) may be queried alongside tenant data only when stored in a dedicated `scope: public` partition that never receives tenant-uploaded content, documented in `design.md`.
