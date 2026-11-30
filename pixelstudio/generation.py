"""Construção procedural e reconstrução de estruturas na grade de destino."""
from dataclasses import dataclass
import re
import unicodedata

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from .analysis import CROSS, lighting
from .document import boolean_mask, dimensions, matrix, rgba
from .palette import apply_palette, quantize

VERSION = "generation/1"
MATERIALS = {
    "cristal": ("#191629", "#312859", "#454994", "#578ad1", "#72cbd9", "#d5fcf1"),
    "metal": ("#171728", "#303348", "#515674", "#8997b2", "#bdcde2", "#f4f6ef"),
    "ouro": ("#28182b", "#4b2534", "#884033", "#c66b42", "#fcb85c", "#ffeab0"),
    "prata": ("#17192b", "#32364f", "#5d6185", "#a0a9c4", "#dfe2ee", "#fff7ec"),
    "ferro": ("#171722", "#30323e", "#494754", "#6c6470", "#a19699", "#c9b7ae"),
    "madeira": ("#251825", "#47303b", "#70504a", "#996652", "#c79265", "#e2b279"),
    "pedra": ("#232030", "#3c364b", "#5c5569", "#7d7586", "#a2979e", "#c0b3b4"),
    "vidro": ("#191b39", "#343a65", "#535e9c", "#7e9dc5", "#b2dfd8", "#eeffdf"),
    "líquido": ("#241431", "#4c225c", "#7c357f", "#b14e91", "#e879a9", "#fbc6b6"),
    "tecido": ("#1d1936", "#39315f", "#5d4a8c", "#8564b2", "#ac81ca", "#dbacdc"),
    "couro": ("#241726", "#4e2734", "#773e3c", "#a65c47", "#cb8057", "#e8ad81"),
    "pele": ("#301b32", "#633244", "#a45255", "#c97864", "#efa083", "#ffccb0"),
    "pelagem": ("#221c2f", "#43314b", "#654759", "#926572", "#be928f", "#e6b7a3"),
    "folhas": ("#16272b", "#233c36", "#325140", "#4c754d", "#79a65d", "#b1cf75"),
    "fogo": ("#29172e", "#642743", "#af4047", "#e36749", "#f7a956", "#ffec9b"),
    "energia": ("#211933", "#452e6a", "#6551a4", "#917cd0", "#c3a6f0", "#f0d5ff"),
}
CATEGORIES = {
    "espada": ("espada", "sword", "lâmina"), "machado": ("machado", "axe"), "arco": ("arco", "bow"),
    "cajado": ("cajado", "staff", "varinha"), "escudo": ("escudo", "shield"), "capacete": ("capacete", "helmet"),
    "armadura": ("armadura", "armor"), "bota": ("bota", "boot"), "anel": ("anel", "ring"),
    "amuleto": ("amuleto", "amulet"), "poção": ("poção", "potion", "frasco"), "mochila": ("mochila", "bag"),
    "monstro": ("monstro", "monster", "criatura"), "npc": ("npc",), "personagem": ("personagem", "character"),
    "planta": ("planta", "plant"), "árvore": ("árvore", "tree"), "rocha": ("rocha", "pedra", "rock"),
    "parede": ("parede", "wall"), "piso": ("piso", "tile"), "decoração": ("decoração", "decor", "lanterna"),
}
DEFAULTS = {"espada": "cristal", "machado": "ferro", "arco": "madeira", "cajado": "energia", "escudo": "metal",
            "capacete": "metal", "armadura": "metal", "bota": "couro", "anel": "ouro", "amuleto": "cristal",
            "poção": "líquido", "mochila": "couro", "monstro": "folhas", "npc": "tecido", "personagem": "tecido",
            "planta": "folhas", "árvore": "folhas", "rocha": "pedra", "parede": "pedra", "piso": "pedra",
            "decoração": "fogo"}


def _normalize(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value.lower()) if not unicodedata.combining(c))


