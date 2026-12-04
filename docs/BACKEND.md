# Biblios Echo backend

This guide is for the local Echo prototype served by `backend/echo.py`. It does not require the legacy Supabase/Qdrant backend or its configuration.

## Local mode and authorized media

1. Start the server from the repository root with `python3 backend/echo.py`. The browser UI and API use the same origin, `http://127.0.0.1:8765`.
2. Set `ECHO_ADMIN_PASSWORD` before starting the server to enable the staff view. Set `ECHO_BRAND` and `ECHO_CHURCH` to change the church-facing name.
3. For real transcription, install FFmpeg and [whisper.cpp](https://github.com/ggml-org/whisper.cpp) so the server can run `ffmpeg` and `whisper-cli`. Download a compatible Whisper model from the project's model instructions and set `ECHO_WHISPER_MODEL` to its path (default: `backend/models/ggml-base.en.bin`). Start with a short recording you own or have permission to process.
4. Sign in, submit the recording with its title and speaker, and optionally supply the corresponding YouTube watch link. MP3, M4A, WAV, MP4, MOV, and WebM are supported, up to 64 MiB per staff upload. Watch the job stages and verify the result by searching for a phrase you know is in the recording. Check at least one late-in-sermon result and compare the timestamp against the source. A watch URL is a playback reference, not permission to download media from YouTube.

The default, offline search mode uses hashed word features, not a learned semantic model. To try semantic embeddings, install `sentence-transformers` in a Python virtual environment and start with `ECHO_EMBEDDINGS=semantic` (all-MiniLM-L6-v2). The first load may download the embedding model. Use a fresh index when changing embedding models so the query and stored vectors use the same representation. SQLite defaults to `~/.local/share/biblios-echo/echo.sqlite3`; use `ECHO_DB` to set a separate file for another deployment or embedding mode. Use `ECHO_PORT` to change the local port. Set `ECHO_DEMO=0` if you don’t want fictional sermons seeded into a fresh database. The local SQLite data contains transcript excerpts and job information; do not commit it or include real church transcripts in a portfolio copy.

## From a YouTube publication to an automatically indexed sermon

**Opt-in prototype; no live 2819 channel is connected.** Use a church-approved channel. Find [its uploads playlist ID](https://developers.google.com/youtube/v3/guides/implementation/videos), enable the YouTube Data API in your Google Cloud project, and set all three variables before starting Echo:

```sh
export ECHO_YOUTUBE_API_KEY='replace-with-your-api-key'
export ECHO_YOUTUBE_UPLOADS_PLAYLIST='replace-with-the-approved-uploads-playlist-id'
export ECHO_MEDIA_INBOX='/path/to/church-originals'
```

At startup and every five minutes, the watcher requests up to 10 recent entries via [`playlistItems.list`](https://developers.google.com/youtube/v3/docs/playlistItems/list). This is a recent-upload watcher, not a full library backfill. Echo matches new video IDs and retains their watch URLs for playback.

The church's publishing workflow should also place its **original recording** in a storage location it controls and associate it with the video ID. Name each file `VIDEO_ID.mp3`, `.m4a`, `.wav`, `.mp4`, `.mov`, or `.webm` (replace `VIDEO_ID` with the actual ID). Write to a temporary filename first, then rename the completed file to the matching name so the watcher never reads a partial file. Once both pieces are present, Echo can queue that original for processing. If only the video ID is present, leave the job waiting for the original instead of reporting a completed import. The church's rights to its recording do not substitute for YouTube's prior approval to download from its API service; see [YouTube's developer policies](https://developers.google.com/youtube/terms/developer-policies/). Nothing in the local setup requires a YouTube credential or downloads an arbitrary watch URL.

## Recommended production stack

This is a deployment recommendation, not code or infrastructure this prototype has shipped. The current version serves the browser UI and API with Python, stores jobs and the search index in local SQLite, and runs processing in the same local process. It doesn't require Vercel, Railway, or Supabase to run locally.

| Component | Recommended tool | What it does |
| --- | --- | --- |
| Web frontend | [Vercel](https://vercel.com/docs/deployments) | Hosts the public search and Staff Studio pages. Route API requests to the Python service; don't run sermon transcription in a web request. |
| API and background worker | [Railway services](https://docs.railway.com/build-deploy), or a comparable container host | A Python API handles search and job status. A separate long-running worker takes queued jobs, runs FFmpeg and Whisper, chunks transcripts, generates embeddings, and writes the index. |
| Database and vector search | [Supabase Postgres + pgvector](https://supabase.com/docs/guides/ai/vector-columns) | Stores sermon metadata, passage text, timestamps, source video references, and embedding vectors. pgvector stores and searches vectors; a consistently versioned model generates them. |
| Accounts, files, and processing queue | [Supabase Auth](https://supabase.com/docs/guides/auth), [Storage](https://supabase.com/docs/guides/storage), and [Queues](https://supabase.com/docs/guides/queues), or equivalents | Use individual staff accounts, a private object bucket for authorized originals, and a durable queue with retries. Staff uploads go directly to private storage using an authorized upload flow. The API enqueues a storage reference, not a media file. |
| Optional publication detection | [YouTube Data API](https://developers.google.com/youtube/data/reference/rest/v3/playlistItems/list) | Watches a church-approved uploads playlist for metadata; matches video IDs to church-provided originals. The watcher does not download audiovisual content from YouTube. |

**Typical job:** Staff upload an authorized original → API records the job → worker transcribes, embeds, and indexes → search retrieves timestamped passages. If YouTube discovery is enabled, the worker still needs the corresponding church-supplied original.

### Before a church pilot


- Use individual staff accounts with role checks; keep the public search route read-only.
- Replace the single-process prototype worker with a durable queue, retries, idempotent indexing, and a way to remove a sermon from both search and storage.
- Verify that changing the church name isn't the only tenant boundary. Prefer one instance and separate storage per pilot church.
- Test automatic intake end to end with a single approved short recording, including duplicates, a missing original, a failed transcription, and a timestamped search result.
- Keep tokens and passwords in deployment secrets. Do not deploy the legacy backend as-is; rotate any real services' secrets previously committed there before reusing that infrastructure.
