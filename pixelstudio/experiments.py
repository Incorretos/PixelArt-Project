"""Otimização iterativa, rastreamento de candidatos e métricas separadas."""
from dataclasses import dataclass, field
from hashlib import sha256
from threading import Event
import platform
import time

import numpy as np
from PIL import __version__ as pillow_version
from scipy import __version__ as scipy_version
from scipy import ndimage

from . import analysis, generation, palette
from .document import boolean_mask, matrix

VERSION = "search/1"
METHODS = ("local", "annealing", "genetic", "beam", "pareto")
MUTATIONS = ("reflexo", "paleta", "aglomerado", "estrutura", "composição")
CRITERIA = ("silhouette", "contrast", "cleanliness", "colors", "detail", "transparency",
            "style", "structure", "lighting", "material", "originality")
WEIGHTS = dict(zip(CRITERIA, (2.5, 1.3, 1.1, .7, .7, .8, .8, .8, .35, .35, .15)))
REGIONS = {"espada": ("lâmina", "guarda", "cabo"), "poção": ("recipiente", "líquido", "rolha"),
           "árvore": ("volume", "tronco"), "personagem": ("rosto", "traje", "cabelo")}


def objective(pixels, base, regions=None, category=None, profile=None):
    visible = pixels[..., 3] > 0
    if not visible.any():
        return dict.fromkeys(CRITERIA, 0.)
    colors = len(palette.palette_info(pixels))
    base_mask = base[..., 3] > 0
    near = ndimage.convolve(visible.astype(np.uint8), analysis.CROSS.astype(np.uint8), mode="constant") - visible
    isolated = (visible & (near == 0)).sum()
    light = palette.oklab(pixels[..., :3])[..., 0]
    values = light[visible]
    contrast = float(np.percentile(values, 95) - np.percentile(values, 5))
    detail = sum(float(((a & b) & (np.abs(la - lb) > .095)).sum())
                 for a, b, la, lb in ((visible[1:], visible[:-1], light[1:], light[:-1]),
                                       (visible[:, 1:], visible[:, :-1], light[:, 1:], light[:, :-1])))
    density = detail / max(1, visible.sum() * 2)
    profile = profile or {}
    color_goal = max(2., profile.get("color_count", 12.))
    contrast_goal = profile.get("contrast", .62)
    detail_goal = profile.get("detail_density", .26)
    edge = visible & ~ndimage.binary_erosion(visible, analysis.CROSS)
    dark_edge = float((edge & (light < .45)).sum() / max(1, edge.sum()))
    expected = REGIONS.get(category, ())
    present = [float((visible & mask).sum() / max(1, mask.sum()))
               for name, mask in (regions or {}).items() if name in expected]
    structure = sum(present) / len(expected) if present else .5
    light_scores = analysis.lighting(pixels)
    desired_light = profile.get("lighting", "indeterminada")
    light_match = .5
    if desired_light != "indeterminada" and light_scores["direction"] != "indeterminada":
        light_match += .5 * light_scores["confidence"] * (1 if desired_light == light_scores["direction"] else -1)
    desired_material = profile.get("material", "indeterminado")
    material_match = .5
    if desired_material != "indeterminado":
        hypothesis = analysis.interpret(pixels, analysis.silhouette(pixels, False), light_scores)
        material_match += .5 * hypothesis["confidence"] * (1 if hypothesis["material"] == desired_material else -1)
    originality = .5
    if profile.get("descriptors"):
        distance = min(np.linalg.norm(analysis.descriptor(pixels) - known) for known in profile["descriptors"])
        originality = min(1., float(distance) / .55)
    return {"silhouette": analysis.iou(visible, base_mask),
            "contrast": max(0., 1. - abs(contrast - contrast_goal)),
            "cleanliness": float(1. - isolated / visible.sum()),
            "colors": float(min(1., color_goal / max(1, colors))),
            "detail": max(0., 1. - abs(density - detail_goal)),
            "transparency": float(1. - ((pixels[..., 3] > 0) & (pixels[..., 3] < 255)).sum() / visible.sum()),
            "style": max(0., 1. - abs(dark_edge - profile["outline_dark_fraction"])) if "outline_dark_fraction" in profile else .5,
            "structure": structure, "lighting": light_match, "material": material_match, "originality": originality}


