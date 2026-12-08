# echotrace agent instructions

<!-- codebase-memory-mcp:start -->
## Code discovery

Prefer codebase-memory-mcp graph tools for code discovery in this order, search_graph, trace_path, get_code_snippet, query_graph and get_architecture. Use rg for string literals, configuration and non-code documents, or when graph results are insufficient.
<!-- codebase-memory-mcp:end -->

## Implementation workflow

Read docs/implementation/README.md and the active phase document before implementation. The behaviour source is docs/experience_design.md. Approved design references are indexed by tests/visual/reference/manifest.json. Preserve those references when phase 0 archives v1 tests.

Work one phase at a time. Phase 1 and phase 2 require approval of their architecture notes before code. Phases 3a, 3b, 7a and 7b each have separate approval gates. Follow the guide's tests, review gates, commit sizing and reporting rules. Project-lead instructions take precedence.

## Independent reviewer

Before each batch commit and each phase gate, invoke an independent read-only reviewer. In Claude use the reviewer agent defined in .claude/agents/reviewer.md. In another harness, start a read-only review task with that file's complete contract as its instructions. Supply the phase document, exact diff or commit range, spec passages, design reference entries and actual test results. The reviewer reads and reports. It may use read-only inspection commands. It does not edit, run tests, commit, push or delegate.

The checklist covers approved requirements, source and test correctness, supported entry points, state consistency, migrations, retries and concurrency, data anonymity, architecture and MQTT contracts, design and both staff themes, accessibility and tablets, meaningful tests, the security baseline, scope and commit size. Its report gives PASS or FAIL, the reviewed revision, evidence, findings with file and line, impact and correction, and missing or unverifiable checks.

Fix blocking findings and obtain a passing re-review before committing. Review changed code again after further edits. A failed invocation or unavailable independent reviewer remains an unmet review gate and must be reported. The builder does not substitute its own assessment for an independent review. At phase gates the reviewer checks the whole phase for consistency before the project lead approves the next phase.
