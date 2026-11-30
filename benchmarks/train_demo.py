"""Corpus CC0 e avaliação de um modelo categórico de vizinhança."""
from pathlib import Path
import argparse

from pixelstudio import discrete, generation, imaging
from pixelstudio.knowledge import digest

TRAIN = (
    "Espada de cristal", "Espada de ferro", "Escudo de metal", "Escudo de prata",
    "Poção roxa", "Poção de vidro", "Poção vermelha", "Árvore", "Planta",
)
VALIDATE = ("Espada de cristal azul", "Escudo de metal esquerda", "Poção roxa esquerda", "Árvore esquerda")


def corpus(root, prompts, seeds, size=32):
    root.mkdir(parents=True, exist_ok=True)
    items, hashes = [], set()
    for prompt in prompts:
        for seed in seeds:
            pixels = generation.generate(prompt, size, size, seed).pixels
            signature = digest(pixels)
            if signature in hashes:
                continue
            hashes.add(signature)
            name = f"sprite-{len(items):02d}.png"
            (root / name).write_bytes(imaging.png_bytes(pixels))
            items.append({"file": name, "source": "Pixel Studio. Arte procedural original", "license": "CC0-1.0",
                          "prompt": prompt, "seed": seed, "digest": signature})
    imaging.json_file(root / "manifest.json", {"format": "pixelstudio/dataset/1", "references": items})


def run(root):
    corpus(root / "training", TRAIN, (2, 11, 15))
    corpus(root / "validation", VALIDATE, (2026,))
    return discrete.train(root / "training", root / "validation", root / "grid.json", root / "evaluation.json", 40, 42)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("artifacts/native-model"))
    args = parser.parse_args()
    run(args.output)
