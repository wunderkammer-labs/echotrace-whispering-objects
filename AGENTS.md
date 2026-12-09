# echotrace agent instructions

<!-- codebase-memory-mcp:start -->
## Code discovery

Prefer codebase-memory-mcp graph tools for code discovery in this order, search_graph, trace_path, get_code_snippet, query_graph and get_architecture. Use rg for string literals, configuration and non-code documents, or when graph results are insufficient.
<!-- codebase-memory-mcp:end -->

## Implementation workflow

Read docs/implementation/build-guide.md and the active phase document before implementation. The behaviour source is docs/experience_design.md. Approved design references are indexed by tests/visual/reference/manifest.json. Preserve those references during phase 0 source and test cleanup.

Work one phase at a time. Phase 1 and phase 2 require approval of their architecture notes before code. Phases 3a, 3b, 7a and 7b each have separate approval gates. Follow the guide's tests, review gates, commit sizing and reporting rules. Project-lead instructions take precedence.

## Code comments

No code comments by default. Write clear names, small functions and straightforward control flow instead. This applies to newly written or modified v2 application code, tests, scripts, templates, styles and configuration. Do not add comments that restate the code, narrate steps, label sections, retain disabled code, or leave TODO/FIXME notes; record deferred work in the phase report or the appropriate documentation.

Exceptions are limited to necessary information that cannot be expressed clearly in the code itself: a non-obvious invariant or security/concurrency constraint, a required workaround for an external limitation, an essential public-interface contract, or legally/tool-required notices and directives. Keep each exception short and explain why the constraint exists, not what the code does. Apply the same necessity test to docstrings; do not use docstrings to evade the rule. Preserve required shebangs, encoding declarations, justified lint/type directives, licences and generated-file markers. Do not rewrite historical archives or generated/vendor files merely to remove comments.

The builder identifies necessary comment/docstring exceptions in the batch review. The independent reviewer checks their necessity and rejects redundant commentary. Do not enforce this with a blanket comment-stripping script that could remove required directives or notices.

## V1 isolation

Build from the approved v2 spec and architecture contracts. No phase depends on local v1 source, tests, configuration, documents or media, and no local historical archive is required. Historical recovery belongs in Git. Use current upstream library documentation and fresh v2 fixtures. V1 collective progress, content packs, presets, shared authentication and report rules are excluded from v2 requirements. Preserve the root README as project material, not as a v2 build authority.

Phase 0 must prove isolation from imports, installed packages, test collection, commands, runtime configuration and release contents. Preserve that check in make verify. docs/architecture.md is the v2 requirements and approval record; historical architecture files are not build inputs.

GitLab connector and remote runner setup are deferred by the project lead. Proceed with authorised local work and report deferred remote evidence explicitly. Failed CI checks still require correction.

## Independent reviewer

Before each batch commit and each phase gate, invoke an independent read-only reviewer. In Claude use the reviewer agent defined in .claude/agents/reviewer.md. In another harness, start a read-only review task with that file's complete contract as its instructions. Supply the phase document, exact diff or commit range, spec passages, design reference entries and actual test results. The reviewer reads and reports. It may use read-only inspection commands. It does not edit, run tests, commit, push or delegate.

The checklist covers approved requirements, source and test correctness, supported entry points, state consistency, migrations, retries and concurrency, data anonymity, architecture and MQTT contracts, design and both staff themes, accessibility and tablets, meaningful tests, the security baseline, scope and commit size. Its report gives PASS or FAIL, the reviewed revision, evidence, findings with file and line, impact and correction, and missing or unverifiable checks.

Fix blocking findings and obtain a passing re-review before committing. Review changed code again after further edits. A failed invocation or unavailable independent reviewer remains an unmet review gate and must be reported. The builder does not substitute its own assessment for an independent review. At phase gates the reviewer checks the whole phase for consistency before the project lead approves the next phase.
