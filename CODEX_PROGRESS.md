# PodcastCraft AI — Codex progress

Updated: 2026-12-17 (guarded MuseTalk pipeline; preview inference pending)

## Resume point

The previous checkpoint is `PROJECT_STATUS.md`; `CODEX_PROGRESS.md` did not exist in the project or the active chat folder. Existing completed audio/video/frontend work is preserved. Continue from the first incomplete stability task below.

## Protected project state

Do not change the NixOS setup, Python environments, ports, Docker/n8n setup, Ollama Vulkan or NVIDIA configuration, models, timeouts, JSON schema workaround, Pydantic validation, Kokoro offline/GPU settings, frontend design, database/media, assets, or privacy/security controls unless a targeted proven defect requires it.

Current `.env` values confirmed without reading secrets:

- `LLM_PROVIDER=ollama`
- `LLM_MODEL=qwen2.5:3b`
- `VERIFICATION_MODEL=llama3.2:3b`
- `EMBEDDING_MODEL=nomic-embed-text`
- `FACT_CHECK_WORKERS=1`

## Completed before this resume

- Existing tests recorded in `PROJECT_STATUS.md`: document format/privacy checks; audio modes; intelligent renderer; four video studio modes; DB/persistence; frontend lint/build.
- Existing planner, projector, animation, host, video worker, media, and studio integration left intact.
- Local provider selection already set to Ollama. Do not edit `.env`.

## Active task: P0 workflow reliability and playback

Status: Targeted code changes implemented and regression checked. Actual model judgement and browser autoplay remain unverified until tested on the NixOS host.

Regression: `pytest -q tests/test_fact_checker_stability.py tests/test_fact_checker_reliability.py tests/test_dual_model_verification.py tests/test_final_verifier.py` → 21 passed, 5 skipped. Skipped cases require the configured live Ollama model. The initial failures came from stale test fixtures using an older response schema and unavailable Ollama; fixtures were updated to the current Pydantic `corrections` contract. No model behavior is claimed verified here.

Next actions:

1. On the NixOS host, verify Ollama models and Vulkan/GTX 1650 availability.
2. Run one browser-submitted document job through the existing n8n Docker workflow, complete Activity human review if required, verify MP3 playback/download, generate video, and verify MP4 playback/download.
3. Record that actual run here and in `PROJECT_STATUS.md`; do not claim end-to-end completion until it passes.

## Current external blockers

- `http://localhost:11434` is not reachable from this execution environment; live Ollama verification cannot be run here.
- Current working directory is the Codex chat folder. Project source is `/home/tejashwini/Documents/podcastcraft-ai`.
- The project has no usable Git metadata. Before each source modification, create a timestamped backup of that file. Preserve all unrelated files and generated records.

## Per-task checkpoint log

| Task | Status | Files changed | Tests/results | Next action |
|---|---|---|---|---|
| Resume and locate checkpoint | Done | `CODEX_PROGRESS.md` (new) | No prior file found; read existing `PROJECT_STATUS.md` and inspected current targeted code | Fix fact-check reliability |
| Human review resume | Done | `backend/main.py`, `backend/schemas.py`, `repositories/job_repository.py`, `services/script_approval_service.py`, `services/podcast_persistence_service.py`, `frontend-v2/src/pages/Activity.jsx`, `frontend-v2/src/services/api.js`, `tests/test_human_review_resume.py`; timestamped backups in `backups/20261216T150450Z_codex_human_review/` and `backups/20261216T150957Z_codex_checkpoint/` | `pytest -q tests/test_human_review_resume.py tests/test_job_repository.py tests/test_podcast_persistence.py`: 11 passed; new tests cover atomic approval, privacy block, hash-bound human approval, restart recovery, and completing the job through the mocked supervisor path. `npm run lint`: exit 0 with pre-existing warnings; `npm run build`: passed | Fact-check reliability |
| Fact-check reliability | Implemented, local model pending | `agents/fact_checker.py`, `tests/test_fact_checker_stability.py`; updated stale contracts in `tests/test_dual_model_verification.py`, `tests/test_fact_checker_reliability.py`; live Ollama test now skips when model unavailable. Backups: `backups/20261216T151035Z_codex_fact_checker/`, `backups/20261216T151216Z_codex_fact_tests/`, `backups/20261216T151307Z_codex_live_fact_test/` | `pytest -q tests/test_fact_checker_stability.py tests/test_fact_checker_reliability.py tests/test_dual_model_verification.py tests/test_final_verifier.py`: 21 passed, 5 skipped (local Ollama unavailable). Correction-state loop guard stops repeated corrections and identical verifier objections without approving. | Re-run audio/video and check services |
| Supervisor/worker regressions | Done | `tests/test_supervisor_reliability.py`, `tests/test_background_worker.py`; backup `backups/20261216T151448Z_codex_worker_regression_tests/` | `pytest -q tests/test_supervisor_reliability.py tests/test_background_worker.py tests/test_voice_fact_checker.py tests/test_human_review_resume.py tests/test_job_repository.py tests/test_podcast_persistence.py`: 33 passed | Final service and end-to-end checks |
| Human approval actual audio persistence | Done | `agents/supervisor.py` (human-review retry uses existing VoiceAgent overwrite support); expanded `tests/test_human_review_resume.py`; test backup `backups/20261216T152017Z_codex_audio_resume_tests/`; source backup `backups/20261216T152004Z_codex_review_retry/` | Real API-handler → human approval → Kokoro CPU MP3 → worker persistence test passed. Verified podcast completion, downloadable audio metadata, audio BLOB size/integrity, and `HUMAN_REVIEW` script hash. | Host full workflow |
| Documentation refresh | Done | `README.md`, `PROJECT_STATUS.md`, `CODEX_PROGRESS.md`; backups in `backups/20261216T151800Z_codex_docs/` and `backups/20261216T151553Z_codex_checkpoint/` | Commands and model settings aligned with the existing NixOS, Ollama/Vulkan, and n8n Docker setup. | Host end-to-end run |

