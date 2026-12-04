# Biblios Echo

**Find the part of a sermon you remember, even when you can't remember its title.**

## Why Echo exists

After Sunday, it’s easy to let a sermon stay in the archive. When you do want to go back, you might remember something the pastor said but not the name of the message. A sermon might be titled *Week Four*, while what stayed with you was a point about forgiving someone who never apologized. Searching YouTube for that phrase may not surface the right sermon, especially when the words you remember aren’t in the title or description.

Echo makes it easier for members to revisit what their church has taught. Search a phrase you heard, a Scripture reference, or a question you’re wrestling with. Echo searches the words spoken inside the church’s sermon library and shows the most relevant excerpts. When a recording is linked, you can jump straight to the moment. Rather than answering for the pastor, Echo helps you find where they addressed your question and hear it in context.

**2819 Echo** is the sample search page for **Biblios Echo**. The visible title and church name are configurable; the 2819 example uses fictional sermon material and is not an official 2819 Church integration.

![Echo pipeline: staff upload an authorized recording, the worker transcribes it with timestamps, chunks and embeds the transcript, and search retrieves excerpt and video time. The optional YouTube channel connection supplies metadata, not the recording.](docs/echo-pipeline.svg)

## Screenshots

These screenshots show an illustrative **2819 Echo** concept styled after the look of 2819 Church. The prototype uses fictional sermons and is not affiliated with, endorsed by, or connected to 2819 Church.

| Sermon search | Staff Studio |
| --- | --- |
| [![2819 Echo homepage with a Scripture search result](docs/screenshots/homepage.png)](docs/screenshots/homepage.png) | [![2819 Echo Staff Studio showing the sermon import form and processing history](docs/screenshots/staff-studio.png)](docs/screenshots/staff-studio.png) |

## Try it locally

From the root of this repository, with Python 3 installed:

```sh
python3 backend/echo.py
```

Open <http://127.0.0.1:8765>. Search by a topic, a Scripture reference, or a phrase, or pick an example on the search page. The starter library uses fictional sermons, so you can try search without a church account, API key, or downloaded recording.

To try the staff view, stop the server, choose a local password of at least 10 characters, and restart it:

```sh
export ECHO_ADMIN_PASSWORD='replace-with-a-local-password'
python3 backend/echo.py
```

Open **Staff studio** and use the password you set. Run a sample import to see how a recording moves through the job stages. A recording is searchable only once its index is ready. The sample import is a fixture, not a live Whisper or YouTube run.

## How search works

1. **Ingest.** Staff upload an authorized recording and can include its YouTube watch URL so listeners have a place to play the original.
2. **Transcribe.** FFmpeg prepares the audio, then Whisper extracts timestamped speech.
3. **Index.** Echo splits the transcript into short passages, keeps their start times, and creates searchable vectors.
4. **Retrieve.** Echo compares the search query with the indexed passages and returns sermon titles, matching excerpts, and source timestamps. The excerpt is the evidence; it isn't an AI-written recap.

This is the retrieval side of RAG (retrieval-augmented generation). If a generated answer is added, it should use only retrieved excerpts, cite the sermon and timestamp, and decline to answer if the library doesn't support the answer.

## Customize for another church

```sh
ECHO_BRAND="Broward Echo" ECHO_CHURCH="Broward Church" python3 backend/echo.py
```

The church name comes from environment settings. To adapt the visual style, edit the homepage palette tokens (such as `--public-paper`, `--public-forest`, and `--public-sprout`) and `--public-sans` type stack in [echo.css](backend/echo_web/echo.css). Branding changes the presentation, not the data permissions. Use a separate deployment and database per church unless tenant isolation has been implemented and verified.

Run the offline regressions with `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s backend/tests`. The older Next.js and FastAPI files remain for reference; this prototype uses the entry point above.

See the [backend setup and rollout guide](docs/BACKEND.md) for real audio processing, semantic embeddings, and optional YouTube channel discovery.

## What you'd need to host it

**Run it locally:** Python and SQLite are enough for the sample library and basic word-based vector search. For real recordings, add FFmpeg, whisper.cpp, and a Whisper model. Add Sentence Transformers if you want learned semantic embeddings.

**Pilot it with a church:** The proposed setup is [Vercel](https://vercel.com/docs/deployments) for the search and Staff Studio pages, a Python API and long-running media worker on a host such as [Railway](https://docs.railway.com/build-deploy), and [Supabase Postgres with pgvector](https://supabase.com/docs/guides/ai/vector-columns) for embeddings, transcript passages, timestamps, and source references. The pilot also needs staff accounts, private media storage, and a durable job queue. This hosted setup isn't implemented or deployed in this prototype. See the [production stack breakdown](docs/BACKEND.md#recommended-production-stack).