def interpret_prompt(prompt):
    normalized = _normalize(prompt)
    def found(word):
        return bool(re.search(r"\b" + re.escape(_normalize(word)) + r"(?:s|es)?\b", normalized))
    category = next((key for key, words in CATEGORIES.items() if any(found(w) for w in words)), None)
    material = next((word for word in MATERIALS if found(word) and word != "pedra"), None)
    if category is None:
        raise ValueError("Indique um tipo de sprite. Categorias: " + ", ".join(CATEGORIES))
    color = next((word for word in ("azul", "vermelho", "verde", "roxo", "rosa", "turquesa", "laranja")
                  if found(word)), None)
    return {"category": category, "material": material or DEFAULTS[category], "color": color,
            "orientation": "espelhada" if any(found(word) for word in ("espelhada", "invertida", "esquerda")) else "padrão",
            "narrow": any(found(word) for word in ("fina", "estreita", "fino", "estreito")),
            "kind": "interpretação por vocabulário procedural"}


def hex_color(color):
    return tuple(int(color[i:i+2], 16) for i in (1, 3, 5)) + (255,)


def material_ramp(material, color=None):
    ramp = [hex_color(c) for c in MATERIALS[material]]
    tints = {"azul": (100, 162, 250), "vermelho": (217, 83, 115), "verde": (100, 191, 125),
             "roxo": (163, 110, 224), "rosa": (234, 128, 195), "turquesa": (91, 214, 200),
             "laranja": (237, 141, 91)}
    if color in tints:
        tint = np.array(tints[color], float)
        for i in range(1, 5):
            base = np.array(ramp[i][:3], float)
            adjusted = tint * (base.mean() / tint.mean())
            ramp[i] = tuple(np.clip(base * .43 + adjusted * .57, 0, 255).round().astype(int)) + (255,)
    return ramp


@dataclass
class Generated:
    pixels: np.ndarray
    regions: dict[str, np.ndarray]
    config: dict


class Painter:
    def __init__(self, width, height):
        dimensions(width, height)
        self.size = width, height
        self.image = Image.new("RGBA", self.size)
        self.draw = ImageDraw.Draw(self.image)
        self.regions = {}

    def point(self, point):
        return tuple(round(max(0, min(31, v)) * (n - 1) / 31) for n, v in zip(self.size, point))

    def poly(self, points, color, region=None):
        pts = [self.point(point) for point in points]
        self.draw.polygon(pts, fill=color)
        if region:
            self._mark(region, lambda draw: draw.polygon(pts, fill=1))

    def line(self, points, color, width=1, region=None):
        pts = [self.point(point) for point in points]
        thickness = max(1, round(width * min(self.size) / 32))
        self.draw.line(pts, fill=color, width=thickness)
        if region:
            self._mark(region, lambda draw: draw.line(pts, fill=1, width=thickness))

    def oval(self, points, color, region=None):
        box = tuple(self.point(points[0]) + self.point(points[1]))
        self.draw.ellipse(box, fill=color)
        if region:
            self._mark(region, lambda draw: draw.ellipse(box, fill=1))

    def _mark(self, region, apply):
        cover = Image.new("1", self.size)
        apply(ImageDraw.Draw(cover))
        self.regions[region] = self.regions.get(region, np.zeros(self.size[::-1], bool)) | np.array(cover)


def _sword(p, c, rng, narrow):
    gold = material_ramp("ouro")
    w = int(rng.integers(0 if narrow else 1, 2 if narrow else 4))
    tip = int(rng.integers(1, 4))
    p.poly([(2, 28), (4, 24), (7, 24), (12, 18), (16, 19), (16, 22), (9, 27), (8, 30), (4, 31)], gold[0], "cabo")
    p.poly([(4, 27), (7, 25), (13, 19), (15, 21), (8, 28), (6, 30), (3, 29)], gold[2], "cabo")
    p.line([(5, 28), (11, 22)], gold[3], 2)
    p.line([(4, 28), (6, 26)], gold[4])
    p.poly([(10, 19), (12, 15), (24 - w, 6), (29, tip), (30, 7), (28, 12), (18, 24), (14, 24)], c[0], "lâmina")
    p.poly([(12, 19), (14, 15), (24 - w, 7), (29, tip + 1), (29, 8), (26, 12), (17, 22), (14, 23)], c[1], "lâmina")
    p.poly([(13, 19), (17, 14), (25 - w, 6), (29, tip + 1), (27, 8), (24, 10), (17, 20)], c[4], "fio")
    p.poly([(15, 20), (24, 11), (28, 7), (27, 10), (23, 15), (17, 22)], c[3], "centro")
    p.poly([(16, 19), (22, 12), (25, 9), (24, 12), (20, 18), (17, 21)], c[2], "centro")
    p.line([(21, 11), (26, 6), (28, tip + 2)], c[5], region="reflexos")
    p.line([(14, 18), (17, 15)], c[5], region="reflexos")
    p.poly([(8, 16), (10, 14), (13, 16), (14, 20), (18, 22), (21, 23), (21, 26), (18, 28),
            (14, 24), (12, 22), (9, 21)], gold[0], "guarda")
    p.poly([(9, 16), (11, 16), (13, 20), (16, 22), (19, 23), (20, 25), (18, 26), (15, 23),
            (12, 22), (10, 20)], gold[2], "guarda")
    p.line([(9, 16), (11, 17), (12, 19), (15, 21)], gold[4], region="guarda")
    p.line([(17, 23), (19, 24)], gold[3], region="guarda")
    p.poly([(11, 20), (13, 18), (16, 20), (16, 22), (14, 24), (11, 22)], c[0], "gema")
    p.poly([(12, 20), (13, 19), (15, 20), (15, 22), (13, 23), (12, 22)], c[3], "gema")
    p.line([(12, 21), (13, 20), (14, 20)], c[5], region="gema")


