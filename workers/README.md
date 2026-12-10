# Workers

Long-running and untrusted work belongs in workers, not in the API process.

Planned worker types:
- sandbox-tool-worker
- media-generation-worker
- audio-alignment-worker
- render-worker

Workers must enforce time, memory, CPU, disk, process, and network policies; report structured progress; support cancellation; and write outputs only to approved project storage.
