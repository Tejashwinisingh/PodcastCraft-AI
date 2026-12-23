"""Local sprite animation for the supplied Alex and Sarah classroom artwork.

A timed mouth pose (height, width) drives the lips when the host is
speaking. Older audio falls back to amplitude. The listener's mouth
stays closed. The source files are not modified.
"""
import math
import subprocess

from PIL import Image
import numpy as np


# Coordinates measured on the actual original PNGs, before alpha crop.
from services.character_pose_service import animate_pose


RIGS = {
    "alex": {"bbox": (7, 0, 244, 500), "mouth": (121, 94, 21, 14, 4.8),
             "eyes": ((101, 69, 10, 9, 4.2), (136, 67, 10, 9, 4.2)),
             "arm": (31, 118, 44, 78, -1)},
    "sarah": {"bbox": (7, 0, 278, 499), "mouth": (112, 94, 20, 14, 4.7),
              "eyes": ((88, 73, 11, 11, 6.0), (123, 64, 10, 11, 5.4)),
              "arm": (236, 134, 51, 44, 1)},
}


def frame_speech_levels(audio_path, fps):
    """Decode the actual soundtrack once, then return one RMS level/frame."""
    rate = 24000
    fps = float(fps)
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("Invalid video frame rate")
    raw = subprocess.run([
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-i", str(audio_path), "-vn", "-ac", "1", "-ar", str(rate),
        "-f", "f32le", "pipe:1",
    ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=120).stdout
    pcm = np.frombuffer(raw, dtype="<f4")
    if not pcm.size:
        raise ValueError("No audio samples available")
    # In a transitory last frame, take only available samples.
    count = math.ceil(pcm.size * fps / rate)
    rms = np.empty(count, dtype=np.float32)
    for i in range(count):
        start = round(i * rate / fps)
        end = min(pcm.size, round((i + 1) * rate / fps))
        block = pcm[start:end]
        rms[i] = np.sqrt(np.mean(block * block)) if block.size else 0
    peak = max(float(np.percentile(rms, 88)), 0.012)
    levels = np.clip((rms - 0.003) / max(peak - 0.003, 0.009), 0, 1)
    # No temporal smoothing across silent frames: mouths close on pauses.
    return np.sqrt(levels)


def _scaled(rig, image, coords):
    x0, y0, x1, y1 = rig["bbox"]
    sx = image.width / (x1 - x0)
    sy = image.height / (y1 - y0)
    x, y, rx, ry, half = coords
    return (float((x-x0)*sx), float((y-y0)*sy), rx*sx, ry*sy, half*sy)


def _mesh_warp(image, box, mapping, step=3):
    left, top, right, bottom = box
    left, top = max(0, math.floor(left)), max(0, math.floor(top))
    right, bottom = min(image.width, math.ceil(right)), min(image.height, math.ceil(bottom))
    if right <= left or bottom <= top:
        return
    xs = list(range(left, right, step)) + [right]
    ys = list(range(top, bottom, step)) + [bottom]
    points = {(x, y): mapping(x, y) for x in xs for y in ys}
    mesh = []
    for a, b in zip(xs, xs[1:]):
        for c, d in zip(ys, ys[1:]):
            quad = tuple(v for p in ((a,c),(a,d),(b,d),(b,c)) for v in points[p])
            mesh.append(((a-left,c-top,b-left,d-top), quad))
    patch = image.transform((right-left,bottom-top), Image.Transform.MESH,
                            mesh, resample=Image.Resampling.BILINEAR)
    image.paste(patch, (left, top))


def _vertical(image, center, factor, step=2):
    cx, cy, rx, ry, half = center
    def mapping(x, y):
        u = min(1., abs(x-cx)/rx)
        # Flatten the opening at the center and blend smoothly into the cheeks.
        weight = (1-u*u)**2
        target = max(0.7, half * (1 + (factor-1)*weight))
        target = min(ry*0.78, target)
        v = y-cy
        a = abs(v)
        if a >= ry:
            return (x,y)
        if a <= target:
            src = a*half/target
        else:
            src = half + (a-target)*(ry-half)/(ry-target)
        return (x, cy + math.copysign(src, v))
    _mesh_warp(image, (cx-rx,cy-ry,cx+rx,cy+ry), mapping, step)


def _gesture(image, rig, t, active):
    if not active:
        return
    x0,y0,x1,y1 = rig['bbox']
    sx,sy = image.width/(x1-x0),image.height/(y1-y0)
    x,y,rx,ry,side = rig['arm']
    cx,cy,rx,ry = (x-x0)*sx,(y-y0)*sy,rx*sx,ry*sy
    offset = sy * (8.0*math.sin(t*4.7) + 2.5*math.sin(t*8.1))
    def mapping(px,py):
        u,v = (px-cx)/rx,(py-cy)/ry
        weight = max(0.,1-u*u)**2 * max(0.,1-v*v)**2
        return (px - side*offset*0.18*weight, py-offset*weight)
    _mesh_warp(image, (cx-rx,cy-ry,cx+rx,cy+ry), mapping, 5)


def _pose_mouth(image, center, vertical, horizontal):
    """Deform the original lips in two axes, blending into nearby skin."""
    cx, cy, rx, ry, half_y = center
    half_x = rx*0.67
    def axis(v, radius, half, target):
        a = abs(v)
        if a >= radius: return v
        target = max(0.45,min(radius*0.90,target))
        if a <= target:
            source = a*half/target
        else:
            source = half + (a-target)*(radius-half)/(radius-target)
        return math.copysign(source,v)
    def mapping(x,y):
        u,v = x-cx,y-cy
        yweight = max(0.,1-(v/ry)**2)**2
        ux = axis(u,rx,half_x,half_x*(1+(horizontal-1)*yweight))
        xweight = max(0.,1-(ux/rx)**2)**2
        vy = axis(v,ry,half_y,half_y*(1+(vertical-1)*xweight))
        return cx+ux,cy+vy
    _mesh_warp(image,(cx-rx,cy-ry,cx+rx,cy+ry),mapping,1)


def animate_character(character, name, active, speech_level, t):
    """Animate only the calibrated cropped/thumbnail classroom image."""
    rig = RIGS.get(str(name).lower())
    if rig is None:
        return character
    frame = character.copy().convert('RGBA')
    # New recordings carry timed height and width poses; old recordings
    # continue to use the existing amplitude-driven animation.
    if not active:
        vertical, horizontal = 0.12, 0.95
    elif isinstance(speech_level, (tuple, list)) and len(speech_level) == 2:
        vertical, horizontal = map(float, speech_level)
    else:
        level = float(np.clip(speech_level or 0, 0, 1))
        vertical, horizontal = 0.16 + 1.32*level, 1.0
    _pose_mouth(frame, _scaled(rig, frame, rig['mouth']), vertical, horizontal)
    # A short blink about every four seconds. Hosts use different phases.
    phase = (float(t) + (1.7 if str(name).lower() == 'sarah' else 0.)) % 4.1
    blink = max(0., 1-abs(phase-3.15)/0.09)
    if blink > 0.05:
        for eye in rig['eyes']:
            _vertical(frame, _scaled(rig, frame, eye), 1-0.84*blink)
    return animate_pose(frame, name, active, float(t), speech_level)
