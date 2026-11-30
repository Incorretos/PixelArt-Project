"""Poses locais por articulação de camadas com amostragem discreta."""
import math

import numpy as np
from PIL import Image

from .document import MAX_FRAMES

SLOTS = {"Idle": ("tronco",), "Caminhada": ("perna esquerda", "perna direita"), "Ataque": ("arma",)}


def _transform(raster, pivot, angle, offset, visible=False):
    h, w = raster.shape[:2]
    pad = max(w, h)
    source = Image.fromarray(raster)
    canvas = Image.new(source.mode, (w+2*pad, h+2*pad))
    canvas.paste(source, (pad, pad))
    result = canvas.rotate(angle, Image.Resampling.NEAREST, center=(pivot[0]+pad+.5, pivot[1]+pad+.5),
                           translate=offset)
    if visible:
        bounds = result.getchannel("A").getbbox()
        if bounds is None or bounds[0] < pad or bounds[1] < pad or bounds[2] > pad+w or bounds[3] > pad+h:
            raise ValueError("Uma pose sairia do canvas. Ajuste a articulação ou use mais espaço.")
    return np.array(result.crop((pad, pad, pad+w, pad+h)))


def append_rig(document, action, parts, count=6, duration=100):
    if (action not in SLOTS or not isinstance(parts, dict) or set(parts) != set(SLOTS[action])
            or any(type(i) is not int or not 0 <= i < len(document.current.layers) for i in parts.values())
            or len(set(parts.values())) != len(parts)):
        raise ValueError("Associe cada parte da ação a uma camada diferente")
    if type(count) is not int or not 4 <= count <= 16 or len(document.state.frames) + count > MAX_FRAMES:
        raise ValueError("Use de 4 a 16 poses dentro do limite do projeto")
    if type(duration) is not int or not 10 <= duration <= 60000:
        raise ValueError("Use uma duração de 10 a 60.000 ms")
    base = document.current
    if any(base.layers[i].locked for i in parts.values()):
        raise ValueError("As camadas móveis precisam estar desbloqueadas")
    pivots = {}
    for slot, i in parts.items():
        y, x = np.where(base.layers[i].pixels[..., 3] > 0)
        if not len(x):
            raise ValueError("Cada camada articulada precisa conter pixels")
        upper = y <= y.min() + max(1, int((y.max() - y.min()) / 4))
        pivots[slot] = base.anchors.get(slot, (int(np.median(x[upper])), int(y.min())))
    original, layer = document.state.frame, document.state.layer
    sign = -1 if base.direction in ("O", "NO", "SO") else 1
    poses = []
    for step in range(count):
        phase = step / (count-1 if action == "Ataque" else count)
        wave = math.sin(math.tau*phase)
        if action == "Ataque":
            angle = round(sign * float(np.interp(phase, (0, .25, .55, .75, 1), (0, 34, -48, -24, 0))))
            transforms = {"arma": (angle, (0, 0))}
        elif action == "Caminhada":
            angle = round(26 * wave)
            transforms = {"perna esquerda": (angle, (0, 0)), "perna direita": (-angle, (0, 0))}
        else:
            transforms = {"tronco": (0, (0, -round((1-math.cos(math.tau*phase)) / 2)))}
        poses.append(transforms)
    with document.change("Criar poses articuladas · " + action):
        for transforms in reversed(poses):
            document.select(original)
            document.add_frame(True)
            anchors = dict(base.anchors)
            for slot, (angle, offset) in transforms.items():
                index, pivot = parts[slot], pivots[slot]
                document.select(layer=index)
                source = base.layers[index]
                painted = _transform(source.pixels, pivot, angle, offset, visible=True)
                result = document.replace(painted, atomic=True)
                if result["blocked"]:
                    raise ValueError("A pose alteraria pixels protegidos ou usaria cores fora da paleta.")
                if source.mask is not None:
                    mask = _transform(source.mask.astype(np.uint8), pivot, angle, offset)
                    document.layer_settings(mask=mask.astype(bool))
                if slot in base.regions:
                    region = _transform(base.regions[slot].astype(np.uint8), pivot, angle, offset)
                    document.set_region(slot, region.astype(bool))
                anchors[slot] = (pivot[0]+offset[0], pivot[1]+offset[1])
            document.frame_settings(duration, action, base.direction, anchors)
        document.select(original+1, layer)
    return list(range(original+1, original+1+count))