## Latest combined regression

`pytest -q tests/test_fact_checker_stability.py tests/test_fact_checker_reliability.py tests/test_dual_model_verification.py tests/test_final_verifier.py tests/test_supervisor_reliability.py tests/test_background_worker.py tests/test_voice_fact_checker.py tests/test_human_review_resume.py tests/test_job_repository.py tests/test_podcast_persistence.py` → **55 passed, 5 skipped** in 11.18s. Skips are live verifier cases requiring Ollama. Frontend lint/build both pass; lint retains existing warnings. Prior checkpoint's MP3 voice modes and four renderer modes remain passed; this resume did not modify renderer code.

End-to-end status: **not verified**. Local Ollama/backend/n8n were unreachable in this execution environment; the NixOS host must complete the final browser and Docker workflow test.

## Automatic generation and playback workflow — 2026-12-16

Implemented targeted updates without changing `.env`, NixOS/nix-shell, model selection, Docker/networking, database/media, Kokoro configuration, privacy controls, or video rendering:

- Fact checker emits actual `SCRIPT_CORRECTION` progress when it applies a correction, while retaining the existing independent verification, citations, and repeated-correction guard.
- Worker now forwards the supervisor's real stage events into persisted job progress.
- Processing page maps backend stages to readable labels and provides a job-specific `Review and Continue` link when a reviewable script exists. Privacy-quarantined jobs do not expose the approval link.
- Activity opens the requested review job, retains script editing and explicit approval, and routes approved audio generation to its specific Audio Studio item.
- A completed processing job routes once to its generated audio using `?autoplay=1`. Audio Studio only attempts autoplay for that explicit request, removes the request after the attempt, and presents a prominent one-click Play Podcast fallback if browser policy blocks playback. Existing playback/download/video options remain in the Audio Studio.
- Added regressions for correction-stage reporting, persisted worker progress, and the supervisor's actual pipeline stage sequence.

Final review found and fixed a resume-flow timing defect: approval previously navigated straight to Audio Studio while the resumed worker could still be generating audio. Approval now returns to `/processing/<job-id>`; the existing completion poll then opens the matching Audio Studio item with the one-time autoplay request. `Activity.jsx` was backed up first in `backups/20261216T160834Z_review_resume_navigation/`. After this change, the human-review resume regression is **5 passed**, frontend lint exits 0, and the production build passes. The broader combined regression above remains **57 passed, 5 skipped** and includes the review-resume tests from before the navigation-only frontend adjustment.

Backups for the source and test edits are in `backups/20261216T160057Z_automatic_playback/` and `backups/20261216T160834Z_review_resume_navigation/`; the progress log was backed up before the latest update in `backups/20261216T160906Z_workflow_checkpoint/`.

Verification:

- Focused Python regression suite: **57 passed, 5 skipped**. Skips are live Ollama-dependent checks. The human-review resume test generated and persisted a real Kokoro MP3.
- `npm run lint`: exit 0; reports existing warnings (unused legacy components and effect-state warnings).
- `npm run build`: passed.
- Local live check: Ollama at `127.0.0.1:11434` and API at `127.0.0.1:8000` refused connections; no Docker Compose file is present in the project root. Therefore a browser-submitted n8n job and actual browser autoplay could not be exercised here. End-to-end status remains **not verified**.

NixOS host verification after starting the existing services:

1. In a terminal: `cd /home/tejashwini/Documents/podcastcraft-ai && nix-shell`.
2. In separate terminals opened from the project root inside that shell, use the README's existing commands: `ollama serve`; `.venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8001`; `.venv/bin/python -m workers.video_worker`; and `cd frontend-v2 && npm run dev -- --host 0.0.0.0 --port 5174`. Leave the existing n8n Docker container running; do not start a second instance or change its network.
3. Confirm `ollama list` includes `qwen2.5:3b`, `llama3.2:3b`, and `nomic-embed-text`, then open `http://localhost:5174`.
4. Upload a document. Verify an automatically cleared job reaches its matching Audio Studio page and plays (or presents the one-click fallback). Also verify a REVIEW_REQUIRED job opens the correct Activity review, edit and approve it, confirm processing continues to completion, then verify MP3 playback/download and the existing video generation/playback/download action. Record job IDs and outcomes here before describing the project as end-to-end complete.

The latest progress-log backup is `backups/20261216T160937Z_host_commands_checkpoint/CODEX_PROGRESS.md`.

## HTTP 503 review approval — 2026-12-16

Confirmed the exact failure from `logs/audit.jsonl` for job
`3dc30ac7-2027-417f-8a81-7240f9720a1c`: Kokoro audio synthesis completed, then
`ScriptApprovalService.record_decision()` raised `sqlite3.IntegrityError:
FOREIGN KEY constraint failed`. Read-only SQLite inspection confirmed that the
job's result references document `7eefd22c-60c0-493a-8943-1c79342457cc`, but
that document row is missing. The original uploaded PDF still exists. The 503
was therefore caused by missing document metadata, not the request body, hash,
voice generation, GPU, FFmpeg, or timeout.

Implemented with timestamped pre-edit backups in
`backups/20261216T165236Z_codex_503_fk_fix/`:

- Job creation now inserts its document metadata in the same SQLite transaction
  as the job. The background worker passes the job ID as the supervisor's
  document ID, keeping job, approval, and future podcast identity aligned.
- The review endpoint restores a missing legacy document row from that job's
  existing uploaded source before approval; it rejects recovery if the source
  is unavailable. It persists the explicitly approved script hash before audio
  generation, allowing the same approved draft to be retried after a generation
  failure.
- The approval regression reproduces the missing-document FK condition and
  confirms recovery, approval, and job completion. Worker test fixtures now
  assert stable document ID propagation.