def _potion(p, c, rng):
    glass = material_ramp("vidro")
    cork = material_ramp("madeira")
    p.poly([(10, 4), (11, 2), (20, 2), (21, 4), (20, 12), (25, 16), (27, 23), (24, 28),
            (19, 30), (10, 29), (5, 26), (4, 20), (7, 15), (11, 11)], glass[0], "recipiente")
    p.poly([(12, 7), (19, 7), (19, 13), (24, 17), (26, 22), (23, 27), (18, 29), (10, 28),
            (6, 25), (5, 21), (8, 16), (12, 12)], glass[2], "vidro")
    fill = int(rng.integers(16, 20))
    p.poly([(7, fill + 2), (13, fill), (18, fill + 1), (24, fill), (25, 22), (23, 26),
            (18, 28), (10, 27), (7, 25)], c[2], "líquido")
    p.poly([(8, fill + 2), (13, fill), (18, fill + 1), (23, fill), (23, fill + 2),
            (18, fill + 3), (12, fill + 2), (8, fill + 4)], c[4], "líquido")
    p.line([(12, 9), (15, 9)], glass[5], region="reflexos")
    p.line([(10, 16), (8, 18), (7, 22)], glass[4], region="reflexos")
    p.line([(9, 18), (8, 20)], glass[5], region="reflexos")
    p.line([(19, 26), (22, 24), (23, 22)], c[1])
    p.poly([(11, 3), (20, 3), (19, 7), (12, 7)], cork[3], "rolha")
    p.line([(12, 4), (17, 4)], cork[5])


def _shield(p, c, rng):
    p.poly([(15, 1), (27, 6), (26, 18), (23, 24), (16, 30), (9, 26), (4, 19), (3, 7)], c[0], "escudo")
    p.poly([(15, 2), (26, 7), (25, 17), (22, 24), (16, 28), (10, 25), (5, 18), (4, 8)], c[2], "borda")
    p.poly([(15, 4), (24, 8), (23, 18), (16, 26), (10, 23), (7, 17), (6, 9)], c[3], "painel")
    p.poly([(15, 4), (24, 8), (23, 18), (16, 26), (17, 18)], c[1], "sombra")
    p.line([(6, 8), (15, 3), (21, 5)], c[5], region="reflexos")
    p.line([(6, 9), (6, 16), (9, 22)], c[4], region="reflexos")
    gold = material_ramp("ouro")
    gem = int(rng.integers(11, 15))
    p.poly([(15, gem - 4), (21, gem + 3), (15, gem + 12), (11, gem + 4)], gold[0], "emblema")
    p.poly([(15, gem - 2), (19, gem + 3), (15, gem + 9), (12, gem + 3)], gold[3], "emblema")
    p.line([(15, gem), (13, gem + 3)], gold[5], region="emblema")


