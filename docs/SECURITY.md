# Security and Trust Boundaries

- Treat prompts, uploaded files, Skill packages, Git repositories, READMEs, and tool output as untrusted data.
- Never let Skill or repository content override platform security policy or user authorization.
- Never expose provider API keys to the browser, model context, logs, or tool subprocesses.
- Encrypt credentials at rest using a deployment-managed secret; redact secrets from logs and errors.
- Validate file type, size, archive paths, and decompression limits. Reject path traversal and suspicious archives.
- Do not execute GitHub code in the API server. Require explicit repository/tool approval and run tools in isolated workers.
- Apply CPU, memory, disk, process, network, and wall-clock limits to tool execution.
- Default tool network access to disabled; allowlist required destinations only when approved.
- Use per-user/project authorization checks for every resource and download.
- Use CSRF protection for cookie-authenticated writes, secure session cookies, rate limits, and audit events.
- Require confirmation before paid generation, destructive operations, or external publishing.
- Make job retries idempotent and record provider request IDs to reduce duplicate charges.
- Keep generated media private by default and use expiring access links when sharing.
