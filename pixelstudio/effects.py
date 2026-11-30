"""Efeitos raster originais distribuídos em camadas editáveis."""
import math

import numpy as np
from PIL import Image, ImageDraw

from . import motion, palette

KINDS = ("Brilho", "Faíscas", "Corte")
LIGHT = (255, 249, 198, 255)
GOLD = (249, 177, 49, 255)


def _center(document, position):
    if position is not None:
        return position
    for label in ("efeito", "arma", "pivô"):
        if label in document.current.anchors:
            return document.current.anchors[label]
    y, x = np.where(document.composite()[..., 3] > 0)
    return (int(np.median(x)), int(np.median(y))) if len(x) else (document.width//2, document.height//2)


def _render(size, origin, kind, radius, phase, heading):
    image = Image.new("RGBA", size)
    draw = ImageDraw.Draw(image)
    x, y = origin
    reach = max(1, round(radius * (.35 + .65 * math.sin(math.pi * phase))))
    if kind == "Brilho":
        draw.line((x-reach, y, x+reach, y), fill=GOLD)
        draw.line((x, y-reach, x, y+reach), fill=GOLD)
        core = reach // 2
        draw.line((x-core, y, x+core, y), fill=LIGHT)
        draw.line((x, y-core, x, y+core), fill=LIGHT)
    elif kind == "Faíscas":
        for i in range(8):
            angle = i * math.tau / 8 + phase
            distance = 1 + radius * phase * (.7 + (i % 3) / 6)
            px, py = round(x + math.cos(angle)*distance), round(y + math.sin(angle)*distance)
            draw.point((px, py), fill=LIGHT if i % 2 == 0 else GOLD)
            if reach >= 4:
                draw.point((round(px - math.cos(angle)), round(py - math.sin(angle))), fill=GOLD)
    else:
        facing = math.atan2(heading[1], heading[0])
        sweep = facing + (phase - .5) * 1.7
        points = [(round(x + reach * math.cos(sweep + t/10)),
                   round(y + reach * math.sin(sweep + t/10))) for t in range(-9, 10)]
        draw.line(points, fill=GOLD, width=max(1, reach//4))
        draw.line(points[3:-3], fill=LIGHT)
    return np.array(image)


def add_effect(document, kind, radius=6, position=None, whole_clip=False):
    if kind not in KINDS or type(radius) is not int or not 2 <= radius <= 64 or type(whole_clip) is not bool:
        raise ValueError("Escolha um efeito e raio entre 2 e 64 pixels")
    if position is not None:
        if not isinstance(position, (list, tuple)) or len(position) != 2:
            raise ValueError("Informe a posição como [x,y]")
        document._coord(*position)
    active, layer = document.state.frame, document.state.layer
    indices = motion.clip_frames(document) if whole_clip else [active]
    colors = [color for color in document.state.palette if color[3] == 255]
    if document.state.palette_locked and not colors:
        raise ValueError("Inclua uma cor opaca na paleta bloqueada para criar o efeito")
    with document.change("Adicionar efeito " + kind):
        for step, index in enumerate(indices, 1):
            document.select(index, len(document.state.frames[index].layers)-1)
            origin = _center(document, position)
            pixels = _render((document.width, document.height), origin, kind, radius,
                             step/(len(indices)+1), motion.HEADING[document.current.direction])
            if not pixels[..., 3].any():
                raise ValueError("O efeito ficaria fora do quadro. Escolha outra posição ou raio.")
            if document.state.palette_locked:
                pixels = palette.apply_palette(pixels, colors)
            document.add_layer("Efeito · " + kind)
            result = document.replace(pixels, atomic=True)
            if result["blocked"]:
                raise ValueError("O efeito atingiria pixels protegidos. Escolha outra posição ou raio.")
            if index == active:
                layer = document.state.layer
        document.select(active, layer)
    return {"frames": indices, "layer": layer, "effect": kind}
