"""Kokoro predicted phoneme timing -> compact mouth-shape timeline.
No spoken text or phoneme strings are persisted in the timing sidecars.
"""
import bisect
import json
import math
import os
from pathlib import Path
import tempfile

# Mouth proportions relative to the supplied smiling sprite: height, width.
POSES = {
    'REST': (0.12, 0.95), 'MBP': (0.08, 0.80),
    'OPEN': (1.85, 0.92), 'WIDE': (0.96, 1.20),
    'ROUND': (1.62, 0.48), 'PUCKER': (0.75, 0.46),
    'TEETH': (0.36, 1.12), 'NARROW': (0.53, 0.95),
    'MID': (1.18, 0.93),
}
DIPHTHONGS = {'A':('MID','WIDE'), 'I':('OPEN','WIDE'),
              'O':('ROUND','PUCKER'), 'W':('OPEN','PUCKER'),
              'Y':('ROUND','WIDE')}


def sound_pose(symbol):
    if symbol in 'mbpɱ': return 'MBP'
    if symbol in 'aɑæɐʌ': return 'OPEN'
    if symbol in 'eiɪɛɨɪː': return 'WIDE'
    if symbol in 'oɔɒ': return 'ROUND'
    if symbol in 'uʊwʷ': return 'PUCKER'
    if symbol in 'fv': return 'TEETH'
    if symbol in 'əɚɝɜʊ': return 'MID'
    if symbol in 'tdnlszʃʒθðɹrɾŋkgɡhʔʧʤjçx': return 'NARROW'
    if symbol in ' .,!?:;—–…\n\t()"': return 'REST'
    return 'NARROW'


def chunk_visemes(result, offset, samples, sample_rate=24000):
    """Return contiguous [start,end,pose] entries, or None for unknown timing."""
    try:
        phones = result.phonemes
        predicted = result.pred_dur
        if not isinstance(phones,str) or not phones or predicted is None:
            return None
        d = predicted.detach().cpu().reshape(-1).tolist()
        if len(d) != len(phones)+2 or any(not isinstance(v,int) or v < 0 for v in d):
            return None
        total = sum(d)
        if total <= 0 or samples <= 0 or sample_rate != 24000:
            return None
        # KPipeline.join_timestamps: pred_dur is 40 Hz at 24 kHz.
        # Tolerate modest decoder rounding, not a mismatched token sequence.
        scale = samples / total
        if not 540 <= scale <= 660:
            return None
        rows = []
        cursor = 0
        def add(end, pose):
            nonlocal cursor
            end = max(cursor, min(samples, int(end)))
            if end > cursor:
                if rows and rows[-1][2] == pose:
                    rows[-1][1] = offset + end
                else:
                    rows.append([offset+cursor, offset+end, pose])
            cursor = end
        # The local Kokoro implementation subtracts three initial frames.
        tick = max(0, d[0]-3)
        add(round(tick*scale),'REST')
        for i,(phone,duration) in enumerate(zip(phones,d[1:-1])):
            begin = tick
            tick += duration
            effective = phone
            # Stress/length marks describe the adjacent sound, rather than
            # introducing an artificial mouth closure.
            if phone in 'ˈˌ':
                effective = next((p for p in phones[i+1:] if p not in 'ˈˌ'), ' ')
            elif phone in 'ːˑ̩̃':
                effective = phones[i-1] if i else ' '
            if effective in DIPHTHONGS:
                a,b = DIPHTHONGS[effective]
                add(round((begin+0.58*duration)*scale),a)
                add(round(tick*scale),b)
            else:
                add(round(tick*scale),sound_pose(effective))
        add(samples,'REST')
        return rows if rows else None
    except (AttributeError, TypeError, ValueError, OverflowError, RuntimeError):
        return None


def sidecar_path(path):
    return Path(path).with_suffix('.visemes.json')


def write_sidecar(path, rows, samples, sample_rate):
    target = sidecar_path(path)
    target.unlink(missing_ok=True)
    if not rows:
        return
    data = {'version':1,'sample_rate':sample_rate,'samples':samples,'visemes':rows}
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=target.parent,delete=False) as f:
            temp = Path(f.name)
            json.dump(data,f,separators=(',',':'))
        os.replace(temp,target)
    finally:
        if temp is not None: temp.unlink(missing_ok=True)


def valid_rows(rows, samples):
    if not isinstance(rows,list) or not rows:
        return False
    last = 0
    for row in rows:
        if not isinstance(row,list) or len(row)!=3: return False
        a,b,pose = row
        if type(a) is not int or type(b) is not int or not isinstance(pose,str): return False
        if a != last or not a < b <= samples or pose not in POSES: return False
        last = b
    return last == samples


def attach_timing(segment, wav_path, sample_rate=24000):
    """Add relative viseme timing to a timeline segment; old audio is valid too."""
    try:
        data = json.loads(sidecar_path(wav_path).read_text())
        count = segment['end_sample']-segment['start_sample']
        if data.get('version')==1 and data.get('sample_rate')==sample_rate and data.get('samples')==count and valid_rows(data.get('visemes'),count):
            segment['visemes'] = data['visemes']
            return True
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return False


class VisemeTrack:
    def __init__(self,timeline):
        self.rate = int(timeline['sample_rate'])
        self.segments = []
        for segment in timeline.get('segments',[]):
            start,end = segment['start_sample'],segment['end_sample']
            rows = segment.get('visemes')
            if valid_rows(rows,end-start):
                self.segments.append((start,end,rows,[row[0] for row in rows]))
        self.segments.sort(key=lambda entry:entry[0])
        self.starts = [entry[0] for entry in self.segments]
        self.count = sum(len(entry[2]) for entry in self.segments)

    def at(self,seconds,fallback):
        """Interpolate neighboring shapes within 12 ms of a phoneme boundary."""
        if seconds < 0 or not math.isfinite(seconds): return fallback
        sample = round(seconds*self.rate)
        index = bisect.bisect_right(self.starts,sample)-1
        if index < 0: return fallback
        start,end,rows,starts = self.segments[index]
        if sample >= end: return fallback
        local = sample-start
        i = bisect.bisect_right(starts,local)-1
        if i < 0: return fallback
        a,b,pose = rows[i]
        current = POSES[pose]
        blend = max(1,round(0.012*self.rate))
        other = None
        weight = 0.0
        if i > 0 and local-a < blend:
            other = POSES[rows[i-1][2]]
            weight = 0.5*(1-(local-a)/blend)
        if i+1 < len(rows) and b-local < blend and (other is None or b-local < local-a):
            other = POSES[rows[i+1][2]]
            weight = 0.5*(1-(b-local)/blend)
        if other is not None:
            current = tuple(x*(1-weight)+y*weight for x,y in zip(current,other))
        # Preserve predicted consonant closures; lightly reduce openings when
        # the actual waveform is quiet. No periodic mouth oscillation.
        volume = float(fallback)
        if volume == 0:
            return POSES['REST']
        gain = 0.70 + 0.30*min(1,max(0,volume))
        return (0.12 + (current[0]-0.12)*gain, current[1])