Verification: targeted approval/persistence tests **12 passed**; repository
script **all checks passed**; background worker script **all checks passed**;
frontend lint exited 0 with existing warnings; production build passed. The
review test generated and persisted a real Kokoro MP3. A separate combined run
including `tests/test_job_recovery.py` could not collect because that existing
test imports a removed `JobInterrupted` symbol from `backend.schemas`; it was
not used for the passing worker verification. Live frontend/backend service
verification and retry of the real job remain pending. No records in the live
database were changed during diagnosis.

Retry steps for the existing reviewed job after restarting the backend with
this code: open Activity, refresh the affected review, confirm the reviewed
draft is still present, then click **Approve and resume audio** once. The API
will recreate only the missing document metadata from the existing upload;
audio generation will overwrite only the matching job output using the
existing retry behavior. Follow the job's processing page to completion and
Audio Studio playback. If retry fails again, capture the latest backend log
trace before another attempt.

## Video quality investigation — 2026-12-16

Production path confirmed: Video Studio calls the animated-video API, which
queues `video_jobs`; `VideoWorker` calls `AnimatedVideoService.generate()`,
which builds the scene plan and calls `IntelligentVideoRenderer`. The
production renderer did not invoke `LipSyncService`, `MotionController`, or
speaker-track generation. It drew separate rectangular avatar cards and a
large projector panel, with amplitude/phoneme progress not driving those
professional portrait images.

Available local assets/models: `assets/studio/podcast_studio.webp` already
shows Alex and Sarah together at a desk with studio microphones and headphones.
MuseTalk 1.5 weights and `.venv-musetalk` are present; the environment reports
the GTX 1650. MuseTalk has cached model assets and a license allowing broad use,
with a note to confirm HDTF dataset rights for commercial use. Wav2Lip's bundled
checkpoint is marked noncommercial, so it is excluded. No model weights or
dependencies were downloaded.

Stage 1 complete: investigation and asset/model availability confirmed.
Implementation is in progress; full generation and visual quality are not yet
verified.

## Hardware stability and low resource mode — 2026-12-17

Applied targeted resource limits for the requested 16 GiB laptop profile.
A timestamped pre-edit snapshot is in `backups/20261217T061701Z_low_resource/`.

- Enabled `LOW_RESOURCE_MODE=true` in `.env`, with one concurrent job, one
  fact-check worker, 854x480 at 15 FPS, two FFmpeg threads, four CPU threads,
  one-frame batches, a 3.5 GiB available-memory floor, and MuseTalk disabled.
- Podcast and video workers now share cross-process file-lock slots. They
  check Linux `MemAvailable` before claiming queued work, leave jobs queued
  when memory is low or another slot is busy, and expose the wait reason in
  the job stage. Lock release runs Python GC and best-effort glibc heap trim.
- Renderer dimensions, frame rate, batch iteration, and FFmpeg thread count
  consume the settings. It already streamed frames individually; that remains
  bounded. The dual-host studio uses the existing integrated studio image;
  MuseTalk remains an explicit opt-in via `ENABLE_MUSETALK=true`.
- Preview MP4 database writes and HTTP delivery now stream in 1 MiB chunks
  instead of loading the full file into Python memory. Kokoro is released after
  audio generation and lazily reloaded for the next job, including Python GC
  and this process's CUDA cache cleanup.
- Ollama Vulkan, models, assets, DB/media, n8n, NixOS configuration, and security
  controls were not changed. Ollama unloading was not added because the app
  cannot safely detect unrelated clients using that daemon.

### Diagnostics and verification

At the read-only diagnostic snapshot: 13 GiB usable RAM, 5.8 GiB available,
zero swap, and no active project Python worker was visible. `nvidia-smi` could
not communicate with the NVIDIA driver from this execution environment;
Docker socket access was denied. Kernel logs available here showed the NVIDIA
driver loading and no OOM-kill or GPU Xid entries. These limits mean the
original freeze cause and GPU VRAM / generation peak usage are not confirmed.

`python -m py_compile` passed for the changed Python modules. Focused tests
`tests/test_resource_scheduler.py`, `tests/test_presentation_planner.py`, and
`tests/test_background_worker.py`: **9 passed**. Renderer test collection was
blocked because the current shell cannot load `libstdc++.so.6` required by
NumPy; no video or audio generation was run. CPU / GPU peak measurements during
generation remain unavailable. Lightweight 2D assets and topic visuals remain;
without MuseTalk, the integrated photographic host faces are static, which is
less expressive than 3D or neural talking-face animation.

NixOS startup, from the project root:

1. `nix-shell`
2. In one shell: `ollama serve` (or keep the existing Ollama daemon running).
3. In the project shell: `.venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port 8001`
4. In another project shell: `.venv/bin/python -m workers.video_worker`
5. Keep the existing n8n Docker service and frontend command from the prior
   host instructions running. Do not start a duplicate n8n container.

## Native 854x480 renderer and VRAM admission — 2026-12-17

A fresh pre-edit snapshot is in `backups/20261217T064031Z_native_480p_renderer/`.

- `StudioRenderService` now allocates its canvas at configured output dimensions
  and scales the existing 1280x720 drawing coordinates, fonts, host positions,
  avatars, projector placement, subtitles, and face boxes. Backgrounds are
  prepared once, held in bounded caches, and copied before frame drawing.
- The integrated podcast studio is prepared once per renderer/path and copied
  per frame. Static integrated scenes and non-animated projector scenes use
  bounded frame caches; solar-system projector scenes still render with time
  updates. Existing single/dual host and classroom assets remain in use.
- Frames reach FFmpeg at native size with no normal-path downscale. FFmpeg
  encoder and filter thread counts are set to two. Optional face stream output
  is scaled to the configured output face-box size. MuseTalk remains disabled
  by default.
