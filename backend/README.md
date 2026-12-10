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
- `GET /api/skills` (active Skill catalogue)
- `GET /api/models` (enabled text models only; no credentials returned)
- `POST /api/agent/respond` (authenticated, owner-scoped chat generation with Skill and model selection)
- `POST /api/video-jobs`, `GET /api/video-jobs` (owner-scoped production requests)
- `GET /api/github/tools`, `POST /api/tool-jobs`, `GET /api/tool-jobs` (approved Python tools and owner-scoped execution queue)

## Admin API

- `GET /api/admin/overview`
- `GET /api/admin/users`
- `GET /api/admin/providers`, `PUT /api/admin/providers/{provider}`
- `POST /api/admin/providers/{provider}/test`
- `GET/POST /api/admin/models`
- `GET/POST /api/admin/skills`, `POST /api/admin/skills/upload` (validated `.md` / `.zip`)
- `GET/POST /api/admin/github/repositories`
- `POST /api/admin/github/repositories/{id}/scan` (bounded, read-only Git tree inventory)
- `GET /api/admin/github/repositories/{id}/tools`
- `POST /api/admin/github/tools/{id}/review` (Admin approve/reject)
- `GET /api/admin/tool-jobs`, `POST /api/admin/tool-jobs/{id}/cancel`, `POST /api/admin/tool-jobs/{id}/retry`
- `GET /api/admin/jobs`, `GET /api/admin/audit-logs`

Only users provisioned with the `admin` role can access admin routes. Public registration always creates a normal user. Provider credentials are encrypted at rest with Fernet and are never included in provider list responses.

## Current implementation boundary

The User Site persists accounts, projects, conversations, and messages. The Admin Panel manages provider configuration, model catalogue records, Skills metadata/content, registered GitHub repositories, users, jobs and audit records. OpenAI and Google Gemini have live credential checks using bounded HTTP requests; test results are sanitized and audit-logged. Other providers can be configured but their live test adapters are not implemented yet. Admin can upload `.md` or `.zip` Skills; the importer requires exactly one `SKILL.md`, checks archive paths, symlinks, entry count, compressed/uncompressed size and compression ratio, and reads the Markdown without extracting or executing package files. The User Site can select an active Skill and create owner-scoped video job records with project, Skill, reasoning level, and model preference. These jobs deliberately remain `awaiting_engine`; no worker consumes them yet, so no video is falsely reported as generating. The chat agent now calls bounded OpenAI Chat Completions and Google Gemini `generateContent` adapters using enabled Admin-configured text models. Auto mode chooses an available model; manual mode selects a configured model record. Provider keys are decrypted only server-side, request/response sizes are bounded, provider errors are sanitized, and usage units are logged. This is text-agent support only; image/video/audio generation and the production worker remain separate roadmap work. LLM chat generation, video/audio generation, and background video rendering still require their dedicated adapters/workers.

## GitHub tool execution boundary

The repository scanner and Admin approval workflow are implemented. A separate worker-side Docker runner now provides a restricted Python-only execution primitive: no network, read-only root/source mount, non-root UID, dropped capabilities, no-new-privileges, 128 MiB RAM, 0.5 CPU, 32 process limit, 15-second wall-clock limit, and bounded input/output. The runner rejects mutable image tags and requires an immutable image digest already present locally. Execution remains disabled by default and is not exposed as an API endpoint. A persistent queue, owner-scoped job history, Admin job listing/cancellation/manual retry, stale-claim recovery (interrupted, never auto-requeued), and a separate worker consumer are implemented. Automatic polling/broker dispatch, running-job cancellation, non-Python runtimes, and live Docker integration tests remain pending. Do not enable the sandbox in the public API service; deploy a separate worker with a dedicated Docker host/runtime.



Running tool jobs can be cancelled by Admin. The API marks them
`cancelling`; the dedicated worker polls this flag and targets only the
container ID written by that execution's Docker `--cidfile`. The API process
does not call Docker. Cancellation is cooperative at the worker polling
interval and is confirmed only after the Docker CLI exits.


## Worker shutdown and live Docker verification

SIGINT/SIGTERM stops the worker from claiming new jobs. A currently executing
job is allowed to finish (bounded by the sandbox wall-clock limit), its
database session is closed, and then the worker exits. This drain behavior
avoids abandoning a container during ordinary deployments. A hard kill or
host failure remains a crash scenario and is handled as an interrupted job;
operators should inspect it before retrying.

Opt-in live Docker tests are documented in workers/README.md. They require a
preloaded immutable image digest and are intentionally excluded from ordinary
CI and public API deployment.

### Dedicated worker deployment and observability

See workers/README.md for the systemd unit, protected worker environment template, host preflight checks, and isolated-VM deployment sequence.

Admin-only monitoring endpoints:
- GET /api/admin/worker/health — latest worker heartbeat and lightweight process resource snapshot.
- GET /api/admin/tool-jobs/{job_id}/logs — persisted execution lifecycle events from the audit log.

The worker must run on a dedicated Docker host. Its Docker group membership is effectively root-equivalent; do not grant Docker socket access to the public API service or to tool containers.

## AI video pre-production worker

The first video pipeline stage is implemented as a separate, non-Docker worker:

    cd backend
    python -m app.video.worker

