"""Standalone guarded Wav2Lip subprocess executed in `.venv-video`.

Loads only standard-library and `.venv-video` packages (no backend/dotenv).
Detects each static cropped face once on CPU with S3FD, frees S3FD before
loading `Wav2Lip-SD-GAN.pt` on CUDA, processes only active-speaker turns at
batch size 1, and streams frames directly to FFmpeg.
"""
import argparse
import ctypes
import gc
import json
import os
from pathlib import Path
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
        timeout=120,
        check=True,
    )
    wav = np.frombuffer(result.stdout, dtype="<f4").copy()
    if wav.size == 0:
        raise ValueError("Decoded podcast audio is empty.")
    if abs(int(wav.size) - int(expected_samples_16k)) > 8000:
        raise ValueError(
            "Decoded 16 kHz audio length does not align with speaker timeline."
        )
    if wav.size < expected_samples_16k:
        wav = np.pad(wav, (0, expected_samples_16k - wav.size))
    return wav


def _detect_face_roi(detector, crop_rgb, pads=(0, 6, 0, 0)):
    """Run S3FD once on a single RGB cropped host image."""
    boxes = detector.detect_from_image(crop_rgb)
    if not boxes:
        raise RuntimeError("S3FD did not detect a face in the cropped studio image.")
    best = max(boxes, key=lambda row: float(row[-1]))
    x1, y1, x2, y2 = (int(round(v)) for v in best[:4])
    h, w = crop_rgb.shape[:2]
    pad_top, pad_bottom, pad_left, pad_right = pads
    rx1 = max(0, x1 - pad_left)
    ry1 = max(0, y1 - pad_top)
    rx2 = min(w, x2 + pad_right)
    ry2 = min(h, y2 + pad_bottom)
    if rx2 - rx1 < 16 or ry2 - ry1 < 16:
        raise RuntimeError("Detected face region is too small for Wav2Lip.")
    return rx1, ry1, rx2, ry2


