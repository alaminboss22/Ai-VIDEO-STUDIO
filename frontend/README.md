# User Site

The mobile-first User Site lives in this directory.

## Run locally

From the repository root, start the API in `backend/` (see backend README), then serve the repository root:

```bash
python -m http.server 8080
```

Open `http://127.0.0.1:8080/frontend/` for the User Site and `http://127.0.0.1:8080/admin/` for the Admin Panel. The frontend uses `http://127.0.0.1:8000` as its local API by default. Set `window.AI_VIDEO_STUDIO_API` before the page scripts if a different API origin is used.

The current User Site supports account sign-in/registration, session restore, project creation/listing, conversation persistence, and message history. Image, audio, video, document, Markdown, and ZIP attachments can be uploaded to private per-user local storage (30 MB default limit). AI responses are not generated until provider adapters and the agent runtime are connected.


## Modular visual layer

The User and Admin interfaces are static frontend applications and remain separate from the FastAPI API. The visual layer now uses independent browser modules:

- `theme.js`: system, light and dark theme selection using CSS custom properties; preference is local to the browser.
- `haptics.js`: optional, user-controlled vibration feedback. It is disabled by default and safely degrades when the browser/device does not support vibration.
- `waveform.js`: decorates dynamically rendered audio players with an animated waveform while audio is playing. It does not modify audio files or call backend endpoints.

The Admin page reuses the shared theme and haptics modules from `../frontend/`. Both interfaces retain their existing API base configuration, routes, authentication flow and data contracts. Theme and haptic preferences are presentation-only and are not stored in the backend.
