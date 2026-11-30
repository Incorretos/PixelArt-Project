"""Recuperação de uma grade discreta a partir de bordas raster."""
import numpy as np

from . import generation, palette
from .document import MAX_SIDE, dimensions


def _edge_profile(rows):
    rgba = rows[::max(1, (len(rows) + 255) // 256)].astype(np.float32)
    rgba[..., :3] *= rgba[..., 3:] / 255
    return np.abs(np.diff(rgba, axis=1)).max(axis=-1).mean(axis=0)


def _period(profile):
    total = float(profile.sum())
    if not total:
        return 1, 0, 0.0
    borders = np.arange(1, len(profile) + 1)
    best = (1, 0, 0.0)
    cutoff = max(float(profile.max()) / 10, 0.25)
    significant = profile >= cutoff
    for step in range(2, min(64, (len(profile) + 1) // 3) + 1):
        phases = borders % step
        weights = np.bincount(phases, profile, minlength=step)
        phase = int(weights.argmax())
        if np.count_nonzero(significant & (phases == phase)) < 3:
            continue
        expected = np.count_nonzero(phases == phase) / len(phases)
        concentration = (weights[phase] / total - expected) / (1 - expected)
        # A divisora de um período pode acertar as mesmas bordas e ainda criar células a mais.
        empty = 1 - np.count_nonzero(significant & (phases == phase)) / np.count_nonzero(phases == phase)
        score = float(concentration * (1 - .30 * empty))
        if score > best[2] + .015:
            best = (step, phase, score)
    return best


def _centers(size, pitch, offset):
    cuts = np.r_[0, np.arange(offset or pitch, size, pitch), size]
    return (cuts[:-1] + cuts[1:]) // 2


def recover(source, colors=16, width=None, height=None):
    """Sugere resolução e paleta e entrega uma prévia em RGBA nativo."""
    if type(colors) is not int or not 1 <= colors <= 256:
        raise ValueError("Use entre 1 e 256 cores")
    manual = width is not None or height is not None
    if manual:
        dimensions(width, height)
    source_height, source_width = source.shape[:2]
    x = y = (1, 0, 0.0)
    if max(source_width, source_height) <= MAX_SIDE * 64:
        x, y = _period(_edge_profile(source)), _period(_edge_profile(source.swapaxes(0, 1)))
    confidence = min(x[2], y[2])
    xs, ys = (), ()
    if confidence >= .30:
        xs, ys = _centers(source_width, *x[:2]), _centers(source_height, *y[:2])
    detected = 0 < len(xs) <= MAX_SIDE and 0 < len(ys) <= MAX_SIDE
    if not manual and detected:
        result = source[np.ix_(ys, xs)].copy()
        result[result[..., 3] < 128] = 0
        result[result[..., 3] > 0, 3] = 255
        result = palette.quantize(result, colors)
        method = "detectada"
    else:
        if not manual:
            scale = min(1, 64 / max(source_width, source_height))
            width, height = max(1, round(source_width * scale)), max(1, round(source_height * scale))
        result = generation.reconstruct(source, width, height, colors, "structure")
        method = "manual" if manual else "incerta"
    return result, {
        "method": method, "confidence": round(confidence, 3),
        "pitch": [x[0], y[0]] if detected else None,
        "offset": [x[1], y[1]] if detected else None,
        "palette": [entry["rgba"] for entry in palette.palette_info(result)],
    }
