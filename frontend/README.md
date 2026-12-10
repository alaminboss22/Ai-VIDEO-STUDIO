# User Site

The mobile-first User Site lives in this directory.

## Run locally

From the repository root, start the API in `backend/` (see backend README), then serve the repository root:

```bash
python -m http.server 8080
```

Open `http://127.0.0.1:8080/frontend/` for the User Site and `http://127.0.0.1:8080/admin/` for the Admin Panel. The frontend uses `http://127.0.0.1:8000` as its local API by default. Set `window.AI_VIDEO_STUDIO_API` before the page scripts if a different API origin is used.

The current User Site supports account sign-in/registration, session restore, project creation/listing, conversation persistence, and message history. Image, audio, video, document, Markdown, and ZIP attachments can be uploaded to private per-user local storage (30 MB default limit). AI responses are not generated until provider adapters and the agent runtime are connected.
