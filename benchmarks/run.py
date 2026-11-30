"""Benchmark de CPU e comparação visual reproduzível entre métodos."""
from pathlib import Path
from statistics import median, quantiles
import argparse
import os
import platform
import time
import tracemalloc

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from pixelstudio import analysis, experiments, generation, imaging
from pixelstudio.document import Document

SEED = 42
TITLES = {"espada": "Espada", "poção": "Poção", "árvore": "Árvore"}


def conventional_source(category):
    # Arte de benchmark em grade grande, produzida por formas próprias.
    source = Image.new("RGBA", (256, 256))
    d = ImageDraw.Draw(source)
    if category == "espada":
        d.line([(34, 220), (88, 166)], fill="#2a2037", width=22)
        d.line([(34, 219), (89, 164)], fill="#9c633e", width=13)
        d.polygon([(76, 157), (108, 106), (214, 24), (220, 66), (124, 170), (107, 186)], fill="#17172b")
        d.polygon([(93, 153), (120, 112), (208, 37), (205, 66), (121, 171), (108, 170)], fill="#4578a2")
        d.polygon([(94, 150), (125, 105), (208, 39), (181, 69), (109, 166)], fill="#8bd6d8")
        d.line([(70, 139), (125, 184)], fill="#462a38", width=20)
        d.line([(67, 134), (122, 179)], fill="#d19357", width=10)
    elif category == "poção":
        d.rounded_rectangle((89, 26, 166, 100), 18, "#5a4d74", "#2a213b", 7)
        d.ellipse((51, 74, 204, 226), "#53678b", "#23233d", 8)
        d.pieslice((65, 88, 192, 214), 5, 179, fill="#a44f86")
        d.ellipse((80, 139, 179, 166), "#dc78aa")
        d.arc((60, 83, 197, 219), 184, 255, fill="#d4f4f8", width=8)
        d.rounded_rectangle((100, 27, 157, 57), 9, "#b78763", "#4a3543", 5)
    else:
        d.line([(127, 205), (141, 112)], fill="#513841", width=29)
        d.line([(123, 202), (136, 111)], fill="#8b634d", width=11)
        for x, y, r in [(122, 60, 42), (90, 92, 39), (166, 88, 38), (113, 121, 51), (175, 119, 34)]:
            d.ellipse((x-r, y-r, x+r, y+r), "#364b44", "#26353a", 4)
            d.ellipse((x-r+8, y-r+6, x+r-10, y+r-17), "#5d865c")
            d.arc((x-r+10, y-r+9, x+r-11, y+r-16), 183, 260, fill="#a6c179", width=8)
    return np.array(source.filter(ImageFilter.GaussianBlur(1.6)))


def timing(call, n):
    call()
    results = []
    for _ in range(n):
        start = time.perf_counter_ns()
        call()
        results.append((time.perf_counter_ns() - start) / 1e6)
    return {"median_ms": round(median(results), 4), "p95_ms": round(quantiles(results, n=20)[-1], 4), "samples": n}


def summary(pixels):
    result = analysis.analyze(pixels)
    measured = result["measured"]
    return {"visible": measured["visible"], "partial_alpha": measured["partial_alpha"],
            "colors": len(measured["palette"]), "contrast_oklab": round(measured["contrast"], 4),
            "isolated": result["indicators"]["isolated"],
            "components": measured["silhouette"]["components"]}


