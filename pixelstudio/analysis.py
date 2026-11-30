"""Medições de pixel art e hipóteses visuais explícitas."""
from collections import Counter
from itertools import combinations
from functools import lru_cache

import numpy as np
from scipy import ndimage, sparse
from scipy.sparse.csgraph import connected_components
from skimage.measure import moments, moments_central, moments_hu, moments_normalized
from skimage.metrics import structural_similarity
from skimage.morphology import skeletonize

from .palette import oklab, palette_info

VERSION = "analysis/1"
CROSS = ndimage.generate_binary_structure(2, 1)
SQUARE = ndimage.generate_binary_structure(2, 2)


def topology(pixels, connectivity=8, criterion="color", tolerance=0.08):
    if connectivity not in (4, 8) or criterion not in ("color", "visible", "perceptual", "brightness", "saturation"):
        raise ValueError("Conectividade ou critério inválido")
    if not 0 <= tolerance <= 1:
        raise ValueError("Tolerância inválida")
    ys, xs = np.where(pixels[..., 3] > 0)
    shape = pixels.shape[:2]
    labels = np.zeros(shape, np.int32)
    if not len(xs):
        return labels, []
    coords = np.arange(len(xs))
    labels[ys, xs] = coords + 1
    lab = oklab(pixels[..., :3]) if criterion in ("perceptual", "brightness", "saturation") else None
    starts, ends = [], []
    directions = [(0, 1), (1, 0)] if connectivity == 4 else [(0, 1), (1, -1), (1, 0), (1, 1)]
    for dy, dx in directions:
        sy = slice(0, shape[0] - dy)
        ty = slice(dy, shape[0])
        sx = slice(max(0, -dx), min(shape[1], shape[1] - dx))
        tx = slice(max(0, dx), min(shape[1], shape[1] + dx))
        a, b = labels[sy, sx], labels[ty, tx]
        same = (a > 0) & (b > 0)
        if criterion == "color":
            same &= np.all(pixels[sy, sx] == pixels[ty, tx], axis=-1)
        if lab is not None:
            if criterion == "perceptual":
                same &= np.linalg.norm(lab[sy, sx] - lab[ty, tx], axis=-1) <= tolerance
            elif criterion == "brightness":
                same &= np.abs(lab[sy, sx, 0] - lab[ty, tx, 0]) <= tolerance
            else:
                chroma = np.linalg.norm(lab[..., 1:], axis=-1)
                same &= np.abs(chroma[sy, sx] - chroma[ty, tx]) <= tolerance
        starts.extend(a[same] - 1)
        ends.extend(b[same] - 1)
    graph = sparse.coo_matrix((np.ones(len(starts), np.uint8), (starts, ends)), (len(xs), len(xs))).tocsr()
    count, ids = connected_components(graph, directed=False)
    labels[ys, xs] = ids + 1
    groups = []
    edges = silhouette(pixels, detailed=False)["edge"]
    packed = np.argsort(ids, kind="stable")
    boundaries = np.r_[0, np.cumsum(np.bincount(ids, minlength=count))]
    for i in range(count):
        group = packed[boundaries[i]:boundaries[i + 1]]
        x, y = xs[group], ys[group]
        groups.append({"id": i + 1, "size": len(x),
                       "bbox": [int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1],
                       "rgba": pixels[y[0], x[0]].tolist(), "edge_pixels": int(edges[y, x].sum())})
    return labels, groups


def _bbox(mask):
    ys, xs = np.where(mask)
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if len(xs) else None


def silhouette(pixels, detailed=True):
    mask = pixels[..., 3] > 0
    edge = mask & ~ndimage.binary_erosion(mask, CROSS)
    ys, xs = np.where(mask)
    n = len(xs)
    result = {"mask": mask, "edge": edge, "bbox": _bbox(mask), "area": n,
              "coverage": n / mask.size, "perimeter_pixels": int(edge.sum())}
    if not detailed:
        return result
    holes = ndimage.binary_fill_holes(mask) & ~mask
    distance = ndimage.distance_transform_edt(np.pad(mask, 1))[1:-1, 1:-1]
    skeleton = skeletonize(mask)
    box = result["bbox"]
    crop = mask[box[1]:box[3], box[0]:box[2]] if box else mask
    hu = [0.] * 7
    if n:
        m = moments(crop.astype(float), 1)
        center = (m[1, 0] / m[0, 0], m[0, 1] / m[0, 0])
        hu = moments_hu(moments_normalized(moments_central(crop.astype(float), center))).tolist()
    result.update({"center": [float(xs.mean()), float(ys.mean())] if n else None,
                   "holes": int(ndimage.label(holes)[1]), "components": int(ndimage.label(mask, SQUARE)[1]),
                   "symmetry_x": iou(crop, crop[:, ::-1]), "symmetry_y": iou(crop, crop[::-1]),
                   "aspect_ratio": crop.shape[1] / crop.shape[0], "hu_moments": hu,
                   "distance": distance, "skeleton": skeleton,
                   "mean_thickness": float(2 * distance[skeleton].mean()) if skeleton.any() else 0.})
    return result