def _build_lower_face_mask(roi_w, roi_h):
    """Feathered lower-face alpha mask preserving crisp eyes, mic, and hand."""
    import cv2
    import numpy as np

    mask = np.zeros((roi_h, roi_w), dtype=np.float32)
    cx = roi_w * 0.5
    cy = roi_h * 0.69
    ax = max(4, int(round(roi_w * 0.39)))
    ay = max(4, int(round(roi_h * 0.24)))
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
    ksize = max(11, (min(roi_w, roi_h) // 9) | 1)
    mask = cv2.GaussianBlur(mask, (ksize, ksize), 0)

    # Hard-protect the upper face (eyes/brows) above ~40% of the face ROI.
    top_guard = int(round(roi_h * 0.40))
    ramp_end = min(roi_h, int(round(roi_h * 0.50)))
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
    import numpy as np

    mel_idx = int(frame_index * (80.0 / float(fps)))
    if mel.shape[1] < mel_step_size:
        pad_width = mel_step_size - mel.shape[1]
        mel = np.pad(mel, ((0, 0), (0, pad_width)), mode="edge")
    if mel_idx + mel_step_size > mel.shape[1]:
        mel_idx = max(0, mel.shape[1] - mel_step_size)
    return mel[:, mel_idx : mel_idx + mel_step_size]


def _stream_speaker_track(
    *,
    speaker,
    spec,
    roi,
    wav_16k,
    audio_mod,
    model,
    device,
    fps,
    frame_count,
    ffmpeg,
    ffmpeg_threads,
):
    import cv2
    import numpy as np
    from PIL import Image
    import torch

    crop_path = Path(spec["crop_path"])
    output_path = Path(spec["output_path"])
    out_w, out_h = (int(spec["out_width"]), int(spec["out_height"]))
    if out_w % 2 != 0 or out_h % 2 != 0:
        raise ValueError("FFmpeg yuv420p track requires even dimensions.")

    with Image.open(crop_path) as image:
        base_crop_rgb = np.asarray(image.convert("RGB"), dtype=np.uint8).copy()
    crop_h, crop_w = base_crop_rgb.shape[:2]
    base_crop_bgr = cv2.cvtColor(base_crop_rgb, cv2.COLOR_RGB2BGR)

    rx1, ry1, rx2, ry2 = roi
    roi_w, roi_h = rx2 - rx1, ry2 - ry1
    lower_mask = _build_lower_face_mask(roi_w, roi_h)
    base_roi_f32 = base_crop_rgb[ry1:ry2, rx1:rx2].astype(np.float32)

    if (out_w, out_h) == (crop_w, crop_h):
        static_out_bytes = np.ascontiguousarray(base_crop_rgb).tobytes()
    else:
        static_resized = cv2.resize(
            base_crop_rgb, (out_w, out_h), interpolation=cv2.INTER_AREA
        )
        static_out_bytes = np.ascontiguousarray(static_resized).tobytes()

    # Build speaker-isolated 16 kHz audio to prevent neighbor bleed across turns.
    speaker_wav = np.zeros(len(wav_16k), dtype=np.float32)
    turns = spec["turns"]
    for turn in turns:
        s16 = max(0, round(int(turn["start_sample"]) * 16000 / 24000))
        e16 = min(len(wav_16k), round(int(turn["end_sample"]) * 16000 / 24000))
        if e16 > s16:
            speaker_wav[s16:e16] = wav_16k[s16:e16]

    mel = audio_mod.melspectrogram(speaker_wav)
    del speaker_wav
    if np.isnan(mel).any():
        raise ValueError(f"Mel spectrogram for {speaker} contained NaN values.")

    # Align active frames with IntelligentVideoRenderer's t = frame_index / fps.
    turn_seconds = [
        (int(turn["start_sample"]) / 24000.0, int(turn["end_sample"]) / 24000.0)
        for turn in turns
    ]
    active_mask = [
        any(start <= (idx / float(fps)) < end for start, end in turn_seconds)
        for idx in range(frame_count)
    ]

    # Reference face tensor is static for the studio crop: upload once to GPU.
    face_96 = cv2.resize(
        base_crop_bgr[ry1:ry2, rx1:rx2], (96, 96), interpolation=cv2.INTER_AREA
    )
    face_masked = face_96.copy()
    face_masked[48:, :] = 0
    face_input = (
        np.concatenate((face_masked, face_96), axis=2).astype(np.float32) / 255.0
    )
    face_tensor = (
        torch.from_numpy(face_input.transpose(2, 0, 1))
        .unsqueeze(0)
        .to(device)
    )

    command = [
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
        f"{out_w}x{out_h}",
        "-framerate",
        str(fps),
        "-i",
        "pipe:0",
        "-an",
        "-frames:v",
        str(frame_count),
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "18",
        "-threads",
        str(ffmpeg_threads),
        "-pix_fmt",
        "yuv420p",
        str(output_path),
    ]

    animated_frames = 0
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=errors)
        try:
            for frame_index in range(frame_count):
                if not active_mask[frame_index]:
                    payload = static_out_bytes
                else:
                    mel_chunk = _mel_chunk_for_frame(mel, frame_index, fps)
                    mel_tensor = (
                        torch.from_numpy(mel_chunk)
                        .unsqueeze(0)
                        .unsqueeze(0)
                        .float()
                        .to(device)
                    )
                    with torch.inference_mode():
                        pred = model(mel_tensor, face_tensor)
                    pred_rgb = np.clip(
                        pred[0].detach().cpu().numpy().transpose(1, 2, 0)[:, :, ::-1]
                        * 255.0,
                        0,
                        255,
                    ).astype(np.uint8)
                    pred_roi = cv2.resize(
                        pred_rgb, (roi_w, roi_h), interpolation=cv2.INTER_CUBIC
                    ).astype(np.float32)
                    blended_roi = np.clip(
                        pred_roi * lower_mask + base_roi_f32 * (1.0 - lower_mask),
                        0,
                        255,
                    ).astype(np.uint8)
                    frame_rgb = base_crop_rgb.copy()
                    frame_rgb[ry1:ry2, rx1:rx2] = blended_roi
                    if (out_w, out_h) != (crop_w, crop_h):
                        frame_rgb = cv2.resize(
                            frame_rgb, (out_w, out_h), interpolation=cv2.INTER_AREA
                        )
                    payload = np.ascontiguousarray(frame_rgb).tobytes()
                    animated_frames += 1

                try:
                    process.stdin.write(payload)
                except BrokenPipeError:
                    errors.seek(0)
                    raise RuntimeError(
                        "FFmpeg stopped while streaming Wav2Lip face track: "
                        + errors.read().decode(errors="replace")[-1500:]
                    ) from None

            process.stdin.close()
            if process.wait(timeout=180) != 0:
                errors.seek(0)
                raise RuntimeError(
                    "FFmpeg failed while encoding Wav2Lip face track: "
                    + errors.read().decode(errors="replace")[-1500:]
                )
        except BaseException:
            if process.poll() is None:
                process.kill()
            process.wait()
            output_path.unlink(missing_ok=True)
            raise
        finally:
            del face_tensor
            del mel
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            _trim_heap()

    return animated_frames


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
    ffmpeg = Path(job["ffmpeg"]).resolve()
    fps = int(job["fps"])
    frame_count = int(job["frame_count"])
    total_samples_24k = int(job["total_samples_24k"])
    ffmpeg_threads = min(2, max(1, int(job["ffmpeg_threads"])))
    batch_size = int(job["batch_size"])
    speakers = job["speakers"]

    if batch_size != 1 or fps != 15 or ffmpeg_threads > 2:
        raise RuntimeError(
            "Wav2Lip worker requires batch size 1, 15 FPS, and <=2 FFmpeg threads."
        )
    if not checkpoint_path.is_file() or not s3fd_path.is_file():
        raise FileNotFoundError("Local Wav2Lip checkpoints are missing.")
    if not audio_path.is_file() or not ffmpeg.is_file():
        raise FileNotFoundError("Required audio or FFmpeg binary is missing.")

    sys.path.insert(0, str(wav2lip_dir))
    import cv2
    from PIL import Image
    import numpy as np
    import torch

    cv2.setNumThreads(1)
    torch.set_num_threads(1)

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for Wav2Lip worker inference.")
    device = "cuda"

    # Phase 1: Decode audio once and detect static face ROIs on CPU (0 VRAM).
    expected_16k = max(1, round(total_samples_24k * 16000 / 24000))
    wav_16k = _decode_audio_16k(ffmpeg, audio_path, expected_16k, ffmpeg_threads)

    from face_detection.detection.sfd.sfd_detector import SFDDetector

    detector = SFDDetector(device="cpu", path_to_detector=str(s3fd_path))
    face_rois = {}
    try:
        for speaker, spec in speakers.items():
            crop_path = Path(spec["crop_path"])
            if not crop_path.is_file():
                raise FileNotFoundError(crop_path)
            with Image.open(crop_path) as image:
                crop_rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
            face_rois[speaker] = _detect_face_roi(detector, crop_rgb)
    finally:
        del detector
        _trim_heap()

    # Phase 2: Import Wav2Lip audio helper and load TorchScript checkpoint onto CUDA.
    import audio as audio_mod

    model = torch.jit.load(str(checkpoint_path), map_location=device)
    model.eval()
    _trim_heap()

    summary = {}
    try:
        for speaker, spec in speakers.items():
            animated_frames = _stream_speaker_track(
                speaker=speaker,
                spec=spec,
                roi=face_rois[speaker],
                wav_16k=wav_16k,
                audio_mod=audio_mod,
                model=model,
                device=device,
                fps=fps,
                frame_count=frame_count,
                ffmpeg=ffmpeg,
                ffmpeg_threads=ffmpeg_threads,
            )
            summary[speaker] = {
                "animated_frames": animated_frames,
                "roi": list(face_rois[speaker]),
            }
    finally:
        del model
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        _trim_heap()

    print("WAV2LIP_WORKER_SUMMARY=" + json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
