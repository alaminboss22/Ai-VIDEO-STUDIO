# Backend

The API and orchestration service will live here.

Planned boundaries:
- app/: HTTP application, routes, schemas, dependencies
- domain/: project, conversation, Skill, tool, and video-job entities
- services/: application workflows and orchestration
- providers/: normalized external AI provider adapters
- workers/: asynchronous media and sandbox jobs
- tests/: unit, integration, and contract tests

Keep provider calls and media rendering out of request handlers. Do not add real credentials to this directory.