- GPU-backed podcast admission now checks `nvidia-smi` free VRAM and requires
  1024 MiB; unavailable telemetry defers GPU-backed jobs with a clear reason.
  Video jobs only require VRAM telemetry when optional MuseTalk is enabled.
  Direct approved-voice and synchronous video API routes share the same
  cross-process slot as the background workers.

### Verification

Lightweight tests `tests/test_resource_scheduler.py` and
`tests/test_presentation_planner.py`: **11 passed**;
`tests/test_video_quality.py`: **4 passed**. The combined focused run was
**15 passed** in one process. Changed Python files pass `py_compile`.

The Nix shell could not start because this execution environment is denied
access to `/nix/var/nix/daemon-socket/socket`. With already-present Nix store
libraries and the existing venv, targeted still-frame tests ran without loading
TTS, Ollama, or MuseTalk. `tests/test_video_quality.py`: **4 passed**. Integrated
dual-host and single-host classroom frames both rendered at **854x480**.
Renderer-process peak RSS was **50.0 MiB** for the integrated frame and
**29.8 MiB** for the classroom frame. These single-frame smoke figures exclude
the production backend, audio, Ollama, Kokoro, MuseTalk, and other worker
processes. No five-second video or audio was generated. NVIDIA VRAM could not
be measured in this environment; the user-provided machine diagnostics report
4096 MiB total VRAM and 6.1 GiB available RAM before generation.

The integrated photographic hosts remain static with MuseTalk disabled. The
existing lightweight classroom character animation and audio-driven face
streams when MuseTalk is explicitly enabled remain available. Full production
visual timing and whole-job peak RAM/VRAM still require short host verification.

## Standalone safe five-second preview runner — 2026-12-17

Created `tests/test_safe_video_preview.py` as an explicitly invoked standalone
runner. It reads a completed, non-quarantined podcast's audio BLOB, script, and
timeline through SQLite read-only mode; streams the source BLOB to temporary
disk; selects a five-second window spanning the first speaker change when
available; trims audio to exactly 120,000 samples at 24 kHz; and clips/offsets
the matching timeline and dialogue. It builds local scenes and calls the
production `IntelligentVideoRenderer` directly. It does not create backend
jobs or start backend, frontend, Ollama, Kokoro, or video workers.

The runner acquires the existing cross-process resource slot with GPU checks,
forces 854x480/15 FPS/2-thread FFmpeg and disables MuseTalk only in its child
environment. A parent monitor samples `/proc` RAM and `nvidia-smi` VRAM during
the isolated render process group. If RAM drops below 3.5 GiB, VRAM below 1024
MiB, telemetry fails, or the bounded 120-second timeout expires, it stops only
the test-created process group and removes its incomplete preview. The output
is `outputs/safe_preview/preview.mp4`; an existing preview is never overwritten.
ffprobe checks 854x480, 15/1 FPS, exactly 75 decoded frames, an audio stream,
and a five-second container duration. The report distinguishes lightweight
cartoon host motion from static photographic hosts and reports projector use.

Syntax validation passed with `python -m py_compile`; `--help` was checked.
The preview generation command was not run. The user-provided pre-run reading
was 6.4 GiB RAM available and 3715 MiB VRAM free. No generation-time memory or
rendering-time measurements are available yet.

On the NixOS laptop, from the project root, run only when ready to generate the
short preview:

`nix-shell --run '.venv/bin/python tests/test_safe_video_preview.py --podcast-id 7eefd22c-60c0-493a-8943-1c79342457cc'`

## Guarded MuseTalk active-speaker pipeline — 2026-12-17

Source backups are in `backups/20261217T093552Z_musetalk_active_speaker_pipeline/`.
The existing 60-second runner `tests/test_safe_video_preview.py`, `.env`,
NixOS settings, assets, database, and the previously rendered
`outputs/safe_preview/talking_hosts_5s.mp4` were left unchanged.

### Local model investigation

- Selected the already-installed MuseTalk 1.5 path for a guarded trial. Its
  `.venv-musetalk` contains PyTorch `2.0.1+cu118`, torchvision `0.15.2+cu118`,
  diffusers `0.30.2`, transformers `4.39.2`, and accelerate `0.28.0`, matching
  the checked-in MuseTalk requirements. All required local UNet, VAE, Whisper,
  face parsing, and DWPose files are present; no files were downloaded.
- MuseTalk's local README reports FP16 testing on an RTX 3050 Ti laptop with
  4 GB VRAM and about five minutes for an eight-second video. That benchmark
  is not a GTX 1650 measurement. The UNet checkpoint is 3.40 GB on disk;
  FP16 parameter storage is roughly 1.6 GiB before VAE/Whisper, CUDA context,
  and activations. A practical peak around 2.5–4+ GiB VRAM is only an estimate;
  exact RAM/VRAM peak and speed on this machine remain unknown. The local
  MuseTalk README also asks users to confirm HDTF dataset rights for commercial
  use.
- The bundled Wav2Lip checkpoint is excluded: its local README restricts the
  weights to research/academic/personal use. No LivePortrait package or
  checkpoint was found.

### Implemented

- Removed the previous weak photographic mouth-patch warp. With MuseTalk off,
  the professional dual-host photo now stays unchanged instead of implying
  that speech animation succeeded.
- The opt-in production path prepares the two cropped host faces once and runs
  one sequential MuseTalk process for both hosts. It sends only the timeline's
  speech turns, with short audio context, at batch size 1; silent/listening
  intervals use the original static photo. The final studio composition,
  projector, source photo, and host identities remain in place.
- MuseTalk now requires CUDA; it cannot silently fall back to CPU. It runs
  offline against existing local weights, writes only to a per-run temporary
  result directory, and uses FFmpeg with at most two threads.