def iou(a, b):
    union = (a | b).sum()
    return float((a & b).sum() / union) if union else 1.


def color_adjacency(pixels, limit=256):
    records = []
    for a, b in ((pixels[1:], pixels[:-1]), (pixels[:, 1:], pixels[:, :-1])):
        valid = (a[..., 3] > 0) & (b[..., 3] > 0) & np.any(a != b, axis=-1)
        aa, bb = a[valid], b[valid]
        if len(aa):
            packed = np.stack((aa.copy().view(np.uint32).ravel(), bb.copy().view(np.uint32).ravel()), axis=-1)
            records.append(np.sort(packed, axis=-1).copy().view(np.uint64).ravel())
    if not records:
        return []
    values, counts = np.unique(np.concatenate(records), return_counts=True)
    order = np.argsort(-counts, kind="stable")[:limit]
    decoded = values[order].copy().view(np.uint8).reshape(-1, 2, 4)
    return [{"colors": pair.tolist(), "shared_edges": int(count)} for pair, count in zip(decoded, counts[order])]


def lighting(pixels, mask=None):
    mask = pixels[..., 3] > 0 if mask is None else (pixels[..., 3] > 0) & mask
    light = oklab(pixels[..., :3])[..., 0]
    result = {"direction": "indeterminada", "confidence": 0., "shadow": np.zeros(mask.shape, bool),
              "highlight": np.zeros(mask.shape, bool), "contrast": 0., "kind": "estimativa"}
    if mask.sum() < 4:
        return result
    lo, midlo, midhi, hi = np.percentile(light[mask], [8, 25, 75, 92])
    result["contrast"] = float(hi - lo)
    if hi - lo < 0.04:
        return result
    shadows, highlights = mask & (light <= midlo), mask & (light >= midhi)
    if midhi == midlo:
        shadows, highlights = mask & (light <= lo), mask & (light >= hi)
    sy, sx = np.mean(np.argwhere(shadows), axis=0)
    hy, hx = np.mean(np.argwhere(highlights), axis=0)
    vector = np.array([hx - sx, hy - sy])
    strength = float(np.linalg.norm(vector) / max(mask.shape))
    if strength > 0.035:
        index = round(np.arctan2(vector[1], vector[0]) / (np.pi / 4)) % 8
        result["direction"] = ("direita", "inferior direita", "inferior", "inferior esquerda",
                               "esquerda", "superior esquerda", "superior", "superior direita")[index]
        result["confidence"] = min(0.85, strength * 2 * min(1., float(hi - lo) * 3))
    result.update({"shadow": shadows, "highlight": highlights, "vector": vector.tolist()})
    return result


def interpret(pixels, shape, lights):
    mask = shape["mask"]
    if not mask.any():
        return {"material": "indeterminado", "orientation": "indeterminada", "confidence": 0.,
                "kind": "estimativa", "perspective": "indeterminada", "perspective_confidence": 0.}
    lab = oklab(pixels[..., :3])[mask]
    chroma = float(np.linalg.norm(lab[:, 1:], axis=-1).mean())
    r, g, b = pixels[mask][:, :3].mean(axis=0)
    material = "indeterminado"
    if chroma < .055 and lights["contrast"] > .36:
        material = "metal"
    elif g > max(r, b) * 1.12:
        material = "folhas"
    elif r > g * 1.15 and g > b * 1.17:
        material = "madeira"
    elif b > max(g, r) * 1.10 and lights["contrast"] > .23:
        material = "cristal"
    elif chroma < .045 and lights["contrast"] > .11:
        material = "pedra"
    coords = np.argwhere(mask)
    orientation, eccentricity = "indeterminada", 0.
    if len(coords) >= 3:
        values, vectors = np.linalg.eigh(np.cov(coords.T))
        eccentricity = float(1 - values[0] / max(values[1], 1e-8))
        if eccentricity > .3:
            y, x = vectors[:, 1]
            orientation = "diagonal ascendente" if x * y < 0 else "diagonal descendente"
            if abs(y) > abs(x) * 1.8 or abs(x) > abs(y) * 1.8:
                orientation = "vertical" if abs(y) > abs(x) else "horizontal"
    return {"material": material, "confidence": .45 if material != "indeterminado" else 0.,
            "orientation": orientation, "orientation_confidence": eccentricity,
            "perspective": "oblíqua" if orientation.startswith("diagonal") else "indeterminada",
            "perspective_confidence": .24 if orientation.startswith("diagonal") else 0.,
            "kind": "estimativa", "mean_chroma": chroma}


