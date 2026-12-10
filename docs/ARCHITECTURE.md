# Architecture

## System boundaries

- Web client: responsive chat UI, project workspace, Skill manager, provider settings, job progress, preview/export.
- API: authentication, authorization, validation, project/conversation APIs, upload intake, job creation, event streaming.
- Agent orchestrator: prompt interpretation, context assembly, Skill selection, capability matching, production planning, approval gates.
- Provider adapters: normalized interfaces for text, image, video, speech, transcription/alignment, and moderation services.
- Tool registry: metadata and trust state for tools discovered from user-approved Git repositories.
- Workers: isolated execution for repository tools, media processing, generation callbacks, and rendering.
- Persistence: relational metadata database plus private object/file storage.
- Queue and events: durable job queue, retries, progress events, cancellation, and idempotency.

## Production workflow

1. Accept prompt and user-supplied assets.
2. Resolve project instructions and selected Skills.
3. Build a structured production brief and request approval where needed.
4. Generate script, character bible, storyboard, scenes, and shot plans.
5. Match each task to a provider/tool by declared capabilities.
6. Generate assets and persist immutable asset versions.
7. Align dialogue, voice, subtitles, and viseme timing.
8. Assemble timeline and render through a worker.
9. Run technical and content quality checks.
10. Publish preview and export links to the project.

## Job lifecycle

queued -> planning -> awaiting_approval -> generating -> animating -> editing -> rendering -> quality_check -> completed

Any active state may transition to failed or cancelled. Retries must be bounded and idempotent; paid provider calls must not be duplicated blindly.

## Initial technology direction

- Frontend: semantic HTML/CSS/TypeScript, responsive and progressively enhanced.
- Backend: Python API service with typed request/response schemas.
- Metadata: relational database (development may use SQLite; production can use PostgreSQL).
- Queue: start with a replaceable queue abstraction; add Redis-backed workers when deployment requires it.
- Media: FFmpeg invoked only from controlled worker processes.
- Storage: local development storage behind an interface; private object storage in production.

Validate the exact stack against deployment constraints before adding heavyweight dependencies.
