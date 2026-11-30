"""Modelo experimental de restauração categórica na grade nativa."""
from collections import Counter
from pathlib import Path
import json

import numpy as np
from scipy import ndimage

from .document import matrix
from .imaging import json_file, load_pixels
from .knowledge import digest
from .palette import nearest

FORMAT = "pixelstudio/discrete-neighborhood/1"
OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (1, 1), (-1, 1))


def dataset(directory):
    root = Path(directory).resolve(strict=True)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "pixelstudio/dataset/1" or not 1 <= len(manifest.get("references", [])) <= 400:
        raise ValueError("Use um manifesto de dataset Pixel Studio com até 400 referências")
    images = []
    for data in manifest["references"]:
        if not str(data.get("license", "")).strip() or not str(data.get("source", "")).strip():
            raise ValueError("O dataset exige proveniência e licença")
        candidate = (root / data["file"]).resolve(strict=True)
        if not candidate.is_relative_to(root):
            raise ValueError("O manifesto aponta para fora do dataset")
        pixels = load_pixels(candidate)
        if data.get("digest") and data["digest"] != digest(pixels):
            raise ValueError("A imagem difere do digest do manifesto")
        images.append(pixels)
    return images


def _pairs(labels, dy, dx):
    h, w = labels.shape
    sy, sx = slice(max(0, -dy), min(h, h-dy)), slice(max(0, -dx), min(w, w-dx))
    ty, tx = slice(max(0, dy), min(h, h+dy)), slice(max(0, dx), min(w, w+dx))
    return labels[sy, sx], labels[ty, tx]


class DiscreteGrid:
    def __init__(self, colors, transitions, prior):
        self.colors = np.array(colors, np.uint8)
        transitions, prior = np.asarray(transitions, float), np.asarray(prior, float)
        size = len(self.colors)
        if (self.colors.shape != (size, 4) or not 2 <= size <= 64
                or transitions.shape != (len(OFFSETS), size, size) or prior.shape != (size,)
                or not np.isfinite(transitions).all() or not np.isfinite(prior).all()
                or np.any(transitions < 0) or np.any(prior < 0)):
            raise ValueError("Modelo de vizinhança fora do contrato")
        baseline = (prior + .6) / (prior + .6).sum()
        self.prior = np.log(baseline)
        self.transitions = transitions
        self.counts = prior
        rows = transitions + baseline[None, None, :] * 5
        self.conditionals = np.log(rows / rows.sum(axis=2, keepdims=True))

    @classmethod
    def load(cls, path):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if raw.get("format") != FORMAT:
            raise ValueError("Formato de modelo discreto desconhecido")
        return cls(raw["palette"], raw["transitions"], raw["prior"])

    def save(self, path):
        json_file(path, {"format": FORMAT, "palette": self.colors.tolist(),
                         "transitions": self.transitions.astype(int).tolist(), "prior": self.counts.astype(int).tolist()})

    def index(self, pixels):
        labels = np.zeros(pixels.shape[:2], dtype=np.int32)
        valid = pixels[..., 3] > 0
        labels[valid] = nearest(pixels[valid, :3], self.colors[1:, :3]) + 1
        return labels

    def repair(self, pixels, mask, seed=0, rounds=4, constrained_alpha=True):
        pixels = matrix(pixels)
        visible = pixels[..., 3] > 0
        labels = self.index(pixels)
        mask = np.asarray(mask, bool)
        if mask.shape != labels.shape or not 1 <= rounds <= 32:
            raise ValueError("Máscara ou número de passos inválido")
        original_labels = labels.copy()
        labels[mask] = -1
        rng = np.random.default_rng(seed)
        unresolved = np.argwhere(mask)
        for _ in range(rounds):
            if not len(unresolved):
                break
            resolved = np.ones(len(unresolved), bool)
            for idx in rng.permutation(len(unresolved)):
                y, x = unresolved[idx]
                logp = self.prior * .35
                found = 0
                for i, (dy, dx) in enumerate(OFFSETS):
                    sy, sx = y + dy, x + dx
                    if 0 <= sy < labels.shape[0] and 0 <= sx < labels.shape[1] and labels[sy, sx] >= 0:
                        logp += self.conditionals[i, labels[sy, sx]] * (1 if i < 4 else .68)
                        found += 1
                if found:
                    if constrained_alpha:
                        logp[0 if visible[y, x] else slice(1, None)] = -np.inf
                    labels[y, x] = int(np.argmax(logp))
                else:
                    resolved[idx] = False
            unresolved = unresolved[~resolved]
        labels[labels < 0] = original_labels[labels < 0]
        result = pixels.copy()
        result[mask, :3] = self.colors[labels[mask], :3]
        if not constrained_alpha:
            result[mask, 3] = self.colors[labels[mask], 3]
        return result

    def generate(self, source):
        source = matrix(source)
        visible = source[..., 3] > 0
        count = ndimage.convolve(visible.astype(np.uint8), np.ones((3, 3), np.uint8), mode="constant") - visible
        # A inferência integrada tem escopo conservador: reparação de detalhes internos discrepantes.
        r = source[..., :3].astype(np.float32)
        mid = np.stack([ndimage.median_filter(r[..., i], size=3) for i in range(3)], axis=-1)
        target = visible & (count >= 7) & (np.linalg.norm(r - mid, axis=-1) > 122)
        return self.repair(source, target)