It atomically claims queued video jobs, selects an enabled OpenAI or Google Gemini text model configured in Admin, applies the selected active Skill as bounded untrusted workflow guidance, and creates a validated JSON production package containing the concept, logline, characters, scene-by-scene visual/image/video prompts, dialogue, voiceover, music direction, and render specification. It stores provider usage and audit events. Jobs move through queued, planning_script, planning_storyboard, and preproduction_complete; successful jobs are status plan_ready with progress 60. This progress does not mean a video file exists.

The User Site can view the saved production package and scene prompts. Admin Jobs shows the current stage and plan title. Install the separate systemd service from workers/systemd/ai-video-production-worker.service and configure workers/deploy/video-worker.env.example. This worker needs outbound access to the configured AI provider and the shared database, but does not need Docker access. Keep it isolated from the public API process.

Not yet implemented: image generation, video model adapters, TTS, lip-sync, compositing, FFmpeg rendering, MP4 storage/export, and final media quality checks. Never label a plan_ready job as rendered or expose a fake output URL.


## Character reference and scene image generation

After a video job reaches `plan_ready`, the owner can select **Generate character & scene images** in the User Site. The separate video worker claims the image task and uses an enabled Admin-registered model with capability `image` from either the `openai` or `google_gemini` provider. Register the exact image model identifier under Admin → Models and enable the provider with its encrypted API key. OpenAI GPT Image models and Gemini native image-generation models are supported by fixed HTTPS endpoints; no arbitrary provider URL is accepted.

The worker creates up to 4 character reference illustrations followed by up to 8 scene storyboard keyframes per request (12 images maximum), stores validated PNG/JPEG/WebP bytes in private MediaAsset storage, and writes owner-scoped asset IDs into the video production plan. User image access goes through the authenticated `GET /api/files/{asset_id}` route. Failed image jobs can be retried; already completed character/scene assets are skipped to avoid duplicate generation. Image provider calls can incur charges. Do not enable an image model until its billing and model identifier have been checked.

This stage generates static reference/keyframe images only. It does not create animated clips, feed image references back into image-to-video generation, perform lip-sync, or render MP4. The video worker needs network access to the configured image provider and write access to the private upload directory; it does not require Docker.


## Scene-by-scene image-to-video generation

After the owner generates character/scene images, the User Site exposes **Generate scene video clips**. The API queues an owner-scoped job and the separate video worker uses each scene keyframe as the starting image for Google Gemini Omni image-to-video generation. The first adapter uses the Google Gemini API fixed host and accepts only `gemini-omni-1.2-flash` model identifiers. It polls the stored asynchronous interaction with a bounded 20-minute deadline, extracts the inline base64 MP4 from the model-output step, validates the MP4 container signature and response size, and stores clips as private `MediaAsset` files. The User Site can play each clip inline through an owner-checked endpoint.

Limits: at most 6 scene clips per job, each requested at 8 seconds and 720p through `v1beta/interactions` with inline delivery. This is a clip-generation stage, not a final edit: clips are not concatenated, voiceover/music are not mixed, and no final MP4 export is produced. Retrying a failed job skips scene clips already stored. The video worker needs an enabled `google_gemini` provider and a model registered in Admin with capability `video` and a supported Gemini Omni model ID. Provider charges may apply; generation is always user-triggered, never automatic. Live provider calls and production deployment have not yet been verified.

## Narration and scene dialogue TTS

After pre-production, the owner can request **Generate narration & dialogue** in the User Site. The dedicated video worker synthesizes the plan's narration as one voiceover asset and each non-empty scene dialogue as a separate audio clip. It stores validated WAV files in private MediaAsset storage and exposes them through owner-checked inline audio endpoints. Completed audio items are skipped on retry.

The first TTS adapter uses Google Cloud Vertex AI Gemini 3.8 Flash TTS (`gemini-3.8-flash-tts`) through the fixed Vertex AI `generateContent` endpoint. Register an enabled provider with ID `google_vertex`, then register an enabled model with capability `audio` and that exact model ID. Configure `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION` on the worker. Authenticate the worker using Application Default Credentials, preferably an attached service account with least-privilege Vertex AI permissions; for a VM/container, set `GOOGLE_APPLICATION_CREDENTIALS` to a protected credential file path. Do not paste service-account JSON or access tokens into the browser or provider API-key field.

The first pass uses the `Kore` voice for narration and dialogue with different style directions. It does not yet create distinct per-character voices, word-level timestamps, subtitles, lip-sync, or a mixed final soundtrack. TTS usage can incur Google Cloud charges. Live credential-based generation and deployment have not yet been verified.


## Final MP4 rendering

The dedicated video worker also processes `queued_render` jobs with `app.video.render`. Install FFmpeg/FFprobe on that worker host. It concatenates up to six owner-verified scene MP4 clips, aligns scene dialogue using the generated per-line duration metadata, mixes narration and optional uploaded background music, and stores the final H.264/AAC MP4 as a private MediaAsset. The user queues export through `POST /api/video-jobs/{job_id}/render`; optional music is attached through `POST /api/video-jobs/{job_id}/soundtrack` with an owner-owned audio asset ID. Final output is `/api/files/{asset_id}/video`. Jobs become `rendered` only after FFmpeg succeeds. This is timeline assembly, not actual phoneme/viseme lip-sync or subtitle rendering.