- Preflight requires at least 3.5 GiB system RAM and 3 GiB free VRAM before
  model loading. While loading/inferencing, RAM is monitored against 3.5 GiB
  and free VRAM against 1 GiB; telemetry failure or a limit breach stops only
  the model process group. The separate five-second runner also monitors the
  full child process tree and aborts on the same floors. It refuses overwrites
  and writes its result to
  `outputs/safe_preview/musetalk_talking_hosts_5s.mp4`.
- MuseTalk can animate mouth/jaw regions; it does not provide natural eye
  blinking, gaze, shoulder/breathing motion, or listener nods. Those remain
  static. The existing lightweight classroom artwork has rigged 2D movements,
  but using it would change the requested photographic studio appearance.
- `.env` remains `ENABLE_MUSETALK=false`; normal Video Studio jobs do not
  automatically load the heavy model. After the guarded preview is visually
  accepted, the video worker can be opted in for a session with
  `ENABLE_MUSETALK=true .venv/bin/python -m workers.video_worker` from the
  existing project shell, leaving `.env` unchanged.

### Validation and inference gate

Changed Python files pass `py_compile`; the guarded preview `--help` path works
without loading a model. Focused tests for 15 FPS speech-turn ranges, active
speaker clip extraction, speaker-specific clip matching, explicit opt-in,
RAM/VRAM abort guards, unchanged static fallback, scheduler, planner, and video
composition: **24 passed**. No neural inference or full-duration render was
run, so no lip-sync quality or model peak-memory result is claimed.

At this execution checkpoint, available RAM is 4.1 GiB and `nvidia-smi` cannot
communicate with the NVIDIA driver. That leaves only 0.6 GiB above the reserved
RAM floor, and VRAM telemetry is unavailable; starting inference here would
not meet the guard. The exact guarded five-second host command, to run only in
the NixOS shell when at least 3.5 GiB RAM and 3 GiB free VRAM are confirmed, is:

`nix-shell --run '.venv/bin/python tests/test_talking_host_preview.py --musetalk --podcast-id 7eefd22c-60c0-493a-8943-1c79342457cc'`

The runner samples memory throughout model loading/inference, aborts at the
3.5 GiB RAM / 1 GiB free-VRAM floors or after its 600-second limit, and saves
five comparison frames. Its pixel changes are diagnostic only; a person must
inspect Alex and Sarah's speech frames and listening frames before accepting
the visual result.

## Safe 60-second preview test — 2026-12-17

Updated only `tests/test_safe_video_preview.py` and this progress log; the
pre-edit copies are in `backups/20261217T071925Z_safe_preview_60s/`.

- The standalone test now trims 60 seconds (1,440,000 samples at 24 kHz) from
  the existing completed podcast and clips/offsets its matching script and
  animation timeline. It no longer pads audio; it rejects a source/timeline
  shorter than 60 seconds and also verifies the trimmed WAV duration before
  rendering.
- It still uses the production renderer at 854x480, 15 FPS, 2 FFmpeg threads,
  with MuseTalk disabled. ffprobe must confirm 900 decoded frames, both video
  frame-rate fields at 15/1, a 60-second video stream, an audio stream, and
  audio/video stream start and duration deltas no greater than 0.1 seconds.
- The 3.5 GiB RAM and 1024 MiB free-VRAM guards, read-only SQLite access,
  cross-process scheduler slot, no-overwrite behavior, and process monitoring
  remain in place. The isolated timeout stays at 120 seconds; production
  timeouts were not changed. If this timeout is reached, the test reports that
  approval is required before increasing it.
- Syntax validation and CLI help validation passed. The actual render was not
  run, as requested. No render-time or generation-memory measurements exist.

NixOS command, from the project root:

`nix-shell --run '.venv/bin/python tests/test_safe_video_preview.py --podcast-id 7eefd22c-60c0-493a-8943-1c79342457cc'`

## Lightweight integrated photographic host motion — 2026-12-17

Pre-edit backups for the renderer and progress log are in
`backups/20261217T074534Z_talking_host_animation/`. The existing 60-second
preview test was backed up for reference and left unchanged.

- Root cause: `IntelligentVideoRenderer` called `VisemeTrack.at()` but passed
  its result as `speech_level`; the integrated photo path ignored that argument
  and returned a cached static studio frame whenever MuseTalk face streams were
  empty. The renderer now passes waveform RMS and the separate phoneme viseme
  pose to `StudioRenderService`.
- The integrated studio keeps the existing photo, projector placement, and
  composition. For Alex or Sarah when they are the scheduled active speaker and
  audio is present, a small feathered patch transform changes only the
  calibrated mouth region. It uses local Kokoro viseme timing where available
  and audio RMS as fallback; silent/non-speaker frames continue to use the
  cached studio plate. No painted mouth or neural model is used. MuseTalk stays
  disabled unless separately enabled by existing configuration.
- This is a lightweight 2D photographic approximation, not realistic facial
  synthesis. The bundled photo already contains smiles, and this change does
  not yet animate eyes, eyebrows, head/shoulders, gaze, or listener reactions.
  It does not prove perceptual lip-sync; a human must review the manual short
  preview. More natural expressions require suitable per-host source poses or
  a compatible licensed model that fits the hardware budget.
- Added `tests/test_talking_host_preview.py`, a separate manually invoked
  five-second diagnostic. It reads the same completed podcast read-only,
  refuses source audio shorter than five seconds, trims a matching timeline,
  including any retained viseme rows, uses the production renderer, enforces
  854x480/15 FPS, two FFmpeg threads,
  the RAM/VRAM floors and scheduler slot, disables MuseTalk in its child,
  streams the render, and has a 120-second isolated timeout. It refuses to
  overwrite its MP4 or frame samples, uses ffprobe to require 75 frames and
  synchronized audio, and saves five frame samples plus mouth-region difference
  measurements. The prior 60-second preview script remains unmodified.

