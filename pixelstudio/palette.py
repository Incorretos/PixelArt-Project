"""Paletas e distâncias perceptivas para edição nativa."""
import numpy as np
from PIL import Image

from .document import rgba


def palette_info(pixels, limit=None):
    visible = pixels[pixels[..., 3] > 0]
    colors, counts = np.unique(visible, axis=0, return_counts=True)
    order = np.argsort(-counts, kind="stable")
    if limit is not None:
        order = order[:limit]
    return [{"rgba": colors[i].tolist(), "count": int(counts[i]),
             "fraction": float(counts[i] / len(visible))} for i in order]


def index_pixels(pixels):
    colors, indexed = np.unique(pixels.reshape(-1, 4), axis=0, return_inverse=True)
    return colors, indexed.reshape(pixels.shape[:2]).astype(np.uint16 if len(colors) > 256 else np.uint8)


def decode_pixels(colors, indexed):
    colors = np.array([rgba(color) for color in colors], np.uint8)
    indexed = np.asarray(indexed)
    if (indexed.ndim != 2 or indexed.dtype.kind not in "iu" or not indexed.size
            or indexed.min() < 0 or indexed.max() >= len(colors)):
        raise ValueError("Índices de paleta inválidos")
    return colors[indexed]


def oklab(rgb):
    rgb = np.asarray(rgb, dtype=np.float32) / 255
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    a = np.array([[0.41222147, 0.53633254, 0.05144599], [0.2119035, 0.68069955, 0.10739696],
                  [0.08830246, 0.28171884, 0.6299787]], np.float32)
    b = np.array([[0.21045425, 0.79361779, -0.00407205], [1.9779985, -2.4285922, 0.45059371],
                  [0.02590404, 0.78277177, -0.80867577]], np.float32)
    return np.cbrt(linear @ a.T) @ b.T


def nearest(values, colors):
    values, colors = oklab(values), oklab(colors)
    out = np.empty(len(values), dtype=np.int32)
    chunk = max(1, min(2048, 512000 // len(colors)))
    for start in range(0, len(values), chunk):
        block = values[start:start + chunk]
        dists = ((block[:, None, :] - colors[None, :, :]) ** 2).sum(axis=-1)
        out[start:start + len(block)] = dists.argmin(axis=1)
    return out


def apply_palette(pixels, colors, mask=None):
    colors = np.array([rgba(color) for color in colors], np.uint8)
    if not len(colors):
        raise ValueError("Paleta vazia")
    valid = pixels[..., 3] > 0
    if mask is not None:
        valid &= mask
    result = pixels.copy()
    if valid.any():
        source = result[valid, :3]
        result[valid, :3] = colors[nearest(source, colors[:, :3]), :3]
    return result


def quantize(pixels, count=12, method="perceptual", protected=(), mask=None, seed=0):
    if type(count) is not int or not 1 <= count <= 256:
        raise ValueError("Quantidade de cores inválida")
    if method not in ("perceptual", "median", "octree", "kmeans"):
        raise ValueError("Método de quantização desconhecido")
    valid = pixels[..., 3] > 0
    if mask is not None:
        valid &= mask
    if not valid.any():
        return pixels.copy()
    rgb = pixels[valid, :3]
    keep = list(dict.fromkeys(rgba(color)[:3] for color in protected))
    if len(keep) > count:
        raise ValueError("A quantidade de cores protegidas excede a paleta")
    available = count - len(keep)
    unique = np.unique(rgb, axis=0)
    source = rgb
    if keep:
        is_protected = np.any(np.all(rgb[:, None, :] == np.array(keep)[None, :, :], axis=-1), axis=1)
        source = rgb[~is_protected]
        unique = np.unique(source, axis=0)
    new = []
    if available and len(unique) <= available:
        new = unique.tolist()
    elif available and method in ("median", "octree"):
        indexed = Image.fromarray(source.reshape(1, len(source), 3)).quantize(
            colors=available, method=Image.Quantize.MEDIANCUT if method == "median" else Image.Quantize.FASTOCTREE)
        table = np.array(indexed.getpalette(), np.uint8).reshape(-1, 3)
        new = table[np.unique(np.array(indexed))].tolist()
    elif available:
        sample = source
        if len(sample) > 16000:
            sample = source[np.random.default_rng(seed).choice(len(source), 16000, replace=False)]
        values = oklab(sample) if method == "perceptual" else sample.astype(np.float32) / 255
        initial = oklab(unique) if method == "perceptual" else unique.astype(np.float32) / 255
        rng = np.random.default_rng(seed)
        centers = initial[rng.choice(len(initial), available, replace=False)]
        centers, _ = _weighted_centers(values, centers)
        indices = np.empty(len(centers), np.int32)
        for i, center in enumerate(centers):
            indices[i] = np.square(initial - center).sum(axis=-1).argmin()
        new = unique[np.unique(indices)].tolist()
    colors = [(*c, 255) for c in keep + new]
    return apply_palette(pixels, colors, mask)


def _weighted_centers(values, centers):
    labels = None
    for _ in range(14):
        new_labels = np.concatenate([
            ((block[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)
            for block in np.array_split(values, max(1, (len(values) + 511) // 512))
        ])
        if labels is not None and np.array_equal(labels, new_labels):
            break
        labels = new_labels
        counts = np.bincount(labels, minlength=len(centers))
        for channel in range(3):
            totals = np.bincount(labels, weights=values[:, channel], minlength=len(centers))
            centers[:, channel] = np.divide(totals, counts, out=centers[:, channel].copy(), where=counts > 0)
    return centers, labels
