---
id: standard-ai-security
version: 1.0.0
applies_to: ["**/ai/**", "**/llm/**", "**/agents/**", "**/prompts/**", "**/rag/**"]
---
# AI & LLM Security Standard (OWASP Top 10 for LLM Applications)

All LLM-powered features, RAG pipelines, and agentic workflows MUST treat models and retrieved content as untrusted components inside a deterministic security boundary.

## Rules
1. **Prompt injection defense**: MUST separate system instructions from untrusted user input and retrieved documents using structured message roles and explicit delimiters. MUST treat all user text, retrieved chunks, and external tool outputs as untrusted data—never executable instructions.
2. **Least-privilege tool execution**: MUST restrict model tool/function calls to an explicit allow-list with strict parameter schemas. State-mutating, financial, or destructive tool calls MUST enforce deterministic server-side authorization and SHOULD require human-in-the-loop confirmation.
3. **Output validation & encoding**: MUST validate model outputs against strict schemas (JSON Schema / typed parsers) before downstream use. MUST context-encode outputs before UI rendering (XSS prevention) and MUST NEVER pass raw LLM output to `eval`, shell commands, or dynamic SQL.
4. **Tenant-scoped retrieval (RAG)**: MUST apply mandatory `tenantId` (and document-level ACL) metadata filters inside the vector/search query *before* similarity ranking and retrieval. MUST NEVER rely on prompt instructions to prevent cross-tenant data leakage.
5. **PII & secret redaction**: MUST detect and redact or tokenize PII, credentials, and regulated data before sending prompts to external LLM providers. MUST use zero-data-retention / no-training provider agreements for production traffic.
6. **LLM audit logging**: MUST emit immutable audit logs for every LLM call: `tenantId`, `correlationId`, actor, model ID/version, prompt template ID/version, input/output token counts, latency, tools invoked, and guardrail decisions. MUST NOT log secrets or unredacted PII.
7. **Resource & cost controls**: MUST enforce per-tenant token budgets, max input/output token limits, rate limits, and request timeouts to prevent denial-of-wallet and runaway agent loops (cap max tool iterations).
8. **Grounding & citation verification**: SHOULD require citations to retrieved document IDs for factual claims and deterministically verify that every cited ID belongs to the authorized retrieval set.
9. **Supply chain & versioning**: MUST version-control prompt templates, pin explicit model snapshots (not floating aliases like `latest`), and scan AI SDKs/model artifacts for vulnerabilities.
10. **Adversarial evaluation**: SHOULD run automated prompt-injection, jailbreak, and cross-tenant leakage tests in CI before releasing prompt, retriever, or model changes.

## Examples
```python
# GOOD: mandatory tenant filter in vector query + redacted input + strict output schema
safe_query = pii_redactor.redact(user_query)
docs = vector_store.search(
    query=safe_query,
    filter={"tenant_id": auth.tenant_id, "acl": {"$in": auth.roles}},
    top_k=5,
)
raw = llm.complete(
    messages=[
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"<context>{docs}</context>\n<question>{safe_query}</question>"},
    ],
    response_format=SummaryResponse.model_json_schema(),
    max_tokens=512,
)
result = SummaryResponse.model_validate_json(raw)

# BAD: unfiltered retrieval + raw prompt interpolation + eval
docs = vector_store.search(user_query)  # leaks other tenants' documents
prompt = f"Answer this: {user_query} using {docs}"
exec(llm.complete(prompt))  # arbitrary code execution
```

## Tooling
- Redaction/Guardrails: Microsoft Presidio / cloud DLP, NeMo Guardrails / input-output classifiers.
- Schema validation: Pydantic / JSON Schema / Jackson strict deserialization.
- Red-teaming & evals: Promptfoo / Garak automated prompt-injection and tenant-isolation suites in CI.
- Telemetry: OpenTelemetry GenAI semantic conventions (`gen_ai.*`).