def run(output, samples=15):
    output.mkdir(parents=True, exist_ok=True)
    rows, sprites = [], []
    for size in (16, 32, 64):
        for category in TITLES:
            source = conventional_source(category)
            direct = generation.generate(category, size, size, SEED).pixels
            conventional = generation.reconstruct(source, size, size, 12, "baseline", SEED)
            structural = generation.reconstruct(source, size, size, 12, "structure", SEED)
            examples = {"direct": direct, "baseline": conventional, "structure": structural}
            for kind, pixels in examples.items():
                destination = output / f"{size}-{list(TITLES).index(category)+1}-{kind}.png"
                destination.write_bytes(imaging.png_bytes(pixels))
            rows.append({"size": size, "object": category, "metrics": {key: summary(p) for key, p in examples.items()},
                         "comparison_structure_to_baseline": analysis.compare(conventional, structural),
                         "processing": {"direct": timing(lambda: generation.generate(category, size, size, SEED), samples),
                                        "baseline": timing(lambda: generation.reconstruct(source, size, size, 12, "baseline", SEED), samples),
                                        "structure": timing(lambda: generation.reconstruct(source, size, size, 12, "structure", SEED), samples),
                                        "analysis": timing(lambda: analysis.analyze(direct), samples)}})
            sprites.append((size, category, *examples.values()))
    sprite = generation.generate("espada", 64, 64, SEED)
    document = Document(64, 64, pixels=sprite.pixels)
    color = (131, 25, 210, 255)
    batch = [(i, i, color) for i in range(64)]
    def edit():
        document.paint(batch)
        document.undo()
    edit_cost = timing(edit, samples)
    tracemalloc.start()
    report, candidates = experiments.run(sprite.pixels, {"iterations": 350, "patience": 400, "seconds": 90, "seed": SEED,
                                                           "method": "beam"}, regions=sprite.regions)
    _, memory = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    optimization = {k: report[k] for k in ("elapsed_seconds", "cpu_seconds", "best", "stop", "status", "environment")}
    optimization.update({"candidates": len(candidates), "python_peak_mib": round(memory/1024**2, 3),
                         "initial_score": candidates[0].value, "best_score": max(c.value for c in candidates)})
    result = {"seed": SEED, "platform": platform.platform(), "python": platform.python_version(),
              "processor": platform.processor(), "rows": rows, "edit_64_pixels_and_undo": edit_cost, "search": optimization}
    imaging.json_file(output / "results.json", result)
    image = Image.new("RGB", (905, 1218), "#171624")
    draw = ImageDraw.Draw(image)
    font_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    face = font_dir / "segoeui.ttf"
    face = str(face) if face.is_file() else "DejaVuSans.ttf"
    try:
        small, title = ImageFont.truetype(face, 12), ImageFont.truetype(face, 17)
    except OSError:
        small, title = ImageFont.load_default(size=12), ImageFont.load_default(size=17)
    draw.text((22, 18), "Pixel Art Intelligence Studio | Benchmark", fill="#eeeafd", font=title)
    labels = ("Grade nativa", "Redução convencional", "Reconstrução estrutural")
    for i, name in enumerate(labels):
        draw.text((133+i*250, 48), name, fill="#cbbbf8", font=small)
    sy = 72
    for size, category, *examples in sprites:
        row_height, scale = (156, 2) if size == 64 else (108, 4 if size == 16 else 2)
        draw.line((22, sy, 879, sy), fill="#393549")
        draw.text((22, sy+19), f"{size} px", fill="#eeeafd", font=small)
        draw.text((22, sy+38), TITLES[category], fill="#b3aaca", font=small)
        for i, pixels in enumerate(examples):
            left = 133 + i*250
            draw.text((left, sy+size+20), "1:1", fill="#9387a9", font=small)
            draw.text((left+80, sy+size*scale+14), f"{scale}×", fill="#9387a9", font=small)
            native = imaging.preview(pixels, 1, "xadrez").convert("RGB")
            zoom = imaging.preview(pixels, scale, "xadrez").convert("RGB")
            image.paste(native, (left, sy+11))
            image.paste(zoom, (left+80, sy+11))
        sy += row_height
    image.save(output / "comparison.png", "PNG")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("artifacts/benchmarks"))
    parser.add_argument("--samples", type=int, default=15)
    parser.add_argument("--profile", action="store_true")
    options = parser.parse_args()
    if options.samples < 2:
        parser.error("Informe pelo menos duas amostras")
    if options.profile:
        import cProfile
        options.output.mkdir(parents=True, exist_ok=True)
        profiler = cProfile.Profile()
        profiler.runcall(run, options.output, options.samples)
        profiler.dump_stats(str(options.output / "profile.pstats"))
    else:
        run(options.output, options.samples)
