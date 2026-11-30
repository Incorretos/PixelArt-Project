"""Brief, normalização e revisão de sprites candidatos."""
from dataclasses import dataclass

import numpy as np

from . import generation, palette
from .document import Document, dimensions, matrix, rgba


@dataclass(frozen=True)
class Brief:
    subject: str
    width: int
    height: int
    colors: int = 16
    view: str = ""
    lighting: str = ""
    style: str = ""

    def __post_init__(self):
        dimensions(self.width, self.height)
        if not isinstance(self.subject, str) or not self.subject.strip() or len(self.subject) > 1800:
            raise ValueError("Descreva o sprite em até 1.800 caracteres")
        if type(self.colors) is not int or not 1 <= self.colors <= 256:
            raise ValueError("Use entre 1 e 256 cores")
        if any(not isinstance(field, str) or len(field) > 160 for field in (self.view, self.lighting, self.style)):
            raise ValueError("Use até 160 caracteres por campo de direção artística")

    def prompt(self, reference=False):
        lines = [self.subject.strip()]
        for name, content in (("Perspectiva", self.view), ("Luz", self.lighting), ("Estilo", self.style)):
            if content.strip():
                lines.append(f"{name}: {content.strip()}.")
        if reference:
            lines.append("Use a referência para orientar a aparência e o estilo solicitados.")
        lines.append(f"Um único sprite isolado, legível em {self.width} × {self.height} pixels, com até "
                     f"{self.colors} cores, silhueta clara e fundo transparente. Sem texto ou moldura.")
        return "\n".join(lines)


def prepare(source, width, height, colors=16, fixed_palette=()):
    """Faz caber uma imagem no canvas nativo, preservando proporções e área transparente."""
    dimensions(width, height)
    if type(colors) is not int or not 1 <= colors <= 256:
        raise ValueError("Use entre 1 e 256 cores")
    if len(fixed_palette) > colors:
        raise ValueError("O limite de cores precisa comportar a paleta escolhida")
    visible = source[..., 3] >= 128
    y, x = np.where(visible)
    if not len(x):
        raise ValueError("A proposta está vazia na transparência binária")
    if source.shape[:2] == (height, width):
        pixels = source.copy()
        pixels[~visible] = 0
        pixels[visible, 3] = 255
    else:
        subject = source[y.min():y.max()+1, x.min():x.max()+1]
        h, w = subject.shape[:2]
        margin = 1 if min(width, height) >= 8 else 0
        scale = min((width-2*margin) / w, (height-2*margin) / h)
        w, h = max(1, round(w*scale)), max(1, round(h*scale))
        resized = generation.reconstruct(subject, w, h, colors if not fixed_palette else 256)
        if not resized[..., 3].any():
            raise ValueError("O sprite perdeu a silhueta nessa resolução")
        px, py = (width-w)//2, (height-h)//2
        pixels = np.zeros((height, width, 4), np.uint8)
        pixels[py:py+h, px:px+w] = resized
    if fixed_palette:
        colors_used = [rgba(color) for color in fixed_palette]
        if any(color[3] != 255 for color in colors_used):
            raise ValueError("Use apenas cores opacas na paleta do sprite")
        return palette.apply_palette(pixels, colors_used)
    return palette.quantize(pixels, colors)


def candidate(pixels):
    entries = palette.palette_info(pixels)
    visible = pixels[..., 3] > 0
    return {"rgba": pixels, "palette": [item["rgba"] for item in entries],
            "coverage": round(float(visible.mean()), 4), "colors": len(entries)}


def review_patch(document, patch, mask=None):
    """Valida sugestões externas e retorna apenas as alterações permitidas."""
    if not isinstance(patch, list) or len(patch) > 128:
        raise ValueError("A revisão admite até 128 pixels")
    proposed = document.active.pixels.copy()
    invalid = 0
    assigned = set()
    for entry in patch:
        try:
            if not isinstance(entry, (tuple, list)) or len(entry) != 3:
                raise ValueError("Entrada inválida")
            x, y, color = entry
            document._coord(x, y)
            if (x, y) in assigned:
                raise ValueError("Pixel repetido")
            proposed[y, x] = rgba(color)
            assigned.add((x, y))
        except (ValueError, TypeError):
            invalid += 1
    result, changed, blocked = document.permitted(proposed, mask)
    pixels = document.active.pixels.copy()
    pixels[changed] = result[changed]
    return {"rgba": pixels, "changed": Document._coordinates(changed),
            "blocked": Document._coordinates(blocked), "invalid": invalid}


def append_poses(document, frames, clip):
    """Insere poses raster aprovadas em uma única edição reversível."""
    if not 2 <= len(frames) <= 24:
        raise ValueError("Uma sequência precisa ter de 2 a 24 poses")
    if not isinstance(clip, str) or not clip.strip() or len(clip) > 100:
        raise ValueError("Informe o nome da ação em até 100 caracteres")
    first, direction = document.state.frame + 1, document.current.direction
    with document.change("Inserir poses · " + clip):
        for pixels, duration in frames:
            pixels = matrix(pixels, document.shape)
            if document.state.palette_locked:
                opaque = [c for c in document.state.palette if c[3] == 255]
                if not opaque or np.any((pixels[..., 3] > 0) & (pixels[..., 3] < 255)):
                    raise ValueError("A paleta bloqueada precisa aceitar pixels opacos")
                pixels = palette.apply_palette(pixels, opaque)
            document.add_frame(False, pixels)
            document.frame_settings(duration, clip, direction)
        document.select(first)
    return list(range(first, first+len(frames)))
