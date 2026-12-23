# PodcastCraft AI

PodcastCraft AI turns uploaded PDF, DOCX, TXT, and PPTX documents into source-grounded podcast audio and synchronized educational or professional video. It combines a React studio, a FastAPI service, SQLite-backed jobs and media, local LLM/RAG services, Kokoro speech synthesis, and an n8n gateway.

## What it does

- Validates and extracts supported documents, sanitizes sensitive information, chunks content, and retrieves relevant source passages.
- Orchestrates document reading, research, script writing, duration optimization, fact checking, approval, and voice generation.
- Generates Alex (male), Sarah (female), or dual-host audio, with MP3/WAV output and speaker/viseme timelines.
- Renders independent video jobs from approved podcast audio, with professional, classroom, academic, and enterprise scenes, timed mouth shapes, visual aids, and projector content.
- Persists jobs and media in SQLite and exposes audio/video playback and downloads through the API and frontend.

## Architecture

The React/Vite client in `frontend-v2` calls the FastAPI app in `backend/main.py`. The API starts the podcast background worker in its lifespan. `workers/video_worker.py` handles queued video jobs separately. SQLite stores jobs, podcast metadata, and media; document retrieval uses the configured local Qdrant path and embedding model. `podcast_gateway.json` is the n8n webhook workflow that forwards document uploads and job parameters to the backend. Specialized agents live in `agents/`; media, planning, privacy, and persistence services live in `services/` and `repositories/`.

## Requirements and configuration

Use the existing `shell.nix` and Python environment; do not reinstall the project dependencies for a normal run. The shell provides Python 3.12, FFmpeg/FFprobe, Node.js, Ollama, and native libraries. Activate it from the project root with `nix-shell`.

Preserve the existing `.env` and NixOS settings. Current local generation uses `LLM_PROVIDER=ollama`, `LLM_MODEL=qwen2.5:3b`, `VERIFICATION_MODEL=llama3.2:3b`, `EMBEDDING_MODEL=nomic-embed-text`, `FACT_CHECK_WORKERS=1`, and a 360-second Ollama request timeout. Ollama is configured for Vulkan on the GTX 1650. The Ollama JSON schema simplification, strict Pydantic validation, and Kokoro offline/GPU loading settings are part of the working setup. Keep secrets in `.env`; do not commit it.

Expected local services include Ollama with the configured models, Qdrant if enabled by the retrieval configuration, and n8n. Model downloads are separate setup actions and are not performed by this README.

## Run the application

Start each command in the project root, in its own terminal, after entering `nix-shell`.

```bash
# Terminal 1: local model service
ollama serve

# Terminal 2: API (the podcast worker starts with the API lifespan)
.venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8001

# Terminal 3: video job worker
.venv/bin/python -m workers.video_worker

# Terminal 4: frontend
cd frontend-v2
npm run dev -- --host 0.0.0.0 --port 5174

# Use the existing n8n Docker container and workflow.
# Do not start a second n8n instance.
```

Open the frontend at `http://localhost:5174`, API health at `http://localhost:8001/health`, and the existing n8n instance at `http://localhost:5678`. Preserve the existing n8n Docker network and workflow. Its backend URL is `http://172.17.0.1:8001`; keep that address unless your existing Docker configuration specifies otherwise.

## Demo workflow

1. Start Ollama, the API, video worker, and frontend; leave the existing n8n Docker container running. Verify `/health` and the configured Ollama models.
2. In Podcast Studio, upload a supported document, choose duration and voice mode, then submit. Follow job status in the UI or `GET /jobs/{job_id}`.
3. If Activity marks a script `REVIEW_REQUIRED`, open **Review script**, edit and review the dialogue, then choose **Approve and resume audio**. Privacy-quarantined jobs cannot be approved through this route. Play or download the MP3 from the resulting podcast.
4. Select that podcast in Video Studio, choose a studio mode and any supported grade setting, then submit a separate video job.
5. Follow the video job status and play/download the resulting MP4 in the media library.

## Tests

Run project tests from the root inside `nix-shell`, for example:

```bash
python -m tests.test_environment_hosts
python -m tests.test_presentation_planner
python -m tests.test_motion_pose
python -m tests.test_projector
python -m tests.test_video_api_guard
python -m tests.test_intelligent_video
python -m tests.test_studio_modes
python -m tests.test_voice_audio_live
python -m pytest -q tests/test_fact_checker_stability.py tests/test_fact_checker_reliability.py tests/test_dual_model_verification.py tests/test_final_verifier.py
python -m pytest -q tests/test_human_review_resume.py tests/test_job_repository.py tests/test_podcast_persistence.py
cd frontend-v2 && npm run lint && npm run build
```

The live audio and renderer tests create files under `outputs/`. Tests named `*_live` may require live external services depending on their implementation; inspect their provider configuration and keep generation local unless remote use is explicitly approved.

## Known limitations

- Video rendering is computationally intensive. This checkout's verification session had no CUDA device available, so the video and Kokoro runs completed on CPU; GPU speed and VRAM use were not verified in that session.
- The project has separate Python environments for main, MuseTalk, and video work. MuseTalk is not the regular video worker path; current studio rendering uses the intelligent renderer.
- The n8n management API requires a configured API key. The webhook is a separate POST route and must be reachable from n8n at the backend URL above.
- The current validation session could not exercise a full browser-to-backend submission because backend, Ollama, and n8n were not reachable here. Check the existing local services before a live demo.
- English is the only supported generation language. Rendering styles and animation quality depend on the bundled assets and available hardware.
# PodcastCraft-AI
