# PodcastCraft AI status

Updated: 2026-12-16

## Current checkpoint

Status: Core implementation is regression-tested. A full browser-to-backend-to-n8n document-to-audio-to-video run remains unverified because those local services are unavailable in this execution environment.

Preserved current local settings: Ollama provider; `qwen2.5:3b` generation; `llama3.2:3b` verification; `nomic-embed-text`; one fact-check worker; 360-second Ollama timeout; existing Vulkan/GTX 1650 setup; Nix shell and Python environments; database, media, frontend, n8n Docker networking, privacy controls, and video assets. `.env` was not changed during this resume.

## Completed during this resume

- Added an explicit human review action in Activity. Reviewers can edit the proposed title and dialogue, then approve and resume audio generation.
- Added an API route that atomically claims only `REVIEW_REQUIRED` jobs, validates speaker configuration, blocks privacy-quarantined documents, calls the existing supervisor finalizer, records hash-bound `HUMAN_REVIEW` approval, and completes the existing job/podcast persistence flow.
- Human-approved scripts remain attached to the job if the worker restarts or rendering fails, allowing a safe retry. Fact-check approval remains hash-bound and separate from human review.
- Human review resume was exercised through the API handler with actual Kokoro CPU synthesis and SQLite media persistence. The generated MP3, timeline, audio BLOB, and hash-bound human approval were verified.
- Retrying a human-approved render uses the existing `VoiceAgent.overwrite` support for that same job ID, avoiding a stale MP3 blocking a resumed attempt.
- Added fact-check correction-cycle detection and early stop for repeated identical independent-verifier objections. Unresolved scripts stay unapproved and go to human review.
- Updated stale mocked tests to the current entry-level correction contract and corrected worker/supervisor test fixtures.
- Updated README instructions to preserve current model names, local-only configuration, and the existing n8n Docker service.
- Timestamped backups were created before each modification. See `CODEX_PROGRESS.md` for their paths.

## Verified tests

- Fact-check suite: `pytest -q tests/test_fact_checker_stability.py tests/test_fact_checker_reliability.py tests/test_dual_model_verification.py tests/test_final_verifier.py` — 21 passed, 5 skipped. Skipped cases require the configured live Ollama verifier model, which is unavailable here.
- Human-review, job-repository, and persistence suite: `pytest -q tests/test_human_review_resume.py tests/test_job_repository.py tests/test_podcast_persistence.py` — 11 passed.
- Supervisor/worker review regressions: `pytest -q tests/test_supervisor_reliability.py tests/test_background_worker.py tests/test_voice_fact_checker.py tests/test_human_review_resume.py tests/test_job_repository.py tests/test_podcast_persistence.py` — 33 passed.
- Combined current stability suite — 55 passed, 5 skipped in 11.18s. The skips require live Ollama, unavailable in this environment.
- `npm run lint` — exit 0; existing warnings remain in older pages/components.
- `npm run build` — passed.
- Prior checkpoint verified real Kokoro MP3 generation for all three voice modes and FFprobe-backed video rendering for kids, academic, enterprise, and professional modes. Those renderer/TTS files were not changed in this resume.

## Blockers and limits

- Ollama at `localhost:11434`, backend at `localhost:8001`, and n8n at `localhost:5678` were not reachable in this session. Live dual-model factual decisions and the full browser/n8n job path could not be tested.
- The full browser-to-n8n-to-audio-to-video workflow remains unverified. The review approval endpoint and MP3 persistence path passed an actual CPU Kokoro integration test; video renderer modes passed in the previous checkpoint.
- CUDA was unavailable in this execution environment, so the prior media checks used CPU. The host GTX 1650/Vulkan performance remains to verify on NixOS.
- Frontend lint reports pre-existing warnings in Dashboard, MediaLibrary, App, AudioStudio, and VideoStudio.
- The project directory has no usable Git metadata.

## Startup for the existing NixOS setup

From the project root, enter the existing `nix-shell`. In separate terminals, ensure the configured Ollama service is running, then start:

```bash
.venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8001
.venv/bin/python -m workers.video_worker
cd frontend-v2 && npm run dev -- --host 0.0.0.0 --port 5174
```

Leave the existing n8n Docker container and network configuration unchanged. The API starts its podcast worker during FastAPI lifespan. The frontend uses its existing Vite proxy; n8n's existing workflow backend address is `http://172.17.0.1:8001`.

## Exact next action

On the NixOS host, verify Ollama reports both configured models and Vulkan/GTX 1650 availability. Then start the backend, video worker, and frontend while leaving the existing n8n container running. Submit a document, complete Activity human review if requested, verify MP3 playback/download, generate a video, and verify MP4 playback/download.
