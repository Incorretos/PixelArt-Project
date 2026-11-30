"""Importação local de folhas de sprites e seus metadados."""
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from .document import Document, MAX_FRAMES, dimensions
from .motion import DIRECTIONS


def _atlas(directory, filename, expected_size=None):
    if (not isinstance(filename, str) or filename.startswith(".") or any(c in filename for c in "/\\:")
            or Path(filename).suffix.lower() != ".png"):
        raise ValueError("Use uma folha PNG na mesma pasta do manifesto")
    path = (directory / filename).resolve(strict=True)
    if path.parent != directory or path.name.startswith("."):
        raise ValueError("Folha PNG fora da pasta do manifesto")
    if not path.is_file():
        raise ValueError("Folha PNG inválida")
    with Image.open(path, formats=("PNG",)) as image:
        if image.width * image.height > 16_000_000:
            raise ValueError("Folha PNG excede 16 milhões de pixels")
        if expected_size is not None and image.size != expected_size:
            raise ValueError("As dimensões da folha PNG não correspondem à grade declarada")
        return np.array(image.convert("RGBA"))


def _integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Esperado um inteiro de {minimum} a {maximum} no manifesto")
    return value


def _size(pair):
    if not isinstance(pair, list) or len(pair) != 2:
        raise ValueError("Informe largura e altura do quadro")
    dimensions(*pair)
    return tuple(pair)


def _read_rect(sheet, rect, size):
    x, y = rect
    w, h = size
    if (type(x) is not int or type(y) is not int or min(x, y) < 0
            or x + w > sheet.shape[1] or y + h > sheet.shape[0]):
        raise ValueError("Quadro fora dos limites da folha PNG")
    return sheet[y:y+h, x:x+w].copy()


def _assemble(name, size, entries):
    document = Document(*size, name)
    frames = []
    for pixels, duration, clip, direction, anchors in entries:
        if not isinstance(clip, str) or not clip.strip() or len(clip) > 100 or direction not in DIRECTIONS:
            raise ValueError("Nome ou direção da animação inválidos")
        if not isinstance(anchors, dict) or len(anchors) > 96:
            raise ValueError("Informe até 96 âncoras nomeadas")
        for label, point in anchors.items():
            if not label.strip() or len(label) > 100 or not isinstance(point, list) or len(point) != 2:
                raise ValueError("Informe âncoras no formato {nome: [x,y]}")
            document._coord(*point)
        frame = document._frame(pixels)
        frame.duration = _integer(duration, 10, 60000)
        frame.clip, frame.direction = clip, direction
        frame.anchors = {key: tuple(point) for key, point in anchors.items()}
        frames.append(frame)
    document.state.frames = frames
    return document


def _native(path, data):
    frames = data["frames"]
    if not isinstance(frames, list) or not 1 <= len(frames) <= MAX_FRAMES:
        raise ValueError(f"A folha deve conter de 1 a {MAX_FRAMES} quadros")
    indices = [_integer(row["frame"], 0, len(frames)-1) for row in frames]
    if len(set(indices)) != len(frames):
        raise ValueError("Índices de quadros duplicados")
    ordered = sorted(zip(indices, frames))
    rect = ordered[0][1]["rect"]
    size = _size([rect["w"], rect["h"]])
    sheet = _atlas(path.parent, path.with_suffix(".png").name)

    def entries():
        for _, row in ordered:
            rect = row["rect"]
            if _size([rect["w"], rect["h"]]) != size:
                raise ValueError("Todos os quadros precisam ter a mesma resolução")
            yield (_read_rect(sheet, (rect["x"], rect["y"]), size),
                   row["duration_ms"], row["clip"], row["direction"], row["anchors"])

    return _assemble(path.stem, size, entries())


def _forge(path, data):
    count = _integer(data["frameCount"], 1, MAX_FRAMES)
    clip = data["name"]
    durations = data["durationsMs"]
    fallback = data["fallback"]
    if not isinstance(durations, list) or len(durations) != count or fallback["type"] != "png-atlas":
        raise ValueError("O pacote precisa ter uma duração por quadro e folhas PNG")
    pages = fallback["pages"]
    if not isinstance(pages, list) or not 1 <= len(pages) <= count:
        raise ValueError("Páginas PNG inválidas")
    size = _size(fallback["cellSize"])
    anchor = data["encodedAnchor"]
    if (not isinstance(anchor, list) or len(anchor) != 2
            or any(type(v) not in (int, float) or not -1_000_000 <= v <= 1_000_000 for v in anchor)):
        raise ValueError("Pivô do pacote inválido")
    # Um pivô de borda precisa ser representado pelo pixel mais próximo no editor.
    pivot = [max(0, min(side-1, math.floor(value + .5))) for side, value in zip(size, anchor)]

    def entries():
        first = 0
        for page in sorted(pages, key=lambda item: _integer(item["firstFrame"], 0, count-1)):
            if page["firstFrame"] != first:
                raise ValueError("As páginas precisam cobrir a animação em ordem e sem lacunas")
            length = _integer(page["frameCount"], 1, count-first)
            columns = _integer(page["columns"], 1, length)
            rows = (length + columns - 1) // columns
            sheet = _atlas(path.parent, page["file"], (columns*size[0], rows*size[1]))
            for i in range(length):
                row, col = divmod(i, columns)
                yield (_read_rect(sheet, (col*size[0], row*size[1]), size),
                       durations[first+i], clip, "S", {"pivô": pivot})
            first += length
        if first != count:
            raise ValueError("As páginas PNG não contêm todos os quadros")

    return _assemble(clip, size, entries())


def import_animation(path):
    path = Path(path).resolve(strict=True)
    if path.suffix.lower() != ".json":
        raise ValueError("Selecione um manifesto JSON")
    with path.open("rb") as stream:
        raw = stream.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError("O manifesto excede 1 MiB")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("O manifesto deve conter um objeto JSON")
        if data.get("format") == "pixelstudio/spritesheet/1":
            return _native(path, data)
        if data.get("schemaVersion") == "3.0":
            return _forge(path, data)
    except (KeyError, TypeError, AttributeError, RecursionError) as error:
        raise ValueError("Estrutura de manifesto de animação inválida") from error
    raise ValueError("Use um manifesto de spritesheet do estúdio ou animation.json 3.0 do Forge")
