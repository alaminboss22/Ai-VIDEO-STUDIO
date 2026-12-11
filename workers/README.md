# Workers

Long-running and untrusted work belongs in workers, not in the API process.

Planned worker types:
- sandbox-tool-worker
- media-generation-worker
- audio-alignment-worker
- render-worker

Workers must enforce time, memory, CPU, disk, process, and network policies; report structured progress; support cancellation; and write outputs only to approved project storage.


## GitHub tool sandbox (foundation)

The sandbox primitive currently supports **Python tools only** and is deliberately disabled by default. It is a worker-side library, not an API route. A future queue consumer must call `execute_approved_python_tool` in a dedicated worker process after receiving an approved tool job.

Security controls for each container:
- immutable image digest required; image is never pulled at runtime (`--pull=never`)
- no network, read-only root filesystem, read-only source/input mount
- non-root UID, all Linux capabilities dropped, no-new-privileges
- 128 MiB memory, 0.5 CPU, 32 process limit, 15-second wall clock
- 8 MiB temporary filesystem; source, input and returned output are bounded
- no provider keys, GitHub token, host paths beyond the read-only temporary mount, or Docker socket are passed into the container

Set `SANDBOX_ENABLED=true` only in a separately deployed worker after installing Docker and pinning `SANDBOX_IMAGE` to a trusted image digest. The configured image must already be present locally. Never expose the Docker socket to tool containers. Do not enable this inside the public API service.

Implemented: persistent queue dispatch, owner-scoped status, Admin cancel/retry controls, running-container cancellation, polling worker, and opt-in live Docker integration tests. Not yet implemented: non-Python runtimes, package installation inside tool containers, and verification on a dedicated live Docker host.


## Persistent GitHub tool execution queue

The API can enqueue requests for Admin-approved Python tools and users can read
only their own job records. Admins can inspect all jobs and cancel queued jobs.
The API never executes a tool. A dedicated process should call
`run_one_tool_job(db)` using a database session; it atomically claims one queued
record before invoking the existing Docker sandbox. Approval and repository
availability are checked again at execution time.

A dedicated polling worker is available as python -m app.sandbox.queue_worker. It runs one job at a time, closes each database session, and handles SIGINT/SIGTERM by finishing the current job and then stopping before claiming another job. It does not forcibly interrupt an active job on normal shutdown; the sandbox wall-clock limit bounds the drain time. Keep `SANDBOX_ENABLED=false` until
a separate worker host has Docker and a trusted immutable image digest.


## Automatic queue polling

The persistent consumer now has a long-running entry point. From the backend
directory, start it as a separate service/process:

```bash
python -m app.sandbox.queue_worker
```

It polls the database queue, atomically claims one queued job, validates current
Admin approval, and hands the tool to the isolated Docker runner. It handles
SIGINT/SIGTERM for graceful shutdown and sleeps between empty polls. Set
`WORKER_POLL_SECONDS=2` (or another value between 0.5 and 60) to tune polling.
The API process must not run this module and must not have Docker socket access.

Tool jobs expose progress stages: queued, starting, validating, running_sandbox,
completed, or failed. Progress is an approximate stage indicator, not a
percentage streamed from inside the script. A process crash after claim can leave a job in running state; stale jobs are marked interrupted and require explicit Admin retry. Running cancellation targets the exact container ID from the invocation-specific Docker cidfile. Keep sandbox disabled until a separate
worker host is provisioned with Docker and a trusted preloaded immutable image.


## Worker crash recovery and manual retry

Before each poll, the worker marks jobs that remain in `running` for more than
120 seconds as `interrupted`. They are never automatically re-executed:
after a worker crash, whether a container completed may be uncertain, and an
automatic retry could duplicate work. Admin can explicitly queue a new attempt
for a failed/interrupted job; the original record remains in history. This is
operator-approved retry, not an exactly-once guarantee. Running container
cancellation is still pending; only queued jobs can currently be cancelled.


## Running-job cancellation

Admin cancellation changes a running job to `cancelling`. The dedicated
worker polls that state while Docker is running. Each Docker invocation writes
its own `--cidfile`; cancellation validates the resulting hexadecimal
container ID and issues `docker kill <that-id>` only. It retries briefly to
cover the container-creation race and reports cancellation only after the
Docker CLI exits. The API process never receives Docker access. If termination
cannot be confirmed, the job is marked failed rather than falsely reported as
cancelled. Queued jobs can still be cancelled without starting a container.


## Opt-in live Docker integration tests