def artifacts(pixels, labels=None, groups=None):
    if labels is None:
        labels, groups = topology(pixels)
    shape = silhouette(pixels, detailed=False)
    mask, edge = shape["mask"], shape["edge"]
    sizes = np.bincount(labels.ravel())
    single = mask & (sizes[labels] == 1)
    neighbor_count = ndimage.convolve(mask.astype(np.uint8), CROSS.astype(np.uint8), mode="constant") - mask
    isolated = mask & (neighbor_count == 0)
    a, b, c, d = labels[:-1, :-1], labels[:-1, 1:], labels[1:, :-1], labels[1:, 1:]
    pa, pb, pc, pd = pixels[:-1, :-1], pixels[:-1, 1:], pixels[1:, :-1], pixels[1:, 1:]
    dithering = (a > 0) & (b > 0) & (c > 0) & (d > 0)
    dithering &= np.all(pa == pd, axis=-1) & np.all(pb == pc, axis=-1) & np.any(pa != pb, axis=-1)
    l = oklab(pixels[..., :3])[..., 0]
    dark_edge = edge & (l < np.quantile(l[mask], .30)) if mask.any() else edge
    dark = mask & (l < np.quantile(l[mask], .3)) if mask.any() else mask
    edge_band = dark & ndimage.binary_dilation(dark_edge, CROSS)
    thick = edge_band & ~edge
    diagonals = (edge[:-1, :-1] & edge[1:, 1:]) | (edge[:-1, 1:] & edge[1:, :-1])
    banding = np.zeros(mask.shape, bool)
    abrupt = np.zeros(mask.shape, bool)
    for left, right in ((np.s_[:, :-1], np.s_[:, 1:]), (np.s_[:-1, :], np.s_[1:, :])):
        abrupt[left] |= mask[left] & mask[right] & (np.abs(l[left] - l[right]) > .28)
        banding[left] |= edge[left] & thick[right] | edge[right] & thick[left]
    jagged = edge & (neighbor_count <= 1)
    return {"single_color_pixels": single, "isolated": isolated, "dithering_2x2": dithering,
            "dark_outline": dark_edge, "thick_outline": thick, "diagonal_pairs": diagonals,
            "abrupt_luminance": abrupt, "banding_candidates": banding, "jagged_candidates": jagged,
            "kind": "indicadores para inspeção"}


def analyze(pixels, connectivity=8, include_maps=False):
    shape = silhouette(pixels)
    lights = lighting(pixels)
    labels, groups = topology(pixels, connectivity)
    patterns = artifacts(pixels, labels, groups)
    alpha = pixels[..., 3]
    report = {
        "version": VERSION, "dimensions": [pixels.shape[1], pixels.shape[0]],
        "measured": {"visible": shape["area"], "transparent": int((alpha == 0).sum()),
                     "partial_alpha": int(((alpha > 0) & (alpha < 255)).sum()),
                     "palette": palette_info(pixels), "color_adjacency": color_adjacency(pixels),
                     "silhouette": {k: v for k, v in shape.items() if not isinstance(v, np.ndarray)},
                     "clusters": len(groups), "tiny_clusters": sum(g["size"] < 3 for g in groups),
                     "largest_clusters": sorted(groups, key=lambda group: -group["size"])[:16],
                     "contrast": lights["contrast"],
                     "detail_density": float((patterns["abrupt_luminance"] | patterns["single_color_pixels"]).sum()
                                             / max(1, shape["area"])),
                     "outline_dark_fraction": float(patterns["dark_outline"].sum() / max(1, shape["perimeter_pixels"])),
                     "highlight_pixels": int(lights["highlight"].sum()), "shadow_pixels": int(lights["shadow"].sum())},
        "estimated": {"lighting": {k: v for k, v in lights.items() if not isinstance(v, np.ndarray)},
                      **interpret(pixels, shape, lights)},
        "indicators": {k: int(v.sum()) for k, v in patterns.items() if isinstance(v, np.ndarray)},
    }
    if include_maps:
        report["maps"] = {k: v.tolist() for sections in (shape, lights, patterns)
                          for k, v in sections.items() if isinstance(v, np.ndarray)}
        report["maps"]["clusters"] = labels.tolist()
    return report


