"""Efeitos raster originais distribuídos em camadas editáveis."""
import math

import numpy as np
from PIL import Image, ImageDraw

from . import motion, palette
from .document import rgba

KINDS = ("Brilho", "Faíscas", "Corte", "Impacto", "Poeira", "Chama")
LIGHT = (255, 249, 198, 255)
GOLD = (249, 177, 49, 255)


def _center(document, position=None, frame=None):
    if position is not None:
        return position
    frame = document.state.frame if frame is None else frame
    for label in ("efeito", "arma", "pivô"):
        if label in document.state.frames[frame].anchors:
            return document.state.frames[frame].anchors[label]
    y, x = np.where(document.composite(frame)[..., 3] > 0)
    return (int(np.median(x)), int(np.median(y))) if len(x) else (document.width//2, document.height//2)


def _render(size, origin, kind, radius, phase, heading, color=None):
    image = Image.new("RGBA", size)
    draw = ImageDraw.Draw(image)
    x, y = origin
    ink = color or {"Impacto": (246, 150, 72, 255), "Poeira": (176, 136, 104, 255),
                    "Chama": (246, 108, 44, 255)}.get(kind, GOLD)
    shine = tuple((value + 510) // 3 for value in ink[:3]) + (255,) if color else LIGHT
    shade = tuple(round(value * .55) for value in ink[:3]) + (255,)
    reach = max(1, round(radius * (.35 + .65 * math.sin(math.pi * phase))))
    if kind == "Brilho":
        draw.line((x-reach, y, x+reach, y), fill=ink)
        draw.line((x, y-reach, x, y+reach), fill=ink)
        core = reach // 2
        draw.line((x-core, y, x+core, y), fill=shine)
        draw.line((x, y-core, x, y+core), fill=shine)
    elif kind == "Faíscas":
        for i in range(8):
            angle = i * math.tau / 8 + phase
            distance = 1 + radius * phase * (.7 + (i % 3) / 6)
            px, py = round(x + math.cos(angle)*distance), round(y + math.sin(angle)*distance)
            draw.point((px, py), fill=shine if i % 2 == 0 else ink)
            if reach >= 4:
                draw.point((round(px - math.cos(angle)), round(py - math.sin(angle))), fill=ink)
    elif kind == "Corte":
        facing = math.atan2(heading[1], heading[0])
        sweep = facing + (phase - .5) * 1.7
        points = [(round(x + reach * math.cos(sweep + t/10)),
                   round(y + reach * math.sin(sweep + t/10))) for t in range(-9, 10)]
        draw.line(points, fill=ink, width=max(1, reach//4))
        draw.line(points[3:-3], fill=shine)
    elif kind == "Impacto":
        distance = radius * (.3 + .7 * phase)
        for i in range(7):
            angle = i * math.tau / 7 + .18
            dx, dy = math.cos(angle), math.sin(angle)
            near = distance * min(.92, phase * 1.25)
            draw.line((round(x + dx * near), round(y + dy * near),
                       round(x + dx * distance), round(y + dy * distance)),
                      fill=shine if phase < .32 else ink, width=1 if phase > .4 else max(1, radius//5))
        if phase < .38:
            core = max(1, round(radius * (.38 - phase)))
            draw.polygon([(x-core, y), (x, y-core), (x+core, y), (x, y+core)], fill=shine)
    elif kind == "Poeira":
        for i in (-3, -2, -1, 1, 2, 3):
            px = round(x + radius * (.18 + .8 * phase) * i / 3)
            py = y - round(radius * phase * (.18 + .07 * abs(i)))
            puff = max(0, round(radius * (.27 - .25 * phase) * (1.16 - abs(i) * .11)))
            if puff:
                draw.ellipse((px-puff, py-puff, px+puff, py+puff), fill=shade)
            else:
                draw.point((px, py), fill=ink)
            if puff > 1:
                draw.line((px-puff+1, py-1, px+puff-1, py-1), fill=ink)
    else:
        height = max(2, round(radius * (.50 + .50 * math.sin(math.pi * phase))))
        half = max(1, radius // 3)
        tip = round(half * math.sin(phase * math.tau))
        draw.polygon([(x-half, y), (x-half-1, y-height//2), (x+tip, y-height),
                      (x+1, y-height//2), (x+half, y-height*3//4), (x+half+1, y-1),
                      (x+half//2, y+1)], fill=shade)
        draw.polygon([(x-half+1, y-1), (x+tip, y-max(1, height*2//3)),
                      (x+half, y-1), (x, y+1)], fill=ink)
        if height >= 4:
            draw.polygon([(x-1, y), (x, y-height//3), (x+1, y-1)], fill=shine)
    return np.array(image)


def _check_effect(kind, radius):
    if kind not in KINDS or type(radius) is not int or not 2 <= radius <= 64:
        raise ValueError("Escolha um efeito e raio entre 2 e 64 pixels")


def _paint(document, kind, radius, frame, origin, phase, color=None):
    pixels = _render((document.width, document.height), origin, kind, radius, phase,
                     motion.HEADING[document.state.frames[frame].direction], color)
    if not pixels[..., 3].any():
        raise ValueError("O efeito ficaria fora do quadro. Escolha outra posição ou raio.")
    if not document.state.palette_locked:
        return pixels
    colors = [color for color in document.state.palette if color[3] == 255]
    if not colors:
        raise ValueError("Inclua uma cor opaca na paleta bloqueada para criar o efeito")
    return palette.apply_palette(pixels, colors)


def _apply(document, kind, entries):
    active, layer = document.state.frame, document.state.layer
    with document.change("Adicionar efeito " + kind):
        for index, pixels in entries:
            document.select(index, len(document.state.frames[index].layers)-1)
            document.add_layer("Efeito · " + kind)
            result = document.replace(pixels, atomic=True)
            if result["blocked"]:
                raise ValueError("O efeito atingiria pixels protegidos. Escolha outra posição ou raio.")
            if index == active:
                layer = document.state.layer
        document.select(active, layer)
    return {"frames": [index for index, _ in entries], "layer": layer, "effect": kind}


def add_effect(document, kind, radius=6, position=None, whole_clip=False):
    _check_effect(kind, radius)
    if type(whole_clip) is not bool:
        raise ValueError("Indique se o efeito vale para toda a ação")
    if position is not None:
        if not isinstance(position, (list, tuple)) or len(position) != 2:
            raise ValueError("Informe a posição como [x,y]")
        document._coord(*position)
    indices = motion.clip_frames(document) if whole_clip else [document.state.frame]
    entries = [(index, _paint(document, kind, radius, index, _center(document, position, index),
                              step / (len(indices) + 1))) for step, index in enumerate(indices, 1)]
    return _apply(document, kind, entries)


def clip_effect_frames(document, kind, start_frame, duration_ms, radius=6, anchor=None, color=None):
    """Amostra o efeito nas durações do clipe a partir do quadro de contato."""
    _check_effect(kind, radius)
    indices = motion.clip_frames(document)
    if type(start_frame) is not int or start_frame not in indices:
        raise ValueError("O início precisa ser um quadro da ação e direção atuais")
    if type(duration_ms) is not int or not 10 <= duration_ms <= 10000:
        raise ValueError("Escolha uma duração entre 10 e 10.000 ms")
    if anchor is not None and (not isinstance(anchor, str) or not anchor.strip() or len(anchor) > 100):
        raise ValueError("Informe o nome de uma âncora")
    if color is not None:
        color = rgba(color)
        if color[3] != 255:
            raise ValueError("Use uma cor opaca para o efeito")
    entries = []
    elapsed = 0
    for index in indices[indices.index(start_frame):]:
        frame = document.state.frames[index]
        if anchor is not None and anchor not in frame.anchors:
            raise ValueError(f'Falta a âncora "{anchor}" no quadro {index}')
        origin = frame.anchors[anchor] if anchor is not None else _center(document, frame=index)
        phase = (elapsed + min(frame.duration, duration_ms - elapsed) / 2) / duration_ms
        entries.append((index, _paint(document, kind, radius, index, origin, phase, color)))
        elapsed += frame.duration
        if elapsed >= duration_ms:
            break
    return entries


def add_clip_effect(document, kind, start_frame, duration_ms, radius=6, anchor=None, color=None):
    entries = clip_effect_frames(document, kind, start_frame, duration_ms, radius, anchor, color)
    return _apply(document, kind, entries)
