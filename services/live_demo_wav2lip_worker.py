"""Standalone `.venv-video` worker for moving-studio Wav2Lip podcast demos.

Phase 1 (CPU, 0 VRAM):
- Decodes trimmed podcast audio once as 16 kHz mono float32.
- Runs S3FD sparsely (every 5 frames + endpoints) on each 854x480 shot clip,
  linearly interpolates and smooths (T=5) per-frame face bounding boxes.
- Releases SFDDetector and trims heap BEFORE loading Wav2Lip weights.

Phase 2 (CUDA, batch size 1):
- Loads `Wav2Lip-SD-GAN.pt` onto CUDA.
- Builds speaker-isolated 16 kHz mel spectrograms for Alex and Sarah plus a
  silent mel chunk for listener resting-mouth synthesis.
- Streams frames sequentially through shots directly to a single FFmpeg pipe
  (never buffers full video frames in RAM).
- Animates ONLY the active speaker; handles listening hosts so they never
  appear to speak simultaneously.
"""
import argparse
import ctypes
import gc
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile


def _trim_heap():
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


def _configure_threads():
    for var in (
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
    ):
        os.environ[var] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "max_split_size_mb:64")


def _decode_audio_16k(ffmpeg, audio_path, expected_samples_16k, ffmpeg_threads):
    import numpy as np

    result = subprocess.run(
        [
            str(ffmpeg),
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-threads",
            str(ffmpeg_threads),
            "-i",
            str(audio_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "f32le",
            "pipe:1",
        ],
        capture_output=True,
        timeout=60,
        check=True,
    )
    wav = np.frombuffer(result.stdout, dtype="<f4").copy()
    if wav.size == 0:
        raise ValueError("Decoded 16 kHz audio is empty.")
    if abs(int(wav.size) - int(expected_samples_16k)) > 8000:
        raise ValueError("16 kHz audio duration does not align with timeline.")
    if wav.size < expected_samples_16k:
        wav = np.pad(wav, (0, expected_samples_16k - wav.size))
    return wav


def _detect_host_in_frame(detector, frame_rgb, shot_type, host):
    h, w = frame_rgb.shape[:2]
    if shot_type == "wide":
        split = w // 2
        if host == "Alex":
            x_off, sub = 0, frame_rgb[:, :split]
        else:
            x_off, sub = split, frame_rgb[:, split:]
    else:
        x_off, sub = 0, frame_rgb

    boxes = detector.detect_from_image(sub)
    if not boxes:
        return None
    best = max(boxes, key=lambda b: float(b[-1]))
    x1, y1, x2, y2 = (float(best[0]) + x_off, float(best[1]), float(best[2]) + x_off, float(best[3]))
    return [x1, y1, x2, y2]


def _smooth_boxes(boxes, window=5):
    import numpy as np

    arr = np.asarray(boxes, dtype=np.float32)
    out = np.empty_like(arr)
    half = window // 2
    n = len(arr)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out[i] = arr[lo:hi].mean(axis=0)
    return out


def _track_shot_faces(detector, shot, stride=5):
    """Run sparse S3FD detection on a single shot clip and interpolate smoothly."""
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(shot["clip_path"])
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open shot clip: {shot['clip_path']}")

    shot_frames = int(shot["frame_count"])
    visible_hosts = shot["visible_hosts"]
    shot_type = shot["shot_type"]
    samples = {host: {} for host in visible_hosts}
    width = None
    height = None

    try:
        idx = 0
        while idx < shot_frames:
            ok, bgr = cap.read()
            if not ok:
                break
            if width is None:
                height, width = bgr.shape[:2]
            if idx % stride == 0 or idx == shot_frames - 1:
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                for host in visible_hosts:
                    box = _detect_host_in_frame(detector, rgb, shot_type, host)
                    if box is not None:
                        samples[host][idx] = box
            idx += 1
    finally:
        cap.release()

    if idx != shot_frames:
        raise RuntimeError(
            f"Shot clip {shot['clip_path']} had {idx} frames instead of {shot_frames}."
        )

    pad_bottom = 6 if shot_type == "wide" else 10
    pad_side = 2 if shot_type == "wide" else 4
    tracks = {}
    for host in visible_hosts:
        keyframes = sorted(samples[host].items())
        if not keyframes:
            raise RuntimeError(
                f"S3FD detected 0 faces for {host} in {shot['shot_type']}."
            )
        xs = np.array([k for k, _ in keyframes], dtype=np.float32)
        vals = np.array([v for _, v in keyframes], dtype=np.float32)
        all_t = np.arange(shot_frames, dtype=np.float32)
        interp = np.stack(
            [np.interp(all_t, xs, vals[:, col]) for col in range(4)], axis=1
        )
        smooth = _smooth_boxes(interp, window=5)
        padded = []
        for x1, y1, x2, y2 in smooth:
            px1 = max(0, int(round(x1)) - pad_side)
            py1 = max(0, int(round(y1)))
            px2 = min(width, int(round(x2)) + pad_side)
            py2 = min(height, int(round(y2)) + pad_bottom)
            if px2 - px1 < 16 or py2 - py1 < 16:
                raise RuntimeError(f"Face ROI too small for {host}.")
            padded.append((px1, py1, px2, py2))
        tracks[host] = padded
    return tracks


def _lower_face_mask(roi_w, roi_h):
    """Feathered lower-face alpha mask protecting nose tip, eyes, and glasses."""
    import cv2
    import numpy as np

    mask = np.zeros((roi_h, roi_w), dtype=np.float32)
    cx = roi_w * 0.5
    cy = roi_h * 0.74
    ax = max(4, int(round(roi_w * 0.35)))
    ay = max(4, int(round(roi_h * 0.21)))
    cv2.ellipse(
        mask,
        (int(round(cx)), int(round(cy))),
        (ax, ay),
        0,
        0,
        360,
        1.0,
        -1,
    )
    ksize = max(7, (min(roi_w, roi_h) // 9) | 1)
    mask = cv2.GaussianBlur(mask, (ksize, ksize), 0)

    top_guard = int(round(roi_h * 0.54))
    ramp_end = min(roi_h, int(round(roi_h * 0.62)))
    if top_guard > 0:
        mask[:top_guard, :] = 0.0
    if ramp_end > top_guard:
        ramp = np.linspace(0.0, 1.0, ramp_end - top_guard, dtype=np.float32)[:, None]
        mask[top_guard:ramp_end, :] *= ramp

    peak = float(mask.max())
    if peak > 0:
        mask /= peak
    return np.clip(mask, 0.0, 1.0)[:, :, None]


def _mel_chunk_for_frame(mel, frame_index, fps, mel_step_size=16):
    """Extract a 16-frame mel window centered on each video frame midpoint."""
    import numpy as np

    center_col = int(round((frame_index + 0.5) * (80.0 / float(fps))))
    mel_idx = center_col - (mel_step_size // 2)
    left_pad = max(0, -mel_idx)
    start = max(0, mel_idx)
    end = max(start, mel_idx + mel_step_size)
    right_pad = max(0, end - mel.shape[1])
    window = mel[:, start : min(end, mel.shape[1])]
    if window.shape[1] == 0:
        col = 0 if mel_idx < 0 else max(0, mel.shape[1] - 1)
        return np.repeat(mel[:, col : col + 1], mel_step_size, axis=1)
    if left_pad or right_pad:
        window = np.pad(window, ((0, 0), (left_pad, right_pad)), mode="edge")
    return window[:, :mel_step_size]


def _frame_audio_rms(wav_16k, frame_count, fps, half_window_seconds=0.067):
    """Compute centered per-frame RMS amplitude on a 16 kHz speaker track."""
    import numpy as np

    half_samples = max(1, int(round(half_window_seconds * 16000)))
    total = len(wav_16k)
    rms_values = []
    for idx in range(frame_count):
        center = int(round((idx + 0.5) * 16000.0 / float(fps)))
        lo = max(0, center - half_samples)
        hi = min(total, center + half_samples)
        if hi <= lo:
            rms_values.append(0.0)
        else:
            rms_values.append(float(np.sqrt(np.mean(np.square(wav_16k[lo:hi])))))
    return rms_values


def _active_speaker_schedule(timeline, frame_count, fps):
    """Map each frame index to 'Alex', 'Sarah', or None (pause)."""
    ranges = []
    for seg in timeline.get("segments") or []:
        ranges.append(
            (
                seg["speaker"],
                int(seg["start_sample"]) / 24000.0,
                int(seg["end_sample"]) / 24000.0,
            )
        )
    schedule = []
    for idx in range(frame_count):
        t = idx / float(fps)
        speaker = next((spk for spk, s, e in ranges if s <= t < e), None)
        schedule.append(speaker)
    return schedule


def _prepare_sarah_resting_ref(detector, ref_path, shot_type):
    """Crop and resize Sarah's unobstructed closed-mouth reference face (BGR 96x96)."""
    import cv2
    import numpy as np
    from PIL import Image

    with Image.open(ref_path) as image:
        rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    box = _detect_host_in_frame(detector, rgb, shot_type, "Sarah")
    if box is None:
        raise RuntimeError(f"Could not detect Sarah in resting reference for {shot_type}.")
    pad_bottom = 6 if shot_type == "wide" else 10
    pad_side = 2 if shot_type == "wide" else 4
    h, w = rgb.shape[:2]
    x1 = max(0, int(round(box[0])) - pad_side)
    y1 = max(0, int(round(box[1])))
    x2 = min(w, int(round(box[2])) + pad_side)
    y2 = min(h, int(round(box[3])) + pad_bottom)
    bgr = cv2.cvtColor(rgb[y1:y2, x1:x2], cv2.COLOR_RGB2BGR)
    return cv2.resize(bgr, (96, 96), interpolation=cv2.INTER_AREA)


def _wav2lip_patch(model, device, roi_rgb, mel_chunk, ref_bgr_96=None, alpha_scale=1.0):
    """Run batch-1 Wav2Lip synthesis on one cropped face ROI."""
    import cv2
    import numpy as np
    import torch

    if alpha_scale <= 0.0:
        return roi_rgb

    roi_h, roi_w = roi_rgb.shape[:2]
    roi_bgr = cv2.cvtColor(roi_rgb, cv2.COLOR_RGB2BGR)
    pose_96 = cv2.resize(roi_bgr, (96, 96), interpolation=cv2.INTER_AREA)
    pose_masked = pose_96.copy()
    pose_masked[48:, :] = 0
    ref_96 = pose_96 if ref_bgr_96 is None else ref_bgr_96

    face_input = np.concatenate((pose_masked, ref_96), axis=2).astype(np.float32) / 255.0
    face_tensor = torch.from_numpy(face_input.transpose(2, 0, 1)).unsqueeze(0).to(device)
    mel_tensor = torch.from_numpy(mel_chunk).unsqueeze(0).unsqueeze(0).float().to(device)

    with torch.inference_mode():
        pred = model(mel_tensor, face_tensor)

    pred_rgb = np.clip(
        pred[0].detach().cpu().numpy().transpose(1, 2, 0)[:, :, ::-1] * 255.0,
        0,
        255,
    ).astype(np.uint8)
    pred_roi = cv2.resize(pred_rgb, (roi_w, roi_h), interpolation=cv2.INTER_CUBIC).astype(
        np.float32
    )
    mask = _lower_face_mask(roi_w, roi_h) * float(min(1.0, alpha_scale))
    blended = np.clip(pred_roi * mask + roi_rgb.astype(np.float32) * (1.0 - mask), 0, 255)
    return blended.astype(np.uint8)


def main():
    _configure_threads()

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    args = parser.parse_args()

    job = json.loads(Path(args.config).read_text(encoding="utf-8"))
    wav2lip_dir = Path(job["wav2lip_dir"]).resolve()
    checkpoint_path = Path(job["checkpoint_path"]).resolve()
    s3fd_path = Path(job["s3fd_path"]).resolve()
    audio_path = Path(job["audio_path"]).resolve()
    output_path = Path(job["output_path"]).resolve()
    ffmpeg = Path(job["ffmpeg"]).resolve()

    fps = int(job["fps"])
    width = int(job["width"])
    height = int(job["height"])
    frame_count = int(job["frame_count"])
    total_samples_24k = int(job["total_samples_24k"])
    ffmpeg_threads = min(2, max(1, int(job["ffmpeg_threads"])))
    batch_size = int(job["batch_size"])
    timeline = job["timeline"]
    shots = job["shots"]
    sarah_refs = job.get("sarah_refs") or {}

    if batch_size != 1 or fps != 15 or (width, height) != (854, 480) or ffmpeg_threads > 2:
        raise RuntimeError("Worker requires 854x480 @ 15 FPS, batch size 1, <=2 FFmpeg threads.")

    sys.path.insert(0, str(wav2lip_dir))
    import cv2
    import numpy as np
    import torch

    cv2.setNumThreads(1)
    torch.set_num_threads(1)

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for Wav2Lip inference.")
    device = "cuda"

    # Phase 1: Audio decode + sparse CPU S3FD tracking (0 VRAM).
    expected_16k = max(1, round(total_samples_24k * 16000 / 24000))
    wav_16k = _decode_audio_16k(ffmpeg, audio_path, expected_16k, ffmpeg_threads)

    from face_detection.detection.sfd.sfd_detector import SFDDetector

    detector = SFDDetector(device="cpu", path_to_detector=str(s3fd_path))
    shot_tracks = {}
    sarah_ref_crops = {}
    try:
        for shot in shots:
            shot_tracks[shot["index"]] = _track_shot_faces(detector, shot, stride=5)
        for shot_type, ref_path in sarah_refs.items():
            sarah_ref_crops[shot_type] = _prepare_sarah_resting_ref(
                detector, ref_path, shot_type
            )
    finally:
        del detector
        _trim_heap()

    # Phase 2: Build speaker-isolated mels + silence mel, load Wav2Lip-SD-GAN.pt.
    import audio as audio_mod

    mels = {}
    speaker_rms = {}
    rng = np.random.default_rng(0)
    for speaker in ("Alex", "Sarah"):
        isolated = np.zeros(len(wav_16k), dtype=np.float32)
        for seg in timeline.get("segments") or []:
            if seg["speaker"] != speaker:
                continue
            s16 = max(0, round(int(seg["start_sample"]) * 16000 / 24000))
            e16 = min(len(wav_16k), round(int(seg["end_sample"]) * 16000 / 24000))
            if e16 > s16:
                isolated[s16:e16] = wav_16k[s16:e16]
        speaker_rms[speaker] = _frame_audio_rms(isolated, frame_count, fps)
        peak = float(np.max(np.abs(isolated)))
        if peak > 1e-4:
            gain = min(2.5, 0.85 / peak)
            isolated = np.clip(isolated * gain, -1.0, 1.0)
        isolated = isolated + rng.normal(0.0, 1e-6, size=isolated.shape).astype(np.float32)
        mel = audio_mod.melspectrogram(isolated)
        if np.isnan(mel).any():
            raise ValueError(f"NaN in mel spectrogram for {speaker}.")
        mels[speaker] = mel
        del isolated

    silent_mel = audio_mod.melspectrogram(np.zeros(16000, dtype=np.float32))
    silent_chunk = silent_mel[:, :16]
    del wav_16k, silent_mel

    speaker_schedule = _active_speaker_schedule(timeline, frame_count, fps)

    model = torch.jit.load(str(checkpoint_path), map_location=device)
    model.eval()
    torch.cuda.reset_peak_memory_stats(device)
    _trim_heap()

    ffmpeg_cmd = [
        str(ffmpeg),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-threads",
        str(ffmpeg_threads),
        "-filter_threads",
        str(ffmpeg_threads),
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-video_size",
        f"{width}x{height}",
        "-framerate",
        str(fps),
        "-i",
        "pipe:0",
        "-i",
        str(audio_path),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "19",
        "-threads",
        str(ffmpeg_threads),
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        "-shortest",
        str(output_path),
    ]

    counts = {
        "Alex_speaking": 0,
        "Sarah_speaking": 0,
        "Sarah_silenced": 0,
        "Alex_natural_listening": 0,
    }

    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=errors)
        try:
            global_frame = 0
            for shot in shots:
                cap = cv2.VideoCapture(shot["clip_path"])
                if not cap.isOpened():
                    raise RuntimeError(f"Cannot reopen shot clip {shot['clip_path']}")
                tracks = shot_tracks[shot["index"]]
                shot_type = shot["shot_type"]
                try:
                    for local_idx in range(int(shot["frame_count"])):
                        ok, bgr = cap.read()
                        if not ok:
                            raise RuntimeError(
                                f"Shot clip ended early at local frame {local_idx}."
                            )
                        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                        if rgb.shape[1] != width or rgb.shape[0] != height:
                            rgb = cv2.resize(
                                rgb, (width, height), interpolation=cv2.INTER_AREA
                            )

                        active = speaker_schedule[global_frame]
                        if active == "Alex":
                            if "Alex" in tracks:
                                # Preserve Alex's naturally closed resting mouth when his
                                # trailing timeline tail has zero speech energy.
                                alex_rms = speaker_rms["Alex"][global_frame]
                                alpha = (
                                    0.0
                                    if alex_rms < 0.002
                                    else min(1.0, (alex_rms - 0.002) / 0.008)
                                )
                                if alpha > 0.0:
                                    x1, y1, x2, y2 = tracks["Alex"][local_idx]
                                    mel_c = _mel_chunk_for_frame(
                                        mels["Alex"], global_frame, fps
                                    )
                                    rgb[y1:y2, x1:x2] = _wav2lip_patch(
                                        model,
                                        device,
                                        rgb[y1:y2, x1:x2],
                                        mel_c,
                                        alpha_scale=alpha,
                                    )
                                    counts["Alex_speaking"] += 1
                                else:
                                    counts["Alex_natural_listening"] += 1
                            if "Sarah" in tracks:
                                x1, y1, x2, y2 = tracks["Sarah"][local_idx]
                                rgb[y1:y2, x1:x2] = _wav2lip_patch(
                                    model,
                                    device,
                                    rgb[y1:y2, x1:x2],
                                    silent_chunk,
                                    ref_bgr_96=sarah_ref_crops.get(shot_type),
                                )
                                counts["Sarah_silenced"] += 1
                        elif active == "Sarah":
                            if "Sarah" in tracks:
                                x1, y1, x2, y2 = tracks["Sarah"][local_idx]
                                mel_c = _mel_chunk_for_frame(mels["Sarah"], global_frame, fps)
                                rgb[y1:y2, x1:x2] = _wav2lip_patch(
                                    model, device, rgb[y1:y2, x1:x2], mel_c
                                )
                                counts["Sarah_speaking"] += 1
                            if "Alex" in tracks:
                                # Alex in studio1.mp4 naturally rests & blinks while listening.
                                counts["Alex_natural_listening"] += 1
                        else:
                            # Pause: Alex stays naturally closed/blinking; silence Sarah if visible.
                            if "Sarah" in tracks:
                                x1, y1, x2, y2 = tracks["Sarah"][local_idx]
                                rgb[y1:y2, x1:x2] = _wav2lip_patch(
                                    model,
                                    device,
                                    rgb[y1:y2, x1:x2],
                                    silent_chunk,
                                    ref_bgr_96=sarah_ref_crops.get(shot_type),
                                )
                                counts["Sarah_silenced"] += 1
                            if "Alex" in tracks:
                                counts["Alex_natural_listening"] += 1

                        try:
                            process.stdin.write(np.ascontiguousarray(rgb).tobytes())
                        except BrokenPipeError:
                            errors.seek(0)
                            raise RuntimeError(
                                "FFmpeg stopped while streaming frames: "
                                + errors.read().decode(errors="replace")[-1500:]
                            ) from None
                        global_frame += 1
                finally:
                    cap.release()

            if global_frame != frame_count:
                raise RuntimeError(
                    f"Streamed {global_frame} frames instead of {frame_count}."
                )
            process.stdin.close()
            if process.wait(timeout=180) != 0:
                errors.seek(0)
                raise RuntimeError(
                    "FFmpeg failed encoding final video: "
                    + errors.read().decode(errors="replace")[-1500:]
                )
        except BaseException:
            if process.poll() is None:
                process.kill()
            process.wait()
            output_path.unlink(missing_ok=True)
            raise
        finally:
            peak_cuda_mib = round(
                torch.cuda.max_memory_allocated(device) / (1024 * 1024), 1
            )
            del model
            torch.cuda.empty_cache()
            _trim_heap()

    summary = {
        "counts": counts,
        "peak_cuda_allocated_mib": peak_cuda_mib,
        "worker_peak_rss_mib": round(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1
        ),
    }
    print("LIVE_DEMO_WORKER_SUMMARY=" + json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