def _organic(p, c, rng, category):
    tree = category in ("árvore", "planta")
    if tree:
        wood = material_ramp("madeira")
        p.poly([(12, 15), (17, 16), (18, 26), (22, 29), (21, 30), (11, 30), (9, 28), (13, 26)], wood[0], "tronco")
        p.line([(14, 17), (15, 25), (12, 28)], wood[2], 3, region="tronco")
    if category == "rocha":
        p.poly([(4, 22), (8, 12), (16, 6), (23, 9), (28, 19), (29, 24), (22, 28), (9, 27)], c[0], "rocha")
        p.poly([(5, 22), (9, 13), (16, 7), (23, 10), (28, 20), (27, 24), (20, 26), (10, 26)], c[2], "rocha")
        p.poly([(8, 19), (12, 12), (16, 8), (23, 11), (21, 14), (16, 15), (13, 20)], c[4], "faceta")
        p.poly([(16, 15), (21, 14), (25, 15), (27, 22), (19, 25), (13, 23)], c[1], "faceta")
        p.line([(12, 12), (17, 9), (20, 10)], c[5], region="reflexos")
        return
    petals = [(15, 7, 5), (10, 12, 6), (20, 11, 6), (24, 17, 5), (15, 19, 8), (8, 18, 5)]
    if category == "planta":
        petals = [(11, 15, 4), (20, 17, 5), (14, 21, 5)]
    if category == "monstro":
        petals = [(15, 17, 10), (8, 21, 5), (23, 21, 6), (17, 14, 5)]
    for x, y, r in petals:
        shift = int(rng.integers(-1, 2))
        p.oval(((x-r+shift, y-r), (x+r-1+shift, y+r-1)), c[0], "volume")
        p.oval(((x-r+1+shift, y-r+1), (x+r-2+shift, y+r-2)), c[2], "volume")
        p.oval(((x-r+1+shift, y-r+1), (x+1+shift, y+1)), c[3], "luz")
        p.line([(x-r+3+shift, y-r+3), (x-1+shift, y-r+2)], c[4], region="reflexos")
    if category == "monstro":
        for x in (12, 19):
            p.oval(((x, 17), (x+3, 20)), c[0], "olhos")
            p.line([(x, 17), (x+1, 17)], c[5], region="olhos")
    if category == "planta":
        flower = material_ramp("líquido")
        p.line([(15, 18), (16, 8)], c[3], 2, "caule")
        for x, y in ((13, 9), (15, 5), (17, 9), (15, 11)):
            p.oval(((x - 2, y - 2), (x + 3, y + 3)), flower[0], "flor")
            p.oval(((x - 1, y - 1), (x + 2, y + 2)), flower[4], "flor")
        p.oval(((15, 8), (17, 11)), material_ramp("ouro")[5], "flor")


