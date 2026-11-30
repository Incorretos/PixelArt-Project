"""Síntese de sequências de pixels com deslocamentos inteiros e regiões protegidas."""
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from . import palette
from .document import Document, MAX_FRAMES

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


def clip_frames(document):
    current = document.current
    return [i for i, frame in enumerate(document.state.frames)
            if (frame.clip, frame.direction) == (current.clip, current.direction)]


def assemble_clip(document, clip, direction, sources, durations=None):
    """Copia poses em ordem de reprodução, com camadas e âncoras."""
    first = len(document.state.frames)
    if (not isinstance(sources, list) or not 2 <= len(sources) <= 24
            or any(type(i) is not int or not 0 <= i < first for i in sources)):
        raise ValueError("Escolha de 2 a 24 quadros de origem existentes")
    if (not isinstance(clip, str) or not clip.strip() or len(clip) > 100 or direction not in DIRECTIONS):
        raise ValueError("Nome ou direção da ação inválidos")
    clip = clip.strip()
    if any((frame.clip, frame.direction) == (clip, direction) for frame in document.state.frames):
        raise ValueError("Já existe essa ação nessa direção. Use outro nome para a nova tomada.")
    if first + len(sources) > MAX_FRAMES:
        raise ValueError("O clipe excede o limite de quadros do projeto")
    if durations is None:
        durations = [document.state.frames[i].duration for i in sources]
    if (not isinstance(durations, list) or len(durations) != len(sources)
            or any(type(ms) is not int or not 10 <= ms <= 60000 for ms in durations)):
        raise ValueError("Informe uma duração de 10 a 60.000 ms por pose")
    with document.change("Montar ação · " + clip):
        document.select(first - 1)
        for source, ms in zip(sources, durations):
            document.add_frame(True, source_frame=source)
            document.frame_settings(ms, clip, direction)
        document.select(first)
    return list(range(first, first + len(sources)))


def foot_anchor(frame, pixels):
    if "pé" in frame.anchors:
        return frame.anchors["pé"]
    return silhouette_foot(pixels)


def silhouette_foot(pixels):
    """Estima a base do maior componente visível em coordenadas nativas."""
    objects, count = ndimage.label(pixels[..., 3] > 0, structure=np.ones((3, 3), bool))
    if not count:
        return None
    subject = np.bincount(objects.ravel())[1:].argmax() + 1
    y, x = np.where(objects == subject)
    bottom = int(y.max())
    return int(np.median(x[y == bottom])), bottom


def _translate(pixels, dx, dy):
    result = np.zeros_like(pixels)
    source, target = positions(np.ones(pixels.shape[:2], bool), dx, dy)
    result[target] = pixels[source]
    return result


def _move_frame(document, dx, dy):
    frame = document.current
    if frame.locks.any() or any(layer.locked for layer in frame.layers):
        raise ValueError("Quadro protegido: desbloqueie antes de alterar a posição")
    anchors = {name: (x+dx, y+dy) for name, (x, y) in frame.anchors.items()}
    for point in anchors.values():
        document._coord(*point)
    for layer in frame.layers:
        opaque = layer.pixels[..., 3] > 0
        source, _ = positions(opaque, dx, dy)
        if len(source[0]) != np.count_nonzero(opaque):
            raise ValueError("O alinhamento cortaria pixels. Ajuste a âncora ou o quadro de referência.")
        layer.pixels = _translate(layer.pixels, dx, dy)
        if layer.mask is not None:
            layer.mask = _translate(layer.mask, dx, dy)
    frame.regions = {name: _translate(mask, dx, dy) for name, mask in frame.regions.items()}
    frame.anchors = anchors
    document._changes = True


def normalize_clip(document, align_feet=True, colors=None, contacts_only=False):
    """Usa o quadro ativo como referência para alinhar o clipe e compartilhar sua paleta."""
    if (type(align_feet) is not bool or type(contacts_only) is not bool
            or (colors is not None and (type(colors) is not int or not 1 <= colors <= 256))):
        raise ValueError("Configuração de consistência inválida")
    if contacts_only and not align_feet:
        raise ValueError("Ative o alinhamento para usar os contatos marcados.")
    if not align_feet and colors is None:
        raise ValueError("Selecione pelo menos um ajuste")
    indices = clip_frames(document)
    active, layer_index = document.state.frame, document.state.layer
    reference = document.composite()
    if contacts_only:
        target = document.current.anchors.get("apoio")
        if target is None:
            raise ValueError("Marque a âncora 'apoio' no quadro de referência.")
    else:
        target = foot_anchor(document.current, reference) if align_feet else None
    if align_feet and target is None:
        raise ValueError("O quadro de referência está vazio. Selecione um quadro com o personagem.")
    colors_used = []
    if colors is not None:
        colors_used = (document.state.palette if document.state.palette_locked else
                       [item["rgba"] for item in palette.palette_info(palette.quantize(reference, colors))])
        if not colors_used:
            raise ValueError("O quadro de referência não tem cores visíveis")
    shifts = []
    recolored = 0
    with document.change("Ajustar consistência do clipe"):
        for index in indices:
            document.select(index)
            if contacts_only:
                point = document.current.anchors.get("apoio")
            else:
                point = foot_anchor(document.current, document.composite()) if align_feet else None
            dx, dy = (target[0]-point[0], target[1]-point[1]) if point is not None else (0, 0)
            if contacts_only:
                dx = 0
            if dx or dy:
                _move_frame(document, dx, dy)
            shifts.append({"frame": index, "dx": dx, "dy": dy})
            if colors_used:
                for number, layer in enumerate(document.current.layers):
                    document.select(layer=number)
                    updated = palette.apply_palette(layer.pixels, colors_used)
                    result = document.replace(updated, atomic=True)
                    if result["blocked"]:
                        raise ValueError("A paleta proposta alteraria pixels protegidos. Reveja as travas do clipe.")
                    recolored += len(result["changed"])
        document.select(active, layer_index)
    return {"frames": indices, "shifts": shifts, "recolored": recolored, "palette": colors_used}