The default CI suite mocks Docker and never starts containers. On a dedicated,
isolated Docker-enabled worker host, preload a trusted image and pin it by
digest, then run:

    cd backend
    SANDBOX_LIVE_TEST=1 \
    SANDBOX_LIVE_IMAGE='python:3.12-alpine@sha256:REPLACE_WITH_VERIFIED_DIGEST' \
    pytest -q tests/test_sandbox.py

The live tests cover a real isolated Python container and cancellation of its
specific container. Replace the example digest with the digest verified on the
worker host; do not use a mutable tag or enable this on the public API host.
Normal CI skips these tests unless explicitly opted in.

## Dedicated worker deployment (systemd)

A host-level systemd unit and preflight validation are provided:
- workers/systemd/ai-video-tool-worker.service
- workers/deploy/worker.env.example
- workers/deploy/validate-worker-host.sh

Deploy only to a dedicated Linux VM/host with Docker Engine installed. Do not mount the Docker socket into the public API service. The worker's Docker access is effectively host-root access, so use a separate VM and a dedicated service account in the docker group. Keep the VM isolated from unrelated workloads.

Suggested installation sequence:
1. Deploy the repository at /opt/ai-video-studio, create its Python virtual environment, and install backend/requirements.txt.
2. Create the ai-video-worker service account and grant Docker access only on this dedicated VM.
3. Copy workers/deploy/worker.env.example to /etc/ai-video-studio/worker.env; replace placeholders, use a trusted preloaded immutable image digest, and set permissions to 0600.
4. Run database migrations from the backend release before starting the worker: alembic upgrade head.
5. Copy the systemd unit to /etc/systemd/system/, then run systemctl daemon-reload and systemctl enable --now ai-video-tool-worker.
6. Check systemctl status ai-video-tool-worker and GET /api/admin/worker/health.

The preflight script refuses startup unless sandbox execution is explicitly enabled, the image is digest-pinned, Docker is reachable, and the exact image is already present locally. No image pull occurs at runtime.

The admin-only worker health endpoint reports heartbeat age, state, process RSS, load average, PID, platform and Python version. A heartbeat older than 45 seconds or a stopped worker is reported as stale/stopped. These are lightweight process/host indicators, not full Docker daemon or host capacity telemetry.

Execution lifecycle events are written to Audit Logs. Admins can inspect one job's events at GET /api/admin/tool-jobs/{job_id}/logs. Inputs, source code, API keys and stdout/stderr are intentionally excluded from audit event details.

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


## AI video production worker: image-to-video scene clips

The video production worker also consumes user-triggered `queued_video` jobs. It checks queued audio generation first, then queued video clips, queued image generation, and queued pre-production planning:

```bash
cd backend
python -m app.video.worker
```

Configure the Admin provider `google_gemini` with a saved API key, then register an enabled model with capability `video` and a Google Gemini Omni model ID (for example, the currently available `gemini-omni-1.2-flash` where enabled for the API account). This stage uses each owner's generated storyboard image as the image-to-video starting frame. It requests up to six clips, 8 seconds each, at 720p, and stores validated MP4 files in the private upload directory.

The worker makes long-running provider requests and can remain busy for several minutes per scene. Keep it separate from the API service, allow outbound HTTPS to `generativelanguage.googleapis.com` and `aiplatform.googleapis.com`, and provision adequate disk space. Provider charges may apply. A job reaching `videos_ready` means scene clips exist; it does not mean a finished, edited movie exists. Live API credentials and deployment have not been tested yet.

## Narration and scene dialogue TTS

After pre-production, the owner can request **Generate narration & dialogue** in the User Site. The dedicated video worker synthesizes the plan's narration as one voiceover asset and each non-empty scene dialogue as a separate audio clip. It stores validated WAV files in private MediaAsset storage and exposes them through owner-checked inline audio endpoints. Completed audio items are skipped on retry.

The first TTS adapter uses Google Cloud Vertex AI Gemini 3.8 Flash TTS (`gemini-3.8-flash-tts`) through the fixed Vertex AI `generateContent` endpoint. Register an enabled provider with ID `google_vertex`, then register an enabled model with capability `audio` and that exact model ID. Configure `GOOGLE_CLOUD_PROJECT` and `GOOGLE_CLOUD_LOCATION` on the worker. Authenticate the worker using Application Default Credentials, preferably an attached service account with least-privilege Vertex AI permissions; for a VM/container, set `GOOGLE_APPLICATION_CREDENTIALS` to a protected credential file path. Do not paste service-account JSON or access tokens into the browser or provider API-key field.

The first pass uses the `Kore` voice for narration and dialogue with different style directions. It does not yet create distinct per-character voices, word-level timestamps, subtitles, lip-sync, or a mixed final soundtrack. TTS usage can incur Google Cloud charges. Live credential-based generation and deployment have not yet been verified.


