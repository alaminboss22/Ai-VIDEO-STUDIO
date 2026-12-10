# Backend

## Local development

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Set `SECRET_ENCRYPTION_KEY` in `.env` before saving provider credentials. Generate one with:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Create the first administrator from the backend directory. Never place the admin password in source control:

```bash
ADMIN_EMAIL="admin@example.com" ADMIN_PASSWORD="use-a-long-unique-password" python -m app.bootstrap_admin
```

Use a production database URL, `SESSION_COOKIE_SECURE=true`, HTTPS, a private encryption key, and a protected secret manager before public deployment.

## User API

- `GET /api/health`
- `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`
- `GET /api/auth/me`, `GET /api/auth/csrf`
- `GET/POST /api/projects`
- `GET/POST /api/conversations`
- `GET/POST /api/conversations/{id}/messages`
- `POST /api/files/upload`, `GET /api/files`, `GET /api/files/{id}` (authenticated private uploads)

## Admin API

- `GET /api/admin/overview`
- `GET /api/admin/users`
- `GET /api/admin/providers`, `PUT /api/admin/providers/{provider}`
- `POST /api/admin/providers/{provider}/test`
- `GET/POST /api/admin/models`
- `GET/POST /api/admin/skills`, `POST /api/admin/skills/upload` (validated `.md` / `.zip`)
- `GET/POST /api/admin/github/repositories`
- `GET /api/admin/jobs`, `GET /api/admin/audit-logs`

Only users provisioned with the `admin` role can access admin routes. Public registration always creates a normal user. Provider credentials are encrypted at rest with Fernet and are never included in provider list responses.

## Current implementation boundary

The User Site persists accounts, projects, conversations, and messages. The Admin Panel manages provider configuration, model catalogue records, Skills metadata/content, registered GitHub repositories, users, jobs and audit records. OpenAI and Google Gemini have live credential checks using bounded HTTP requests; test results are sanitized and audit-logged. Other providers can be configured but their live test adapters are not implemented yet. Admin can upload `.md` or `.zip` Skills; the importer requires exactly one `SKILL.md`, checks archive paths, symlinks, entry count, compressed/uncompressed size and compression ratio, and reads the Markdown without extracting or executing package files. LLM chat generation and the first AI pre-production planning worker are implemented. Image/video generation, TTS, lip-sync, FFmpeg rendering, and final media export still require dedicated adapters/workers.

## GitHub tool execution boundary

The repository scanner and Admin approval workflow are implemented. A separate worker-side Docker runner now provides a restricted Python-only execution primitive: no network, read-only root/source mount, non-root UID, dropped capabilities, no-new-privileges, 128 MiB RAM, 0.5 CPU, 32 process limit, 15-second wall-clock limit, and bounded input/output. The runner rejects mutable image tags and requires an immutable image digest already present locally. Execution remains disabled by default and is not exposed as an API endpoint. Persistent queue dispatch, execution history/status, running cancellation, Admin controls, and opt-in live Docker tests are implemented. Non-Python runtimes and live Docker host verification remain pending. Do not enable the sandbox in the public API service; deploy a separate worker with a dedicated Docker host/runtime.



## Tool execution queue
- [x] Persistent owner-scoped queue for Admin-approved Python tools
- [x] Admin job visibility and queued-job cancellation
- [x] Separate worker-side atomic claim and Docker sandbox handoff
- [x] Automatic worker polling and running-job cancellation
- [ ] Live Docker end-to-end validation on a dedicated host

- [x] Automatic dedicated worker polling loop with graceful SIGINT/SIGTERM shutdown
- [x] Tool job progress stage and progress indicator
- [x] Worker crash recovery/manual retry and running container cancellation
- [ ] Live Docker validation on a dedicated host


## AI video production pipeline

- [x] Persistent video job queue with owner-scoped status/detail API
- [x] Separate AI pre-production worker using configured text providers and optional Skills
- [x] Validated structured production package: characters, scenes, prompts, voiceover, music and render spec
- [x] User Site production package viewer and Admin stage visibility
- [x] Image generation adapters and character reference asset generation
- [x] Google Gemini Omni image-to-video adapter and owner-triggered scene clip generation
- [x] Google Vertex AI Gemini 3.8 TTS narration and per-scene dialogue audio assets\n- [ ] Word-level dialogue alignment, character-specific voices and lip-sync
- [ ] FFmpeg assembly, captions, audio mix, MP4 export and media QC

A job may progress through preproduction, image generation, scene clip generation and audio generation. A `videos_ready` or `audio_ready` job still does not mean a final edited MP4 has been rendered.


### Character and scene image generation

- [x] Admin-registerable image-capability models for OpenAI and Google Gemini
- [x] Owner-triggered image-generation queue from a saved production plan
- [x] Character reference illustrations and storyboard scene keyframes
- [x] Private MediaAsset storage and owner-checked image retrieval
- [x] Mobile User Site image gallery and resumable retry of incomplete assets
- [ ] Reference-image-conditioned scene generation and provider-specific advanced controls


### Scene video generation (Google Gemini Omni)

- [x] Admin-registerable Google Gemini provider model with capability `video`
- [x] Explicit owner action to queue scene clip generation after storyboard images are ready
- [x] Uses each generated scene keyframe as an image-to-video reference
- [x] Separate video worker with bounded operation polling and per-scene progress
- [x] Private MP4 storage, owner-only inline preview, retry skips completed clips
- [ ] Live Gemini Omni API validation and production worker deployment
- [ ] Multi-provider video adapters, TTS, lip-sync, FFmpeg assembly and final MP4 export

This stage creates up to 6 independent 8-second 720p scene clips per job using Google Gemini Omni. It does not concatenate clips or create a final edited film. Gemini Omni usage can incur provider charges. Configure an enabled `google_gemini` provider and an enabled model whose identifier is a supported `gemini-omni-1.2-flash` model and capability is `video`. The video worker must have outbound access to the Gemini API and private upload storage. The API integration has not been live-tested with billing-enabled credentials.


Provider API note: Google retired the Gemini Developer API Veo model family in October 2026. The implemented adapter therefore targets `gemini-omni-1.2-flash` through the `v1beta/interactions` API, not the retired Veo `:predictLongRunning` endpoint. The adapter requests inline MP4 output, polls the stored interaction, and bounds response size. Availability, account tier, regional access and billing are controlled by Google and must be verified on the configured API project.


### Narration and dialogue audio generation

- [x] Fixed Vertex AI Gemini 3.8 Flash TTS adapter using Google Cloud ADC
- [x] Admin provider/model registration with `google_vertex` and `audio` capability
- [x] User-triggered owner-scoped audio generation queue
- [x] Narration and each non-empty scene dialogue stored as separate private WAV assets
- [x] Authenticated inline audio playback in User Site
- [x] Retry skips already generated audio assets
- [ ] Per-character voice assignment and multi-speaker synthesis
- [ ] Word-level timestamps, subtitles and lip-sync
- [ ] Live Google Cloud credential test and worker deployment

This stage requires `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, and Google Cloud Application Default Credentials on the video worker. Configure an enabled Admin provider with ID `google_vertex` and an enabled `gemini-3.8-flash-tts` model with capability `audio`. The current implementation uses the `Kore` voice with narration/dialogue style instructions; it does not yet align audio to scene video or mix a finished soundtrack.


- [x] FFmpeg final timeline assembly: concatenate scene clips, mix narration/dialogue and optional uploaded soundtrack, export private H.264/AAC MP4.
- [ ] Actual phoneme/viseme alignment and character lip-sync animation.
- [ ] Subtitle generation, transitions, sound effects, and final media QC automation.