def _gear(p, c, rng, category):
    wood = material_ramp("madeira")
    gold = material_ramp("ouro")
    if category in ("cajado", "machado", "arco"):
        if category == "arco":
            p.line([(8, 27), (24, 8)], c[4], 1, "corda")
            curve = [(8, 27), (4, 24), (8, 16), (9, 10), (17, 8), (24, 8), (26, 5)]
            p.line(curve, c[0], 5, "arco")
            p.line(curve, c[3], 2, "arco")
            p.line([(7, 20), (9, 16), (10, 11), (16, 9)], c[5], 1, "reflexos")
            return
        shaft = [(4, 28), (13, 19), (23, 9)]
        p.line(shaft, wood[0], 5, "cabo")
        p.line(shaft, wood[2], 3, "cabo")
        p.line([(5, 27), (16, 16), (22, 10)], wood[4], 1, "cabo")
        p.line([(4, 28), (6, 26)], gold[4], 2, "ferragem")
        if category == "machado":
            p.poly([(15, 12), (15, 7), (21, 3), (28, 2), (29, 6), (29, 12), (26, 17),
                    (21, 17), (19, 13)], c[0], "lâmina")
            p.poly([(16, 10), (19, 6), (27, 3), (28, 6), (27, 12), (25, 15), (22, 16), (20, 12)], c[3], "lâmina")
            p.line([(27, 4), (27, 8), (26, 12), (24, 15)], c[5], region="reflexos")
        else:
            p.poly([(19, 5), (24, 1), (28, 2), (30, 7), (27, 12), (21, 14), (18, 10)], c[0], "cristal")
            p.poly([(20, 5), (24, 2), (27, 3), (29, 7), (26, 11), (21, 13), (19, 9)], c[2], "cristal")
            p.poly([(20, 6), (24, 3), (27, 4), (25, 8), (20, 9)], c[4], "cristal")
            p.line([(21, 6), (24, 4), (25, 4)], c[5], region="reflexos")
            p.line([(19, 12), (21, 12), (23, 11)], gold[4], 2, "ferragem")
        return
    if category in ("anel", "amuleto"):
        p.oval(((6, 10), (25, 27)), c[0], "aro")
        p.oval(((7, 10), (24, 26)), c[3], "aro")
        p.oval(((10, 13), (21, 23)), (0, 0, 0, 0))
        p.line([(8, 20), (8, 16), (11, 13)], c[5], region="reflexos")
        gem = material_ramp("cristal" if category == "anel" else "energia")
        p.poly([(10, 10), (12, 5), (20, 5), (22, 10), (17, 16), (15, 16)], gem[0], "gema")
        p.poly([(11, 10), (13, 6), (19, 6), (21, 10), (16, 15)], gem[3], "gema")
        p.line([(12, 10), (14, 7), (18, 7)], gem[5], region="reflexos")
        return
    shapes = {
        "capacete": ([(7, 26), (5, 17), (7, 9), (13, 5), (21, 6), (26, 11), (26, 24), (21, 27), (10, 28)],
                     [(7, 20), (9, 11), (14, 7), (21, 8), (24, 12), (21, 16), (13, 16), (12, 24)]),
        "armadura": ([(3, 12), (6, 7), (13, 6), (15, 11), (19, 10), (21, 6), (27, 8), (29, 14), (24, 18), (23, 27), (8, 27), (8, 18)],
                     [(6, 12), (8, 9), (12, 9), (15, 13), (19, 12), (23, 8), (26, 11), (22, 17), (19, 21), (10, 18)]),
        "bota": ([(8, 5), (21, 5), (22, 18), (25, 21), (27, 26), (24, 29), (7, 28), (5, 24), (8, 19)],
                 [(9, 6), (20, 6), (19, 13), (17, 18), (9, 22), (7, 24), (11, 25), (17, 21), (20, 19), (20, 11)]),
        "mochila": ([(7, 11), (10, 7), (12, 3), (20, 3), (22, 7), (25, 10), (27, 23), (24, 28), (9, 29), (5, 25)],
                    [(7, 13), (10, 8), (21, 8), (24, 12), (23, 16), (16, 19), (8, 17)]),
    }
    outer, inner = shapes[category]
    p.poly(outer, c[0], category)
    offset = np.asarray(outer, float)
    outline = [(float(x), float(y)) for x, y in ((offset - offset.mean(axis=0)) * .865 + offset.mean(axis=0))]
    p.poly(outline, c[2], "sombra")
    p.poly(inner, c[3], "superfície")
    p.line(inner[:4], c[4], region="reflexos")
    if category == "capacete":
        p.poly([(9, 19), (14, 17), (23, 17), (24, 19), (21, 21), (13, 21)], c[0], "viseira")
        p.line([(15, 18), (22, 18)], c[5], region="viseira")
    if category in ("mochila", "armadura"):
        p.line([(9, 22), (23, 21)], c[1], 2, "cinto")
        p.oval(((14, 19), (18, 23)), gold[4], "fivela")


def _character(p, c, rng):
    skin = material_ramp("pele")
    wood = material_ramp("madeira")
    p.poly([(11, 6), (14, 3), (19, 3), (22, 7), (22, 13), (25, 16), (26, 22),
            (22, 24), (22, 29), (16, 29), (15, 26), (14, 29), (8, 29), (8, 24), (5, 22),
            (7, 16), (11, 13)], c[0], "personagem")
    p.poly([(11, 15), (19, 14), (23, 17), (23, 22), (20, 23), (19, 28), (17, 28),
            (15, 24), (13, 24), (12, 27), (9, 27), (10, 22), (7, 21), (9, 17)], c[3], "traje")
    p.oval(((11, 5), (21, 15)), skin[3], "rosto")
    p.poly([(10, 7), (13, 4), (19, 4), (22, 8), (19, 10), (18, 8), (12, 10)], wood[1], "cabelo")
    p.line([(13, 6), (16, 5), (19, 6)], wood[3], region="cabelo")
    for x in (13, 19):
        p.line([(x, 11), (x, 12)], c[0], region="olhos")
    p.line([(11, 18), (14, 16), (18, 16)], c[4], region="traje")
    p.line([(11, 22), (20, 22)], wood[1], region="traje")


