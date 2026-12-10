# Implementation Roadmap

## Stage 0 — Repository foundation
- [x] Establish clean repository and project rules
- [x] Add architecture, security, and roadmap documents
- [x] Add application skeleton and automated checks

## Stage 1 — Product foundation
- [x] Mobile-first User Site and separate Admin Panel foundations
- [x] Backend health, auth, projects, conversations, messages, and private file APIs
- [x] Database models, initial Alembic migration, and automated tests
- [x] Admin-only role protection and first-admin bootstrap command
- [ ] Complete browser-level UX pass and account-management controls

## Stage 2 — AI provider system
- [x] Encrypted credential storage and redacted provider listing
- [x] Admin-managed provider records and model catalogue records
- [x] Provider adapter contract and live OpenAI/Gemini credential checks (bounded timeout, sanitized result, audit log)
- [ ] Manual/Auto routing, timeouts, retries, usage accounting

## Stage 3 — Skills
- [x] Skill registry database and Admin Panel metadata/content registration
- [x] Secure SKILL.md and ZIP upload pipeline (no extraction/execution; path, symlink, entry, size and compression checks)
- [ ] Archive/path validation and prompt-injection boundaries
- [ ] Project skill attachment, planning, and output validation

## Stage 4 — GitHub tools
- [x] Admin repository registry
- [ ] README/tree/dependency scanner
- [ ] Tool manifest and static validation
- [ ] Isolated sandbox execution with resource limits and explicit approval

## Stage 5 — Video production
- [x] Video job and media asset database foundations
- [ ] Script, character bible, storyboard, scene/shot schemas
- [ ] Image/video/voice provider adapters
- [ ] Audio alignment and lip-sync integration
- [ ] Timeline assembly and FFmpeg rendering
- [ ] Quality checks, preview, and export

## Stage 6 — Reliability and deployment
- [x] Backend CI tests and frontend JavaScript syntax checks
- [ ] End-to-end tests and security review
- [ ] Job observability, cancellation, retries, and recovery
- [ ] Deployment configuration, backups, and operational guide

A checkbox is marked complete only after implementation and verification, not merely design. Live AI generation and production deployment are not yet complete.