def score(values, weights=None, bias=None):
    weights = WEIGHTS if weights is None else {**WEIGHTS, **weights}
    if any(k not in CRITERIA or not np.isfinite(v) or not 0 <= v <= 100 for k, v in weights.items()):
        raise ValueError("Pesos devem ser conhecidos e estar entre 0 e 100")
    adjusted = {k: max(0., v + (bias or {}).get(k, 0)) for k, v in weights.items()}
    denominator = sum(adjusted.values())
    if denominator <= 0:
        raise ValueError("Informe pelo menos um peso positivo")
    return float(sum(values[k] * v for k, v in adjusted.items()) / denominator)


def mutate(pixels, rng, protected=None, region=None, intensity=1, strategy=None, keep_silhouette=True):
    if type(intensity) is not int or not 1 <= intensity <= 6:
        raise ValueError("Intensidade deve estar entre 1 e 6")
    strategy = strategy or rng.choice(MUTATIONS[:4] if not keep_silhouette else MUTATIONS[:3]).item()
    if strategy not in MUTATIONS:
        raise ValueError("Mutação desconhecida")
    result = pixels.copy()
    visible = pixels[..., 3] > 0
    allowed = np.ones(visible.shape, bool) if protected is None else ~protected
    if region is not None:
        allowed &= region
    options = np.argwhere(allowed & visible)
    if not len(options):
        return result, strategy
    y, x = options[rng.integers(0, len(options))]
    color = pixels[y, x]
    yy, xx = np.ogrid[:visible.shape[0], :visible.shape[1]]
    near = (abs(yy - y) + abs(xx - x)) <= intensity
    if strategy == "paleta":
        cluster = np.all(pixels == color, axis=-1) & allowed & visible
        result[cluster, :3] = np.clip(color[:3].astype(int) + rng.integers(-6, 7, 3) * intensity, 0, 255)
    elif strategy == "estrutura" and not keep_silhouette:
        target = near & allowed & ndimage.binary_dilation(visible, analysis.CROSS) & ~visible
        if target.any() and rng.random() < .6:
            result[target] = color
        else:
            result[near & allowed & (visible & ~ndimage.binary_erosion(visible, analysis.CROSS))] = 0
    elif strategy == "aglomerado":
        links, _ = ndimage.label(np.all(pixels == color, axis=-1), analysis.SQUARE)
        target = (links == links[y, x]) & allowed
        neighbors = ndimage.binary_dilation(target, analysis.CROSS) & visible & ~target
        colors = pixels[neighbors]
        if len(colors):
            closest = palette.nearest(color[None, :3], np.unique(colors[:, :3], axis=0))[0]
            result[target, :3] = np.unique(colors[:, :3], axis=0)[closest]
    else:
        target = near & visible & allowed & (abs(yy - y) <= max(0, intensity - 2))
        delta = int(rng.choice((-14, -8, 9, 16))) * intensity
        result[target, :3] = np.clip(result[target, :3].astype(int) + delta, 0, 255)
    return result, strategy


def crossover(a, b, rng, protected=None, keep_silhouette=True):
    yy, xx = np.ogrid[:a.shape[0], :a.shape[1]]
    cut = xx >= rng.integers(0, a.shape[1]) if rng.random() < .5 else yy >= rng.integers(0, a.shape[0])
    allowed = np.broadcast_to(cut, a.shape[:2]).copy()
    if protected is not None:
        allowed &= ~protected
    if keep_silhouette:
        allowed &= (a[..., 3] > 0) == (b[..., 3] > 0)
    result = a.copy()
    result[allowed] = b[allowed]
    return result


@dataclass
class Candidate:
    id: str
    pixels: np.ndarray
    parent: str | None
    strategy: str
    metrics: dict
    value: float
    change: dict = field(default_factory=dict)
    decision: str = "proposta"
    region_names: list = field(default_factory=list)
    review: dict | None = None

    def summary(self):
        return {"id": self.id, "parent": self.parent, "strategy": self.strategy, "metrics": self.metrics,
                "score": self.value, "change": self.change, "decision": self.decision,
                "region_names": self.region_names, "review": self.review}


def evaluate(identifier, pixels, original, parent=None, strategy="original", regions=None,
             category=None, profile=None, weights=None, bias=None):
    values = objective(pixels, original, regions, category, profile)
    mask = np.any(pixels != (parent.pixels if parent else original), axis=-1)
    change = {"count": int(mask.sum()), "bbox": analysis._bbox(mask)}
    if parent:
        change["previous_metrics"] = parent.metrics
    return Candidate(identifier, pixels, parent.id if parent else None, strategy, values,
                     score(values, weights, bias), change,
                     region_names=[name for name, region in (regions or {}).items() if (mask & region).any()])