## Character voices and lip-sync timing preparation

The video audio worker assigns a distinct allowlisted Gemini TTS prebuilt voice to each named character and synthesizes each dialogue line as its own WAV asset. Plans may provide `dialogue_lines` entries with `speaker`, `text`, and `emotion`; legacy scene-level `dialogue` remains supported as a fallback. A character may optionally specify a supported `voice_id`; otherwise the worker assigns a stable voice by character order.

Each generated dialogue asset stores its speaker, scene and line indexes, transcript, duration, and word timing package. Word boundaries are duration-weighted estimates, not forced-alignment/provider timestamps. The package is marked `estimated_duration_weighted` and `timing_prepared_not_rendered`; actual phoneme/viseme extraction, frame-accurate lip-sync, and final video compositing are not implemented by this stage. Gemini's native multi-speaker mode currently requires exactly two speakers, so this worker uses separate single-speaker synthesis requests to support any number of characters.


## FFmpeg final MP4 timeline render and audio mix

After scene clip generation reaches `videos_ready` (or audio generation is also complete), the owner can optionally upload an MP3/WAV/M4A/OGG soundtrack to the job and select **Render final MP4**. The API stores only an owner-verified audio asset reference in the production package. The separate video worker claims `queued_render`, validates every scene-video/audio asset against the job owner, probes media durations with FFprobe, and uses FFmpeg to normalize and concatenate up to six scene clips into a single 720p/30fps H.264 MP4.

Audio timeline behavior:
- narration starts at the beginning of the final timeline;
- each character dialogue line is delayed to its scene start, with lines ordered by scene and line index;
- optional uploaded background music is looped to the video duration and mixed at a lower level;
- tracks are resampled and mixed with a limiter, then encoded as AAC;
- if no audio assets exist, the export receives a silent AAC track so the MP4 has a consistent audio stream.

Install system binaries on the dedicated video worker host (they are not Python packages):

    sudo apt-get update
    sudo apt-get install -y ffmpeg

The worker requires both `ffmpeg` and `ffprobe` on PATH, private upload storage shared with the API, and enough disk space for source clips plus the final MP4. The render stage is bounded to six clips and 180 seconds of total scene footage; it re-encodes to H.264/AAC and stores the final result as a private MediaAsset exposed through the owner-checked video preview endpoint. A completed job is marked `rendered` with stage `final_mp4_ready`; `videos_ready` alone still means only that individual scene clips exist.

This renderer does not synthesize background music from the plan's text-only `music_direction`; the user may upload a licensed audio track. It does not yet add subtitles, transitions, sound effects, frame-accurate forced alignment, or actual character lip-sync animation. Live FFmpeg rendering on a deployed worker and live provider credentials have not yet been tested.


## Subtitle timeline and MP4 subtitle tracks

The video renderer builds SRT and WebVTT sidecar assets from speech transcripts and the timing metadata attached to generated voice assets. Scene dialogue cues are offset by the ordered scene video durations; narration cues begin at the start of the timeline. When cues exist, the renderer muxes a selectable `mov_text` subtitle track into the final MP4 and saves downloadable SRT/VTT files in the user's private media storage.

**Timing limitation:** Current TTS audio does not return acoustic word alignment in this implementation. Captions therefore use duration-weighted estimated word timings, clearly tagged `estimated_duration_weighted`. They are not forced alignment and should not be treated as frame-accurate. Actual phoneme/viseme-driven character mouth animation is not implemented by this subtitle phase.


## Optional acoustic word-level forced alignment

Generated TTS now supports optional WhisperX alignment against the known transcript. On success, word timestamps are marked `forced_alignment`; when the optional dependency/model is missing, unsupported, or fails, the worker keeps the clearly labelled duration-weighted estimate. This fallback does not fail otherwise valid TTS jobs.

On a dedicated Linux video worker with sufficient RAM and disk, install the optional package set from the backend directory:

```bash
pip install -r requirements-alignment.txt
```

Set `FORCED_ALIGNMENT_ENABLED=true` and `FORCED_ALIGNMENT_LANGUAGE=en` in the protected video-worker environment file. The first alignment may download the WhisperX acoustic alignment model; pre-cache the model before production and consider setting Hugging Face offline mode after the cache is ready. Alignment runs on CPU and model instances are cached in worker memory. Keep it disabled on low-memory Android/Termux devices and on the public API host. Do not add this optional dependency to the normal API requirements.

This stage provides word-level acoustic timestamps, not phoneme timestamps or rendered character mouth animation. Viseme/phoneme mapping and compositing are separate later work.
