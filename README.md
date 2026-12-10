# AI Video Studio

A mobile-first, multi-provider AI video production platform. Users can chat with an AI production director, upload Skills and media, connect GitHub tool repositories, plan scenes, generate assets, coordinate voice/lip-sync, and render videos through asynchronous jobs.

## Project status

**Foundation stage — architecture and starter scaffold only.** No provider credentials, production integrations, or completed video-generation pipeline are included yet.

## Core principles

- Build independently from a clean repository.
- Keep the frontend mobile-first, accessible, and lightweight.
- Treat uploaded Skills and GitHub repositories as untrusted input.
- Never execute repository scripts in the API process; use isolated workers/sandboxes.
- Store provider credentials as secrets; never commit keys or tokens.
- Track long-running production tasks as durable jobs with logs, retries, and checkpoints.
- Make provider capabilities explicit; do not assume every provider supports image, video, audio, or tool calling.
- Require user approval for paid generation, external actions, and risky tool execution.

## Planned modules

1. Web app and chat composer
2. Authentication, projects, files, and conversations
3. Provider registry, model catalog, and capability-aware router
4. Skill package upload, validation, versioning, and execution planning
5. GitHub repository scanner and approved tool registry
6. Sandboxed tool workers
7. Video production planner: story, characters, storyboard, scenes, shots
8. Image, video, voice, audio alignment, and lip-sync adapters
9. Timeline editor and FFmpeg render workers
10. Quality control, previews, exports, observability, and deployment

See docs/ARCHITECTURE.md, docs/ROADMAP.md, and docs/SECURITY.md.

The initial scaffold is intentionally small. Implementation proceeds module by module with tests and documented configuration.