def compare(a, b, with_diff=False):
    if a.shape != b.shape:
        raise ValueError("Compare matrizes com as mesmas dimensões")
    ma, mb = a[..., 3] > 0, b[..., 3] > 0
    changed = np.any(a != b, axis=-1)
    visible = ma | mb
    la, lb = oklab(a[..., :3]), oklab(b[..., :3])
    aa, ba = a[..., 3, None] / 255, b[..., 3, None] / 255
    delta = np.linalg.norm(la * aa - lb * ba, axis=-1)
    length = min(a.shape[:2])
    ssim = float(structural_similarity(la[..., 0] * aa[..., 0], lb[..., 0] * ba[..., 0],
                                      data_range=1., win_size=min(7, length if length % 2 else length - 1))) if length >= 3 else None
    result = {"changed": int(changed.sum()), "fraction": float(changed.mean()), "silhouette_iou": iou(ma, mb),
              "oklab_delta": float(delta[visible].mean()) if visible.any() else 0., "luminance_ssim": ssim,
              "bbox": _bbox(changed)}
    if with_diff:
        result["diff"] = [[int(x), int(y), a[y, x].tolist(), b[y, x].tolist()] for y, x in np.argwhere(changed)]
    return result


def descriptor(pixels):
    mask = pixels[..., 3] > 0
    if not mask.any():
        return np.zeros(79, np.float32)
    from PIL import Image
    x0, y0, x1, y1 = _bbox(mask)
    normalized = np.array(Image.fromarray(mask[y0:y1, x0:x1].astype(np.uint8) * 255)
                          .resize((8, 8), Image.Resampling.BOX)).ravel() / 255.
    values = oklab(pixels[mask, :3])
    hist, _ = np.histogram(values[:, 0], bins=8, range=(0, 1))
    stats = [mask.mean(), min(4, (x1 - x0) / (y1 - y0)) / 4,
             *values.mean(axis=0), np.linalg.norm(values[:, 1:], axis=-1).mean(),
             values[:, 0].std()]
    return np.r_[normalized * .35, hist / len(values), stats].astype(np.float32)


def patch_frequencies(pixels, size=3, limit=16):
    if size not in (2, 3, 4, 5, 8) or size > min(pixels.shape[:2]):
        raise ValueError("Janela inválida para este sprite")
    counts = Counter()
    for y in range(pixels.shape[0] - size + 1):
        for x in range(pixels.shape[1] - size + 1):
            patch = pixels[y:y + size, x:x + size]
            if (patch[..., 3] > 0).any():
                counts[patch.tobytes()] += 1
    return [{"count": count, "rgba": np.frombuffer(key, np.uint8).reshape(size, size, 4).tolist()}
            for key, count in counts.most_common(limit)]


def ablation(pixels, mask):
    alternative = pixels.copy()
    alternative[mask] = 0
    shape = silhouette(pixels, detailed=False)
    lights = lighting(pixels)
    return {**compare(pixels, alternative), "outline_removed": int((mask & shape["edge"]).sum()),
            "highlights_removed": int((mask & lights["highlight"]).sum()),
            "interpretation": "Medições de sensibilidade a uma remoção, sem inferência de reconhecimento humano."}


def temporal(frames, threshold=.16):
    pairs = []
    for i in range(1, len(frames)):
        a, b = frames[i - 1], frames[i]
        sa, sb = silhouette(a), silhouette(b)
        pa = {tuple(p["rgba"]) for p in palette_info(a)}
        pb = {tuple(p["rgba"]) for p in palette_info(b)}
        move = None if sa["center"] is None or sb["center"] is None else np.subtract(sb["center"], sa["center"]).tolist()
        result = compare(a, b)
        result.update({"from": i - 1, "to": i, "centroid_shift": move, "area_delta": sb["area"] - sa["area"],
                       "aspect_delta": sb["aspect_ratio"] - sa["aspect_ratio"], "new_colors": len(pb - pa),
                       "removed_colors": len(pa - pb),
                       "lighting_delta": lighting(b)["contrast"] - lighting(a)["contrast"],
                       "inspect": result["fraction"] > threshold or result["silhouette_iou"] < .78})
        pairs.append(result)
    flicker = [int(np.count_nonzero(np.any(b != a, axis=-1) & np.all(a == c, axis=-1)))
               for a, b, c in zip(frames, frames[1:], frames[2:])]
    return {"pairs": pairs, "transient_pixels": flicker, "kind": "indicadores para inspeção"}
