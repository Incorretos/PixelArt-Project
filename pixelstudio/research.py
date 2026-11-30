"""Instrumentos experimentais para ablação e vocabulários discretos de patches."""
import itertools

import numpy as np
from scipy import ndimage
from skimage.color import rgb2lab

from . import analysis, palette
from .document import matrix

VERSION = "research/1"


def sensitivity(pixels, regions=None):
    pixels = matrix(pixels)
    data = analysis.silhouette(pixels)
    visible, edge, skeleton = data["mask"], data["edge"], data["skeleton"]
    light = analysis.lighting(pixels)
    values = palette.oklab(pixels[..., :3])[..., 0]
    span = ndimage.maximum_filter(values, size=3) - ndimage.minimum_filter(values, size=3)
    support = ndimage.convolve(visible.astype(np.uint8), analysis.CROSS.astype(np.uint8), mode="constant") - visible
    response = (.30 * edge + .20 * skeleton + .20 * light["highlight"] +
                .20 * np.clip(span, 0., 1.) + .10 * (support <= 1)) * visible
    interpreted = []
    for name, mask in (regions or {}).items():
        interpreted.append({"name": name, **analysis.ablation(pixels, mask), "visible": int((mask & visible).sum())})
    return {"map": response, "regions": interpreted, "kind": "heurística de sensibilidade",
            "basis": ["contorno", "esqueleto", "reflexo", "contraste local", "vizinhança"]}


def patch_codebook(sprites, size=3, codes=16, seed=0, samples=4000):
    if size not in (2, 3, 4, 5, 8) or type(codes) is not int or not 2 <= codes <= 64:
        raise ValueError("Use janelas 2, 3, 4, 5 ou 8 e de 2 a 64 padrões")
    if type(samples) is not int or not codes <= samples <= 20000:
        raise ValueError("Limite de amostras inválido")
    rng = np.random.default_rng(seed)
    original = []
    quota = max(1, samples // len(sprites)) if sprites else 0
    for pixels in sprites:
        if min(pixels.shape[:2]) < size:
            continue
        h, w = pixels.shape[:2]
        alpha = pixels[..., 3] > 0
        occupancy = ndimage.maximum_filter(alpha, size=size, origin=-(size//2), mode="constant")
        choices = np.argwhere(occupancy[:h-size+1, :w-size+1])
        if len(choices) > quota:
            choices = choices[rng.choice(len(choices), quota, replace=False)]
        original.extend(pixels[y:y+size, x:x+size] for y, x in choices)
    if len(original) < codes:
        raise ValueError("O conjunto contém poucas janelas com pixels visíveis")
    patches = np.array(original, np.uint8)
    rgba = patches.astype(np.float32) / 255.
    alpha = rgba[..., 3:]
    lab = rgb2lab(rgba[..., :3]).astype(np.float32) / np.array([100., 128., 128.], dtype=np.float32)
    features = np.concatenate((lab * alpha, alpha), axis=-1).reshape(len(patches), -1)
    distinct = np.unique(features, axis=0)
    if len(distinct) < codes:
        raise ValueError("O conjunto possui menos padrões distintos que o vocabulário solicitado")
    start = distinct[rng.choice(len(distinct), codes, replace=False)]
    # Os representantes são patches observados próximos dos centroides, com alfa preservado.
    centers, labels = palette._weighted_centers(features, start.copy())
    patterns = []
    errors = []
    for i in range(codes):
        group = np.flatnonzero(labels == i)
        if not len(group):
            continue
        dist = np.mean((features[group] - centers[i]) ** 2, axis=1)
        errors.extend(dist)
        patterns.append({"id": i, "count": int(len(group)), "rgba": patches[group[dist.argmin()]].tolist()})
    patterns.sort(key=lambda item: -item["count"])
    return {"version": VERSION, "seed": seed, "size": size, "samples": len(patches),
            "mean_reconstruction_error": float(np.mean(errors)), "feature_space": "CIELAB com alfa",
            "patterns": patterns}