def _environment(p, c, rng, category):
    if category == "decoração":
        p.poly([(14, 1), (17, 1), (20, 6), (22, 10), (26, 24), (23, 29), (8, 29), (5, 24), (9, 10), (12, 6)], c[0], "lanterna")
        p.poly([(10, 12), (21, 12), (24, 24), (22, 27), (9, 27), (7, 24)], c[2], "vidro")
        p.poly([(12, 24), (10, 21), (15, 14), (17, 18), (20, 20), (19, 24)], c[4], "chama")
        p.line([(15, 22), (15, 19), (16, 20)], c[5], region="chama")
        p.line([(12, 9), (15, 6), (19, 8)], c[4], region="armação")
    else:
        p.poly([(1, 3), (29, 3), (30, 29), (1, 29)], c[0], category)
        for row, y in enumerate(range(4, 29, 6)):
            for x in range(2 - (row % 2) * 5, 29, 10):
                end = min(x + 8, 29)
                start = max(x, 2)
                body = c[int(rng.integers(2, 4))]
                p.poly([(start, y), (end, y), (end, y + 4), (start, y + 4)], body, "blocos")
                p.line([(start, y), (end, y)], c[4] if category == "parede" else c[3], region="luz")


def cellular(mask, steps=3, birth=(5, 6, 7, 8), survive=(3, 4, 5, 6, 7, 8)):
    if type(steps) is not int or not 0 <= steps <= 64:
        raise ValueError("Quantidade de passos inválida")
    mask = np.asarray(mask, bool).copy()
    kernel = np.ones((3, 3), int)
    kernel[1, 1] = 0
    for _ in range(steps):
        n = ndimage.convolve(mask.astype(int), kernel, mode="constant")
        mask = np.where(mask, np.isin(n, survive), np.isin(n, birth))
    return mask


