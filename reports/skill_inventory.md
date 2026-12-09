# Skill Inventory

This inventory was confirmed on disk by a read-only scan. Names are listed exactly as they appear.

## Skills by area

- Research: ecc:deep-research, ecc:exa-search, ecc:search-first, ecc:market-research
- Data engineering: ecc:postgres-patterns, ecc:database-migrations, ecc:clickhouse-io, ecc:data-throughput-accelerator
- Optimization and operations research: none (see gaps)
- Backend: ecc:fastapi-patterns, ecc:python-patterns, ecc:api-design, ecc:backend-patterns
- Frontend: ecc:nextjs-turbopack, ecc:react-patterns, ecc:react-performance, ecc:frontend-patterns, ecc:vercel-react-best-practices, ecc:frontend-a11y
- Testing: ecc:tdd-workflow, ecc:python-testing, ecc:e2e-testing, ecc:react-testing, ecc:browser-qa, ecc:ai-regression-testing
- Verification and security: ecc:verification-loop, ecc:security-review, ecc:security-scan, ecc:code-review

## Agents

ecc:fastapi-reviewer, ecc:python-reviewer, ecc:typescript-reviewer, ecc:react-reviewer, ecc:react-build-resolver, ecc:database-reviewer, ecc:mle-reviewer, ecc:tdd-guide, ecc:e2e-runner, ecc:security-reviewer, ecc:code-reviewer, ecc:planner, ecc:architect, ecc:docs-lookup

## Plugins and tools

- Plugins enabled: ecc, caveman, headroom, superpowers, vercel, frontend-design. Others are irrelevant to this project.
- MCP servers connected: headroom, serena, playwright, omniroute, caveman.
- headroom CLI: `/Users/rohinpidathala/.local/bin/headroom`.

## Recommended skills by phase

| Phase | Skills |
| --- | --- |
| Research | deep-research, search-first |
| Data | postgres-patterns, database-migrations |
| Optimization (gap) | python-patterns, benchmark-optimization-loop, mle-reviewer |
| Backend | fastapi-patterns, api-design, python-patterns |
| Frontend | nextjs-turbopack, react-patterns, frontend-a11y |
| Testing | tdd-workflow, python-testing, e2e-testing |
| Release | verification-loop, security-review |

## Gaps

- Optimization and operations research: there is no OR-Tools skill or agent. The nearest substitutes are ecc:python-patterns, ecc:python-testing, ecc:benchmark-optimization-loop, and ecc:mle-reviewer, together with the official OR-Tools documentation.
- Data ingestion: there is no pandas or ETL skill. The closest is ecc:python-patterns.
- Documentation lookup: the context7 MCP server is not configured, so the ecc:docs-lookup agent is inert. Read official documentation directly instead.