def fit(images, colors=20):
    if type(colors) is not int or not 2 <= colors <= 64 or not images:
        raise ValueError("Informe imagens de treino e uma paleta de 2 a 64 tokens")
    palette = Counter()
    for pixels in images:
        visible = pixels[..., 3] > 0
        values, counts = np.unique(pixels[visible, :3], return_counts=True, axis=0)
        for value, count in zip(values, counts):
            palette[tuple(value)] += int(count)
    if not palette:
        raise ValueError("Nenhum pixel visível no corpus de treino")
    rgb = [(*value, 255) for value, _ in palette.most_common(colors - 1)]
    table = [(0, 0, 0, 0), *rgb]
    length = len(table)
    transitions = np.zeros((len(OFFSETS), length, length), np.uint64)
    prior = np.zeros(length, np.uint64)
    blank = DiscreteGrid(table, transitions, prior)
    for pixels in images:
        labels = blank.index(pixels)
        prior += np.bincount(labels.ravel(), minlength=length).astype(np.uint64)
        for idx, (dy, dx) in enumerate(OFFSETS):
            center, neighbor = _pairs(labels, dy, dx)
            counts = np.bincount((neighbor * length + center).ravel(), minlength=length**2)
            transitions[idx] += counts.reshape(length, length).astype(np.uint64)
    return DiscreteGrid(table, transitions, prior)


def evaluate(model, images, seed=0, fraction=.18):
    if not .01 <= fraction <= .9 or not images:
        raise ValueError("Informe validação independente e fração de máscara entre 0,01 e 0,9")
    rng = np.random.default_rng(seed)
    rows = []
    for i, pixels in enumerate(images):
        visible = pixels[..., 3] > 0
        locations = np.argwhere(visible)
        if not len(locations):
            continue
        y, x = locations[rng.choice(len(locations), max(1, round(len(locations)*fraction)), replace=False)].T
        hidden = np.zeros(visible.shape, bool)
        hidden[y, x] = True
        ref = pixels[hidden, :3]
        corrupted = pixels.copy()
        corrupted[hidden, :3] = 0
        found = model.repair(corrupted, hidden, seed + i)[hidden, :3]
        known = visible & ~hidden
        if known.any():
            indices = ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True)
            baseline = pixels[tuple(indices[:, hidden])][:, :3]
        else:
            baseline = np.zeros_like(ref)
        rows.append({"digest": digest(pixels), "masked": len(ref),
                     "exact_model": int(np.all(found == ref, axis=-1).sum()),
                     "exact_nearest": int(np.all(baseline == ref, axis=-1).sum()),
                     "mae_model": float(np.abs(found.astype(float) - ref).mean()),
                     "mae_nearest": float(np.abs(baseline.astype(float) - ref).mean())})
    if not rows:
        raise ValueError("Nenhum pixel visível no corpus de validação")
    return {"format": FORMAT, "images": rows, "seed": seed, "mask_fraction": fraction,
            "masked": sum(row["masked"] for row in rows),
            "exact_model": sum(row["exact_model"] for row in rows),
            "exact_nearest": sum(row["exact_nearest"] for row in rows)}


def train(training, validation, model_path, report_path, colors=20, seed=0):
    training, validation = dataset(training), dataset(validation)
    training_hashes = {digest(pixels) for pixels in training}
    if any(digest(pixels) in training_hashes for pixels in validation):
        raise ValueError("Treino e validação contêm imagens duplicadas")
    model = fit(training, colors)
    report = {**evaluate(model, validation, seed), "training": len(training), "palette_size": len(model.colors),
              "training_digests": sorted(training_hashes)}
    model.save(model_path)
    json_file(report_path, report)
    return report