def pareto(candidates):
    values = np.array([[candidate.metrics[key] for key in CRITERIA] for candidate in candidates])
    result = []
    for i, candidate in enumerate(candidates):
        if not np.any(np.all(values >= values[i], axis=1) & np.any(values > values[i], axis=1)):
            result.append(candidate)
    return result


def run(base, config, stop=None, progress=None, regions=None, preference=None, vision=None, pixel_filter=None):
    stop = stop or Event()
    method = config.get("method", "beam")
    if method not in METHODS:
        raise ValueError("Algoritmo de busca desconhecido")
    budget, seconds = config.get("iterations", 30), config.get("seconds", 30)
    seed, intensity = config.get("seed", 0), config.get("intensity", 2)
    if type(budget) is not int or not 1 <= budget <= 500 or not 0.05 <= seconds <= 600:
        raise ValueError("Use de 1 a 500 iterações e entre 0,05 e 600 segundos")
    if type(intensity) is not int or not 1 <= intensity <= 6:
        raise ValueError("Intensidade deve estar entre 1 e 6")
    rng = np.random.default_rng(seed)
    base = matrix(base)
    memory = config.get("candidate_memory_mib", 160)
    cpu = config.get("cpu_seconds", seconds)
    if type(memory) not in (int, float) or not 1 <= memory <= 512:
        raise ValueError("Limite para matrizes candidatas deve estar entre 1 e 512 MiB")
    if type(cpu) not in (int, float) or not .05 <= cpu <= 600:
        raise ValueError("Orçamento de CPU deve estar entre 0,05 e 600 segundos")
    protect = boolean_mask(config["protected"], base.shape[:2]) if "protected" in config else np.zeros(base.shape[:2], bool)
    target = boolean_mask(config["region"], base.shape[:2]) if "region" in config else None
    keep_silhouette = config.get("keep_silhouette", True)
    color_limit = config.get("color_limit")
    if color_limit is not None and (type(color_limit) is not int or not 1 <= color_limit <= 256):
        raise ValueError("Limite de cores inválido")
    model_calls = config.get("model_calls", 0)
    if type(model_calls) is not int or not 0 <= model_calls <= 12:
        raise ValueError("Limite de chamadas inválido")
    price = config.get("model_cost_per_call")
    limit = config.get("model_budget")
    if price is not None and (type(price) not in (int, float) or not np.isfinite(price) or price < 0):
        raise ValueError("Custo estimado por chamada inválido")
    if limit is not None:
        if type(limit) not in (int, float) or not np.isfinite(limit) or limit < 0 or price is None:
            raise ValueError("Informe orçamento e custo estimado por chamada")
        if price > 0:
            model_calls = min(model_calls, int(min(model_calls, (limit + 1e-12) / price)))
    if model_calls and vision is None:
        raise ValueError("Configure um adaptador multimodal")
    setup = dict(regions=regions, category=config.get("category"), profile=config.get("style"),
                 weights=config.get("weights"), bias=preference)
    start = time.perf_counter()
    start_cpu = time.process_time()
    original = evaluate("v000", base, base, **setup)
    original.decision = "base"
    active = original
    candidates = [original]
    seen = {sha256(base.tobytes()).digest()}
    stagnant = 0
    calls_attempted = 0
    stop_reason = "iterations"
    for step in range(1, budget + 1):
        if stop.is_set() or time.perf_counter() - start >= seconds:
            stop_reason = "cancelled" if stop.is_set() else "time"
            break
        if time.process_time() - start_cpu >= cpu:
            stop_reason = "cpu"
            break
        if (step + 1) * base.nbytes > memory * 1024**2:
            stop_reason = "candidate_memory"
            break
        ranked = sorted(candidates, key=lambda c: -c.value)
        if method == "pareto":
            ranked = pareto(ranked)
        if method in ("local", "annealing"):
            parent = active
        else:
            parent = ranked[int(rng.integers(0, min(len(ranked), 5)))]
        review = None
        if step <= model_calls:
            calls_attempted += 1
            context = {"analysis": analysis.analyze(parent.pixels), "protected": np.argwhere(protect)[:, ::-1].tolist(),
                       "scope": None if target is None else np.argwhere(target)[:, ::-1].tolist(),
                       "request": config.get("instruction", ""), "preferences": config.get("preference_notes", [])}
            proposed = parent.pixels.copy()
            strategy = "revisão multimodal"
            try:
                from .models import CompatibleVision
                from dataclasses import replace
                from .document import rgba
                adapter = vision
                if isinstance(vision, CompatibleVision):
                    remaining = max(.05, seconds - (time.perf_counter() - start))
                    adapter = replace(vision, timeout=min(vision.timeout, remaining))
                review = adapter.review(config.get("instruction") or "Melhore a legibilidade nativa deste sprite.",
                                        parent.pixels, context)
                for x, y, color in review.get("patch", []):
                    if type(x) is not int or type(y) is not int or not (0 <= x < base.shape[1] and 0 <= y < base.shape[0]):
                        raise ValueError("Modelo sugeriu coordenada inválida")
                    proposed[y, x] = rgba(color)
            except (ValueError, OSError, KeyError, TypeError, IndexError) as error:
                review = {"error": str(error), "kind": "falha do adaptador"}
                proposed = parent.pixels.copy()
        elif method in ("beam", "genetic", "pareto") and step <= config.get("procedural_seeds", 0) and config.get("prompt"):
            proposed = generation.generate(config["prompt"], base.shape[1], base.shape[0], seed + step,
                                           style=config.get("style")).pixels
            strategy = "semente procedural"
        elif method == "genetic" and len(ranked) >= 3 and step % 3 == 0:
            partner = ranked[int(rng.integers(0, min(8, len(ranked))))]
            proposed = crossover(parent.pixels, partner.pixels, rng, protect, keep_silhouette)
            strategy = "recombinar " + partner.id
        else:
            proposed, strategy = mutate(parent.pixels, rng, protect, target, intensity,
                                        keep_silhouette=keep_silhouette)
        if keep_silhouette:
            altered = (proposed[..., 3] > 0) != (base[..., 3] > 0)
            proposed[altered] = base[altered]
        if color_limit:
            proposed = palette.quantize(proposed, color_limit,
                                        protected=[list(c) for c in np.unique(base[protect & (base[..., 3] > 0)], axis=0)],
                                        mask=target, seed=seed + step)
        if target is not None:
            proposed[~target] = base[~target]
        proposed[protect] = base[protect]
        if pixel_filter is not None:
            proposed = pixel_filter(proposed)
        candidate = evaluate(f"v{step:03d}", proposed, base, parent, strategy, **setup)
        candidate.review = review
        fingerprint = sha256(proposed.tobytes()).digest()
        delta = candidate.value - active.value
        temperature = max(.0005, .05 * (1 - step / budget))
        if review and review.get("kind") == "falha do adaptador":
            candidate.decision = "falha na revisão multimodal"
            stagnant += 1
        elif fingerprint in seen:
            candidate.decision = "duplicado"
            stagnant += 1
        elif candidate.value > ranked[0].value + 1e-8:
            candidate.decision = "melhora nas métricas"
            active = candidate
            stagnant = 0
        elif method == "annealing" and (delta >= 0 or rng.random() < np.exp(delta / temperature)):
            candidate.decision = "exploração por temperatura"
            active = candidate
            stagnant += 1
        else:
            candidate.decision = "alternativa" if np.isclose(candidate.value, ranked[0].value) else "abaixo do melhor valor"
            stagnant += 1
        seen.add(fingerprint)
        candidates.append(candidate)
        if progress:
            progress(step, budget, candidate.summary())
        if stagnant >= config.get("patience", 64):
            stop_reason = "stagnation"
            break
        if "target_score" in config and candidate.value >= config["target_score"]:
            stop_reason = "target"
            break
    unique = [c for c in candidates if c.decision not in ("duplicado", "falha na revisão multimodal")]
    ordered = sorted(unique, key=lambda candidate: -candidate.value)
    frontier = pareto(ordered)
    report = {"version": VERSION, "status": "cancelled" if stop.is_set() else "completed",
              "stop": "cancelled" if stop.is_set() else stop_reason, "config": config,
              "elapsed_seconds": time.perf_counter() - start, "cpu_seconds": time.process_time() - start_cpu,
              "environment": {"platform": platform.platform(), "python": platform.python_version(),
                              "processor": platform.processor(), "numpy": np.__version__, "scipy": scipy_version,
                              "pillow": pillow_version},
              "best": ordered[0].id, "ranking": [c.id for c in ordered], "pareto": [c.id for c in frontier],
              "trials": [c.summary() for c in candidates],
              "model": {"attempted_calls": calls_attempted, "allowed_calls": model_calls,
                        "estimated_spend": calls_attempted * price if price is not None else None},
              "decision_needed": len(ordered) >= 2 and abs(ordered[0].value - ordered[1].value) < .015,
              "interpretation": "Pontuações são funções das métricas configuradas. Avalie os candidatos em 1:1."}
    return report, candidates