Validation: `py_compile` passed for both changed renderer modules and the new
runner. `python tests/test_talking_host_preview.py --help` passed without
starting services or models. No preview render was run, so animation visibility,
peak RAM/VRAM, frame metrics, and actual sync remain unverified. Backup path:
`backups/20261217T074534Z_talking_host_animation/`.

NixOS terminal command, from the project root (only run when ready to render):

`nix-shell --run '.venv/bin/python tests/test_talking_host_preview.py --podcast-id 7eefd22c-60c0-493a-8943-1c79342457cc'`

## Guarded Wav2Lip alternative (opt-in static-studio & moving-studio experimental demo) — 2026-12-17

Pre-edit backups:
- `backups/20261217T163500Z_wav2lip_lightweight_pipeline/`
- `backups/20261217T194500Z_live_podcast_demo_stage1/`

### Stage 1: Compatibility, asset, and resource inspection

- **Root cause of static video**: With `ENABLE_MUSETALK=false` (default for hardware safety), `services/animated_video_service.py` passes `studio_animation=None`, causing `StudioRenderService.render_integrated_studio()` to return `_static_integrated_frame` (the static `assets/studio/podcast_studio.webp` photo with only the wall projector updating).
- **Local Wav2Lip inspection**: `.venv-video` (`Python 3.11.15`, `torch 2.6.0+cu126` CUDA `True`, `cv2 4.11.0`, `librosa 0.10.2.post1`, `numpy 1.26.4`, `scipy 1.17.1`), `models/lip_sync/Wav2Lip/checkpoints/Wav2Lip-SD-GAN.pt` (`139.07 MiB` TorchScript `RecursiveScriptModule`, 36.3M float32 params), and `models/lip_sync/Wav2Lip/face_detection/detection/sfd/s3fd.pth` (`86 MiB`) load cleanly. License in `models/lip_sync/Wav2Lip/README.md` restricts use to research/academic/personal non-commercial demos.
- **CPU RSS & capacity estimate**: `.venv-video` + `torch` + `librosa` + `Wav2Lip-SD-GAN.pt` CPU load measured `695.1 MiB` RSS; estimated total additional peak during CUDA batch-1 inference + FFmpeg streaming is **~1.0–1.2 GiB host RAM** and **~450–800 MiB VRAM**. MuseTalk (`ENABLE_MUSETALK=false`) remains disabled and preserved.
- **`/home/tejashwini/Downloads/studio1.mp4` inspection**:
  - `3840x2160`, `25 FPS`, `522` frames, `20.88s`, `H.264`, no audio (SHA-256 `3e21de16...`, matches `assets/motions/shared_studio/reference.mp4`). Original file preserved untouched.
  - Created 854x480 @ 15 FPS working copy `outputs/live_podcast_demo/studio1_480p15.mp4` (`313` frames, `20.867s`, `H.264`).
  - Visual & S3FD inspection (`21/21` detections on sampled 1s keyframes; wall static diff mean `0.14`):
    - Two hosts on a locked tripod shot.
    - Right host (**Sarah**, 3/4 view): clear face, natural head motion, blinking, hand gestures. Hand passes near chin/glasses in `00.0s–06.0s` (`sarah_04.png`); `06.0s–20.8s` is unobstructed (`sarah_hand_zone` mean diff `0.90–2.26` vs `4.46–7.52`). Frame `163` (`10.87s`) provides an unobstructed low-opening resting mouth reference.
    - Left host (**Alex**, ~75°–80° near-profile): naturally listening with closed mouth, blinking, and subtle nods (`alex_08.png`, `alex_12.png`, `alex_16.png`).
    - Honest limitations: (1) `20.88s` source footage (`~14.8s` unobstructed for Sarah) requires multi-shot editing (`wide`, `alex_closeup`, `sarah_closeup`, listener reactions) for 60s without reverse playback; (2) Alex's near-profile angle is outside Wav2Lip's primary frontal training distribution and must be visually verified before claiming natural lip sync.
- **Podcast `7eefd22c-60c0-493a-8943-1c79342457cc` timeline**: Verified `COMPLETED`, non-quarantined, `96.35s` (`2,312,400` samples @ 24 kHz), `7` dialogue turns (`Alex` & `Sarah`, `0.40s` pauses). `[0.00s -> 60.00s]` contains `6` complete/closing conversational turns (3 Alex, 3 Sarah).
- **Live resource telemetry**: `NVIDIA GTX 1650` `3715 MiB` free / `4096 MiB` total VRAM; `Swap: 0 B`; Ollama idle; Docker `n8n` (`461 MiB`) and `portainer` (`19 MiB`) running; system `MemAvailable` measured **`2.6–2.9 GiB`** (`2.8 GiB` at Stage 2 check) because desktop `WebKitWebProces` (~2.6 GiB) and `brave` (~3.2 GiB) occupy ~5.8 GiB.

### Implemented

- Opt-in static-studio Wav2Lip path (`ENABLE_WAV2LIP=false` by default in `backend/config.py`): `services/wav2lip_service.py`, `services/wav2lip_studio_service.py`, `services/wav2lip_worker.py`, `services/animated_video_service.py`, `services/intelligent_video_renderer.py`, `workers/video_worker.py`, `tests/test_wav2lip_preview.py`, `tests/test_wav2lip_safe_pipeline.py`. Production defaults, `.env`, frontend, DB, Docker, Ollama, and `test_safe_video_preview.py` are unchanged.
- Separate experimental moving-studio pipeline (`studio1.mp4` + `Wav2Lip-SD-GAN.pt` + active-speaker-only & listener-silence synthesis + FFmpeg rawvideo streaming at `854x480` @ `15 FPS`, batch size `1`, `<=2` FFmpeg threads, `<=4` CPU threads, `>=3.5 GiB` RAM floor, `>=1536 MiB` preflight / `>=1024 MiB` runtime VRAM floor):
  - `services/live_podcast_demo_service.py`
  - `services/live_demo_wav2lip_worker.py`
  - `tests/test_live_demo_2s.py` (Stage 2)
  - `tests/test_live_demo_5s.py` (Stage 3)
  - `tests/test_live_demo_60s.py` (Stage 4 & 5 -> `outputs/live_podcast_demo/podcast_demo_60s.mp4`)
  - `tests/test_live_podcast_demo_unit.py`

