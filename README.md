# detAIls

> *"Before we begin — let me get the detAIls."*

**A local-first meeting assistant for Greek + English.** Record, transcribe and get a brief of what was decided, with every line linked to the moment it was said. Speech and language models run on the Mac, so the audio never leaves the machine.

![detAIls recording a meeting: live waveform, live transcript, rolling notes and action items](docs/screenshot-record.png)

**Also known as**, in an earlier life and several naming meetings:
- **Debrief AI**: sounded like it would make you fill in a form afterwards.
- **AI Memo**: too short to argue with.
- **AI Notes**: too honest. Nobody wants their notes to be *that* obvious.

We went with **detAIls**, because the devil is in them, and now so is the AI.

---

## What it does

| | |
|---|---|
| **Record** | Live transcript and rolling notes while you talk. Audio is saved as you go. |
| **Transcribe** | Whisper (MLX, Mac GPU), large-v3 or turbo. Cleans up known Whisper junk and repeat loops. |
| **Brief** | Decisions, disagreements, to-dos, open questions, chapters. Quotes are checked against the transcript and click through to the audio. |
| **Ask** | Ask one recording a question and get an answer with quotes you can play. It searches by words, so ask in the language that was spoken. |
| **Find** | Library search finds words said in meetings, ignoring Greek accents. |
| **Follow up** | Tick to-dos, mark a decision wrong, copy a follow-up email, carry open items to the next meeting in a series. |
| **Compare** | Run different speech and language models on the same recording, and version the prompts. |
| **One click** | "Transcribe + Brief" chains the jobs. Give the number of people and the brief gets speaker labels. |

Speaker labels ("who talked", pyannote) run on real recordings, but **their accuracy is not measured yet**. Automatic counting has under-counted, so give the number of people. Names can be wrong when people talk over each other: in one by-ear check on fast two-person talk, most sampled pieces held both voices.

## How it works

```mermaid
flowchart LR
  B[Browser<br/>plain HTML/CSS/JS] <--> S[Python server<br/>aiohttp]
  S <--> DB[(PostgreSQL)]
  S --> Q[Job runner<br/>one GPU task at a time]
  Q --> W[Whisper<br/>MLX worker process]
  Q --> L[LLM<br/>LM Studio, local]
  Q -.-> D[pyannote<br/>speaker worker]
```

Engineering points worth a look:

- **Fits 32 GB:** a job runner and memory manager take turns on the GPU and refuse to load a model that will not fit.
- **Does not trust the model:** replies must match a JSON schema, quotes are looked up in the transcript, and unsupported names are dropped in code.
- **Long meetings:** transcripts are processed in chunks and then merged.
- **Crash-safe jobs:** model work runs in child processes with heartbeats and cancel.
- **Tests:** 1033 passing, 15 GPU tests excluded from the default run (measured December 2026).
- **Spec-first:** each change starts as an [OpenSpec](openspec/) proposal, then failing tests, then code. AI coding agents (Claude Code) did much of the implementation.

## Quick start (Apple Silicon Mac)

You need Python 3.12 via [uv](https://docs.astral.sh/uv/), Homebrew, PostgreSQL, and [LM Studio](https://lmstudio.ai) for the write-ups.

```bash
cp .env.example .env   # set DATABASE_URL
make setup             # once: ffmpeg, venv, packages, Whisper models (~4.6 GB)
make migrate           # create the tables
make run               # http://localhost:8765/library
make test              # needs DATABASE_URL_TEST (a database whose name ends in _test)
```
Models and ports are set in `models.toml` and `config.toml`.

### Who talked (optional, one-time Hugging Face step)
The Analyse page has a "Who talked" card (pyannote community-1, run offline after the transcript). The model is gated, so once:
1. Create a free Hugging Face account and a **read** token at huggingface.co/settings/tokens.
2. Accept the terms on the model page: https://huggingface.co/pyannote/speaker-diarization-community-1
3. Put `HF_TOKEN=...` in `.env` (git-ignored). Never paste or screenshot the token.
4. `make setup-diar` (installs pyannote.audio; heavy) and `make diar-model` (downloads the model, 64 MB).

After that the token is not needed any more: the model runs offline from the cache. Until then the card shows what is missing. Speaker labels are a guess (about 17-20% diarization error on meeting corpora, from the model card; not measured on your audio).

## Measured: speech-to-text (MacBook Pro M1 Pro, 32 GB)

One real take of the 1.5-min "AI plan" script, read by one person in three voices:

| model | words wrong | tech words right | final pass for ~75 s of audio |
|---|---|---|---|
| Whisper large-v3 | **18.8%** | 81% | 9.7 s |
| Whisper large-v3-turbo | 26.7% | 62% | **4.2 s** |

- **Live speed:** live text updates about every 1 s, and each update takes the model 0.7–1.5 s. Turbo uses about 1.8 GB of RAM.
- **Typical misses:** short English product names (Gemma → τζέμα, n8n → E10, triage → Trials, AI Act → IAAC).
- **Caveats:**
  - These numbers come from one speaker and one take each, so they are not a benchmark.
  - The reader added a few words that aren't in the script, and those count as errors.

## Next
- "Ask" across languages: an English question does not find a Greek answer yet.
- A better quote check. It runs today, but only its warnings are shown: the local model passed a quote that contradicted its point.
- Measure speaker-label accuracy against hand notes.

## Research
`research/greek-stt-candidates.md` compares the Greek speech-to-text options (Whisper, Canary, Parakeet, Parakeet-Greek, cloud APIs) with sources. The raw notes are in `research/notes/`.

## Privacy
Everything runs locally. Recordings and transcripts go to `sessions/`, which is git-ignored and never committed.
