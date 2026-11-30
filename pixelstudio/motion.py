"""Síntese de sequências de pixels com deslocamentos inteiros e regiões protegidas."""
from dataclasses import dataclass

import numpy as np

from .document import Document

CLIPS = ("Idle", "Caminhada", "Ataque", "Magia", "Efeito", "Morte")
DIRECTIONS = ("N", "NE", "L", "SE", "S", "SO", "O", "NO")
HEADING = dict(zip(DIRECTIONS, ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))))


@dataclass
class Pose:
    pixels: np.ndarray
    duration: int
    anchors: dict
    offset: tuple[int, int]


def positions(mask, dx, dy):
    y, x = np.where(mask)
    x2, y2 = x + dx, y + dy
    valid = (x2 >= 0) & (x2 < mask.shape[1]) & (y2 >= 0) & (y2 < mask.shape[0])
    return (y[valid], x[valid]), (y2[valid], x2[valid])


def synthesize(base, clip="Idle", direction="S", count=6, duration=100, mask=None, anchors=None, protected=None):
    if clip not in CLIPS or direction not in DIRECTIONS:
        raise ValueError("Ação ou direção não reconhecida")
    if type(count) is not int or not 2 <= count <= 24 or type(duration) is not int or not 10 <= duration <= 60000:
        raise ValueError("Configure 2 a 24 frames de 10 a 60.000 ms")
    visible = base[..., 3] > 0
    if not visible.any():
        raise ValueError("Adicione pixels antes de sintetizar uma sequência")
    movable = visible if mask is None else mask & visible
    protected = np.zeros_like(visible) if protected is None else protected
    movable = movable & ~protected
    if not movable.any():
        raise ValueError("A área escolhida precisa conter pixels editáveis")
    step = max(1, min(base.shape[:2]) // 24)
    dx, dy = HEADING[direction]
    frames = []
    center = (anchors or {}).get("pivô")
    for index in range(count):
        phase = index / (count - 1 if clip in ("Ataque", "Morte", "Efeito") else count)
        x = y = 0
        keep = movable.copy()
        result = base.copy()
        if clip == "Idle":
            y = -round(step * (1 - np.cos(phase * 2*np.pi)) / 2)
        elif clip == "Caminhada":
            x = round(dx * step * np.sin(phase * 2*np.pi))
            y = round(dy * step * np.sin(phase * 2*np.pi)) - round(step * np.abs(np.sin(phase * 2*np.pi)))
        elif clip == "Ataque":
            push = round(step * np.sin(np.pi * phase) ** 4 * 3)
            x, y = dx * push, dy * push
        elif clip == "Morte":
            y = round(phase * step * 3)
            ys, xs = np.where(movable)
            if len(ys):
                boundary = int(np.percentile(ys, phase * 95))
                keep[:boundary] = False
        result[movable] = 0
        source, target = positions(keep, x, y)
        result[target] = base[source]
        if clip in ("Magia", "Efeito"):
            yy, xx = np.where(movable)
            if center is None:
                cx, cy = int(xx.mean()), int(yy.mean())
            else:
                cx, cy = center
            radius = max(1, round((1 + phase * 6) * step))
            count_points = 4 if clip == "Magia" else 7
            for slot in range(count_points):
                angle = slot * 2*np.pi / count_points + phase * np.pi
                px, py = round(cx + radius*np.cos(angle)), round(cy + radius*np.sin(angle))
                if 0 <= py < result.shape[0] and 0 <= px < result.shape[1] and not visible[py, px]:
                    result[py, px] = (185, 155, 241, 255) if (index + slot) % 2 else (229, 243, 255, 255)
        result[protected] = base[protected]
        if mask is not None:
            result[~mask] = base[~mask]
        moved_anchors = {}
        for name, point in (anchors or {}).items():
            ax, ay = point
            if movable[ay, ax]:
                ax = int(np.clip(ax + x, 0, base.shape[1] - 1))
                ay = int(np.clip(ay + y, 0, base.shape[0] - 1))
            moved_anchors[name] = (ax, ay)
        frames.append(Pose(result, duration, moved_anchors, (x, y)))
    return frames


def append_sequence(document: Document, clip, direction, count=6, duration=100, mask=None):
    native = document.active.pixels.copy()
    flags = document.current.locks != 0
    if document.active.locked:
        raise ValueError("A camada ativa está bloqueada")
    poses = synthesize(native, clip, direction, count, duration, mask, document.current.anchors, flags)
    original = document.state.frame
    regions = document.current.regions
    allowed = ~flags if mask is None else mask & ~flags
    with document.change("Gerar sequência " + clip):
        for pose in reversed(poses):
            document.select(original)
            document.add_frame(True)
            document.replace(pose.pixels, label="Construir pose")
            document.frame_settings(pose.duration, clip, direction, pose.anchors)
            for name, region in regions.items():
                _, target = positions(region & allowed, *pose.offset)
                moved = region & ~allowed
                moved[target] = True
                moved[~allowed] = region[~allowed]
                document.set_region(name, moved & (document.active.pixels[..., 3] > 0))
        document.select(original + 1)
    return list(range(original + 1, original + 1 + len(poses)))