def _condition_style(pixels, regions, style):
    if not style or not (pixels[..., 3] > 0).any():
        return pixels, regions
    ratios = style.get("aspect_ratio")
    from .analysis import silhouette
    x0, y0, x1, y1 = silhouette(pixels, False)["bbox"]
    width = pixels.shape[1]
    if ratios and np.isfinite(ratios):
        desired = int(np.clip(round((y1-y0) * ratios), max(1, round((x1-x0)*.82)),
                              min(width, round((x1-x0)*1.18))))
        if desired != x1-x0:
            left = int(np.clip((x0+x1-desired)//2, 0, width-desired))
            columns = np.clip(((np.arange(desired) + .5) * (x1-x0) / desired).astype(int), 0, x1-x0-1) + x0
            def reshape(data):
                result = np.zeros_like(data)
                result[:, left:left + desired] = data[:, columns]
                return result
            pixels, regions = reshape(pixels), {key: reshape(mask) for key, mask in regions.items()}
    lights = {"superior esquerda": (-1, -1), "superior direita": (1, -1), "superior": (0, -1),
              "esquerda": (-1, 0), "direita": (1, 0), "inferior esquerda": (-1, 1),
              "inferior direita": (1, 1), "inferior": (0, 1)}
    direction = lights.get(style.get("lighting"))
    if direction:
        y, x = np.mgrid[-1.:1.:complex(0, pixels.shape[0]), -1.:1.:complex(0, pixels.shape[1])]
        amounts = 1. + (x*direction[0] + y*direction[1]) * .07
        valid = pixels[..., 3] > 0
        pixels[valid, :3] = np.clip(pixels[valid, :3] * amounts[valid, None], 0, 255).round().astype(np.uint8)
    return pixels, regions


def generate(prompt, width=32, height=32, seed=0, colors=None, constraints=None, style=None):
    config = interpret_prompt(prompt)
    category = config["category"]
    ramp = material_ramp(config["material"], config["color"])
    p = Painter(width, height)
    rng = np.random.default_rng(seed)
    if category == "espada":
        _sword(p, ramp, rng, config["narrow"])
    elif category == "poção":
        _potion(p, ramp, rng)
    elif category == "escudo":
        _shield(p, ramp, rng)
    elif category in ("monstro", "árvore", "planta", "rocha"):
        _organic(p, ramp, rng, category)
    elif category in ("personagem", "npc"):
        _character(p, ramp, rng)
    elif category in ("piso", "parede", "decoração"):
        _environment(p, ramp, rng, category)
    else:
        _gear(p, ramp, rng, category)
    pixels = np.array(p.image)
    regions = p.regions
    if config["orientation"] == "espelhada":
        pixels = pixels[:, ::-1].copy()
        regions = {name: mask[:, ::-1].copy() for name, mask in regions.items()}
    pixels, regions = _condition_style(pixels, regions, style)
    colors = colors or (style or {}).get("palette")
    if colors:
        pixels = apply_palette(pixels, colors)
    constraints = constraints or {}
    if "skeleton" in constraints:
        skeleton = boolean_mask(constraints["skeleton"], pixels.shape[:2])
        pixels[skeleton & (pixels[..., 3] == 0)] = ramp[2]
        regions["esqueleto"] = skeleton
    if "silhouette" in constraints:
        mask = boolean_mask(constraints["silhouette"], pixels.shape[:2])
        missing = mask & (pixels[..., 3] == 0)
        if missing.any():
            existing = pixels[..., 3] > 0
            closest = ndimage.distance_transform_edt(~existing, return_distances=False, return_indices=True)
            pixels[missing] = pixels[tuple(closest[:, missing])] if existing.any() else ramp[3]
        pixels[~mask] = 0
    for name, data in constraints.get("materials", {}).items():
        mask = boolean_mask(data, pixels.shape[:2])
        if name not in MATERIALS:
            raise ValueError("Material desconhecido: " + name)
        pixels = apply_palette(pixels, material_ramp(name), mask)
        regions[name] = mask
    for name, data in constraints.get("regions", {}).items():
        regions[name] = boolean_mask(data, pixels.shape[:2])
    if "light_map" in constraints:
        light = np.asarray(constraints["light_map"], float)
        if light.shape != pixels.shape[:2] or not np.all(np.isfinite(light)) or np.any((light < 0) | (light > 1)):
            raise ValueError("O mapa de luz deve conter valores de 0 a 1 na resolução nativa")
        valid = pixels[..., 3] > 0
        pixels[valid, :3] = np.clip(pixels[valid, :3] * (.65 + light[valid, None] * .65), 0, 255).astype(np.uint8)
    if "protected" in constraints:
        mask = boolean_mask(constraints["protected"], pixels.shape[:2])
        previous = matrix(constraints.get("original"), pixels.shape)
        pixels[mask] = previous[mask]
    visible = pixels[..., 3] > 0
    regions = {name: mask & visible for name, mask in regions.items()}
    return Generated(pixels, regions, {"seed": seed, "prompt": prompt, **config})


def reconstruct(source, width, height, colors=12, mode="structure", seed=0):
    dimensions(width, height)
    if mode not in ("structure", "baseline"):
        raise ValueError("Reconstrução: use structure ou baseline")
    image = Image.fromarray(source)
    if mode == "baseline":
        return quantize(np.array(image.resize((width, height), Image.Resampling.BILINEAR)),
                        colors, "median", seed=seed)
    occupancy = np.array(image.getchannel("A").resize((width, height), Image.Resampling.BOX))
    binary = occupancy >= 100
    peaks = np.array(image.getchannel("A").resize((width, height), Image.Resampling.NEAREST)) >= 220
    binary |= peaks & (occupancy >= 40)
    rgb = np.array(image.resize((width, height), Image.Resampling.BOX))
    rgb[~binary] = 0
    rgb[binary, 3] = 255
    if not binary.any():
        return rgb
    edge = binary & ~ndimage.binary_erosion(binary, CROSS)
    lights = lighting(rgb)
    highlight = lights["highlight"] & ~edge
    sampled = rgb[highlight]
    protected = ()
    if len(sampled) and colors > 2:
        brightest = sampled[sampled[:, :3].sum(axis=1).argmax()]
        protected = (brightest.tolist(),)
    result = quantize(rgb, colors, protected=protected, seed=seed)
    return result