### Validation and stage status

- Syntax & CLI help: `py_compile` passed in `.venv` and `.venv-video`; `--help` passed for `services/wav2lip_worker.py`, `services/live_demo_wav2lip_worker.py`, `tests/test_wav2lip_preview.py`, `tests/test_live_demo_2s.py`, `tests/test_live_demo_5s.py`, and `tests/test_live_demo_60s.py`.
- 4K-to-480p FFmpeg streaming cropper (`prepare_shot_clips`) verified on `studio1.mp4`: `alex_closeup` (33 frames), `wide` (23 frames), `sarah_closeup` (19 frames) at `854x480`, `15/1 FPS`.
- Lightweight tests: `tests/test_live_podcast_demo_unit.py`, `tests/test_wav2lip_safe_pipeline.py`, `tests/test_musetalk_safe_pipeline.py`, `tests/test_resource_scheduler.py`, `tests/test_presentation_planner.py`, `tests/test_video_quality.py`, `tests/test_motion_pose.py` -> **41 passed**; `tests/test_video_api_guard.py` -> **all checks passed**.
- **Stage 2 execution (`tests/test_live_demo_2s.py`)**: Refused safely at preflight with `Waiting for memory: 2.8 GiB available; 3.5 GiB required.` (`0 B` swap). Stages 2–5 neural rendering were therefore **not forced** and remain unexecuted until >= `3.5 GiB` system RAM is available.
- **Offline lightweight fallback verified**: Existing 2D rigged character animation (`services/character_animation_service.py`, `services/character_pose_service.py`, `assets/characters/kids/`, Kokoro `VisemeTrack`) uses zero VRAM and ~30–50 MiB RSS (`tests/test_motion_pose.py` passed).

NixOS terminal commands once `free -h` reports >= `3.5 GiB` available RAM:

```bash
# Stage 2 (2s diagnostic)
nix-shell --run '.venv/bin/python tests/test_live_demo_2s.py'
# Stage 3 (5s talking-host preview, after inspecting diagnostic_2s_frames)
nix-shell --run '.venv/bin/python tests/test_live_demo_5s.py'
# Stage 4 & 5 (60s demo + FFprobe + xdg-open, after inspecting preview_5s_frames)
nix-shell --run '.venv/bin/python tests/test_live_demo_60s.py --open'
```

## Runtime startup & idle lock fix — 2026-12-22

- Pre-edit backup: `backups/20261222T131100Z_video_worker_lock_fix/video_worker.py`.
- Fixed `workers/video_worker.py` (`VideoWorker.run`) so idle `time.sleep(2)` runs outside `with lease:` after `claim_job()` returns `None`. Previously, sleeping inside `with lease:` held `data/resource_operation_slots/slot-0.lock` continuously while idle, causing `PodcastWorker` to defer every 2 seconds with `"Waiting for another resource-intensive operation to finish."`.
- Verified `python -m py_compile workers/video_worker.py` and `pytest -q tests/test_resource_scheduler.py` -> **4 passed**.
- Started backend (`uvicorn backend.main:app --host 0.0.0.0 --port 8001`), `workers.video_worker`, and `frontend-v2` (`vite --host 0.0.0.0 --port 5174`) alongside the running `ollama` daemon (`:11434`) and `n8n` Docker container (`127.0.0.1:5678`). Browser UI verification via `chrome_devtools` could not connect because `/home/tejashwini/.config/google-chrome/DevToolsActivePort` was not present.

## Five-second live-demo lip-sync diagnosis & fix — 2026-12-22

Pre-edit backup (including baseline `preview_5s.mp4` and `preview_5s_frames/` archived to scratch for comparison):
- `backups/20261222T133500Z_lipsync_fix/`

### Exact diagnosis of inaccurate mouth movements

1. **+100 ms early mel-to-frame shift (`_mel_chunk_for_frame`)**: Selecting mel columns starting at `int(frame_index * 80.0 / fps)` sampled `[t, t+200ms]` instead of centering `[t-100ms, t+100ms]` around frame midpoint `(frame_index + 0.5) / fps`, making visible mouth openings lead audio and miss quiet dips/peaks.
2. **Upper-face blur from oversized mask (`_lower_face_mask`)**: `top_guard = 0.42`, `ramp_end = 0.52` blended blurry `96x96` Wav2Lip output over Sarah's nose tip, nostrils, and lower glasses rim.
3. **Cross-timestamp reference pose mismatch & tiny wide-shot speaking**: Fixed `sarah_ref_{shot_type}.png` from `t=10.867s` caused double-lip ghosting across frames with different head tilt, and the previous `5s` shot plan (`split1=33`, `split2=55`) placed Sarah's speech onset (`"Machine learning..."`) inside a `44x67 px` wide shot instead of a `114x166 px` close-up.
4. **Low Kokoro amplitude & silence-tail jaw pop**: Podcast `7eefd22c` 16 kHz audio peaked at `0.325` (`-9.8 dB`), and Alex's trailing `frames 16..23` (`RMS = 0.000`) remained labeled `"Alex"` in `timeline["segments"][0]`, pursing his `80°` profile before snapping back at frame `24`. (Also verified exact `0.0 ms` FFmpeg `-ss 8.975000` sample alignment against `2,312,400` timeline samples.)
5. **Source footage limitations (`studio1.mp4` / `assets/motions/shared_studio/reference.mp4`)**:
   - **Alex**: sits at `~75°–80°` extreme side profile facing right and never speaks in source footage, outside Wav2Lip-SD-GAN's frontal training distribution (frontal `assets/motions/alex/speaking.mp4` renders clean lips, whereas `studio1` leaves slight side-profile lip/jaw protrusion on loud open vowels).
   - **Sarah**: sits at `~45°` with glasses and unrelated pre-existing speech throughout `0–20.8s` (hand crosses face in `0–6s`, resting naturally in `10.53–11.53s`). Alternate repo clips are also unsuitable for two-host replacement (`assets/motions/sarah/speaking.mp4` is mic-occluded across chin/mouth; `reference_old.mp4` is `~85°` profile).

### Changes applied

- `services/live_podcast_demo_service.py`:
  - Added `resolve_source_video()` falling back to identical checked-in `assets/motions/shared_studio/reference.mp4` only when `DEFAULT_SOURCE_VIDEO` (`/home/tejashwini/Downloads/studio1.mp4`) is absent.
  - Updated `build_shot_plan()` for `duration_seconds == 5` to align `wide` (`source_start=10.6s`, frames `18..30` on `7eefd22c`) to the speaker-switch pause and place Sarah's active speaking turn (`frames 30..75`) completely in `sarah_closeup` (`114x166 px`).
  - Disabled cross-pose `sarah_refs` extraction (`return prepared, {}`) so frames use their own pose-consistent upper face without double-lip ghosting.
- `services/live_demo_wav2lip_worker.py`:
  - Centered `_mel_chunk_for_frame()` on `(frame_index + 0.5) * 80.0 / fps - (mel_step_size // 2)` with clean edge left/right padding.
  - Raised `_lower_face_mask()` upper-face protection (`top_guard=0.54`, `ramp_end=0.62`, `cy=0.74`, `ax=0.35`, `ay=0.21`) to keep nose, nostrils, and glasses crisp.
  - Added bounded per-speaker peak normalization (`gain = min(2.5, 0.85 / peak)`) + `1e-6` Gaussian noise floor, `_frame_audio_rms()` silent-tail detection, and `alpha_scale` tapering to `0.0` for Alex when `RMS < 0.002..0.010`.
- `tests/test_live_podcast_demo_unit.py`: Added tests for centered negative-index mel padding, `top_guard` upper-face mask protection, `_frame_audio_rms()`, two-host 5s shot alignment, and default source resolution.

### Validation, measurements & comparison

- **Compile & unit suite** (`nix-shell --run '.venv/bin/python -m py_compile ... && .venv-video/bin/python -m py_compile ... && .venv/bin/pytest -q tests/test_live_podcast_demo_unit.py tests/test_video_api_guard.py tests/test_wav2lip_safe_pipeline.py tests/test_resource_scheduler.py tests/test_video_quality.py'`): **23 passed** in `1.13s`.
- **5-second diagnostic render** (`nix-shell --run '.venv/bin/python tests/test_live_demo_5s.py --overwrite'`, 60s demo intentionally NOT run):
  - **Output**: `outputs/live_podcast_demo/preview_5s.mp4` (`666,962` bytes, `854x480`, `h264`, `aac`, `15/1 FPS`, `75` frames, `5.0s` video/audio, `0.0s` A/V delta) + `outputs/live_podcast_demo/preview_5s_frames/` + `outputs/live_podcast_demo/comparison_before_after_5s.png`.
  - **Render time**: `66.606s`.
  - **Peak RAM**: `minimum_ram_gib = 5.831 GiB` (started at `6.601 GiB`, `0 B` swap), `peak_group_rss_mib = 1287.4 MiB`, `worker_peak_rss_mib = 1170.7 MiB`.
  - **Peak VRAM**: `peak_gpu_used_mib = 750 MiB / 4096 MiB` (`peak_cuda_allocated_mib = 169.3 MiB`, preflight free `3606 MiB`).
  - **Visual inspection (all 75 frames + audio at 15 FPS & before/after zoomed comparisons)**:
    - **Improved**: Sarah's onset & entire speaking turn (`f30..f74`) now appear in crisp `114x166 px` close-up with sharp glasses, nostrils, natural eye blinks (`00:04.267–00:04.400`), clean silence closure before audio starts (`f30..f32`), crisp mouth openings on `"Machine learning is a subset of AI that allows"` (`f36, f61, f72`), and no nose/glasses blur (`comparison_before_after_5s.png`). Wide pause (`f18..f29`) shows calm resting mouths with zero teeth ghosting, and Alex's silent tail (`f16..f17`) preserves his sharp resting mouth with zero jaw snap.
    - **Remaining limitations**: (1) Alex's `~75°–80°` side profile in `studio1.mp4` still causes mild lower-lip protrusion/blur on wide vowels (`f0, f7`), requiring better source footage rather than post-processing; (2) Sarah's unrelated pre-existing facial jaw motion under `studio1.mp4` (`~45°` yaw) slightly limits lip-shape dynamic range compared to frontal resting plates; (3) Wait for 60s shot-boundary tuning / user approval before re-testing `tests/test_live_demo_60s.py`.

### Replacement studio footage requirements (for clean production Wav2Lip sync)

1. **Camera angle**: Frontal to slight 3/4 view (`<= 25°–30°` yaw, similar to `assets/motions/alex/speaking.mp4`) for both hosts; avoid `75°–80°` profiles.
2. **Baseline mouth state**: Prefer closed/resting listening or soft subtle facial plates without unrelated fast talking; keep clean silence segments per host.
3. **Zero occlusions**: Keep microphones, hands, mugs, and laptops strictly below the chin / outside face bounding boxes (`>= 96x96 px` close-up face scale, `>= 64x64 px` wide).
4. **Duration**: `>= 25–35s` clean unobstructed plates per host angle (plus wide reaction shots) so 60s cuts avoid repetition and keep natural conversational motion.

NixOS command to reproduce the verified 5-second diagnostic:

```bash
nix-shell --run '.venv/bin/python tests/test_live_demo_5s.py --overwrite'
```
