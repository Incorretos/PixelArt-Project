"""Importação local de folhas de sprites e seus metadados."""
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from .document import Document, MAX_FRAMES, dimensions
from .motion import DIRECTIONS
from . import generation, palette, pose_review, prompt_composer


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


def _pixel_pivot(anchor, size):
    if (not isinstance(anchor, list) or len(anchor) != 2
            or any(type(v) not in (int, float) or not -1_000_000 <= v <= 1_000_000 for v in anchor)):
        raise ValueError("Pivô do pacote inválido")
    # Um pivô de borda precisa ser representado pelo pixel mais próximo no editor.
    return [max(0, min(side-1, math.floor(value + .5))) for side, value in zip(size, anchor)]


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
    pivot = _pixel_pivot(data["encodedAnchor"], size)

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


def _pixelfx(path, data):
    meta = data["meta"]
    effect = meta["pixelfx"]
    count = _integer(effect["frames"], 1, MAX_FRAMES)
    frames = data["frames"]
    if not isinstance(frames, list) or len(frames) != count:
        raise ValueError("O pacote PixelFX precisa conter todos os quadros na ordem de reprodução")
    size = _size(effect["frameSize"])
    pivot = _pixel_pivot(effect["pivot"], size)
    clip = effect["name"]
    sheet = _atlas(path.parent, meta["image"], (meta["size"]["w"], meta["size"]["h"]))

    def entries():
        for row in frames:
            rect = row["frame"]
            if row["rotated"] is not False or row["trimmed"] is not False:
                raise ValueError("Use a exportação PixelFX com células inteiras e sem rotação")
            if _size([rect["w"], rect["h"]]) != size:
                raise ValueError("O quadro não tem as dimensões declaradas pelo PixelFX")
            pixels = _read_rect(sheet, (rect["x"], rect["y"]), size)
            yield pixels, row["duration"], clip, "S", {"pivô": pivot}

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
        meta = data.get("meta")
        if isinstance(meta, dict) and meta.get("app") == "https://github.com/patch-gg/pixelfx":
            return _pixelfx(path, data)
    except (KeyError, TypeError, AttributeError, RecursionError) as error:
        raise ValueError("Estrutura de manifesto de animação inválida") from error
    raise ValueError("Use um manifesto PNG + JSON do estúdio, do Forge 3.0 ou do PixelFX")


def import_prompt_sheets(paths, options):
    """Converte folhas geradas na grade planejada para clipes RGBA nativos."""
    settings = prompt_composer.normalize(options)
    sheets, total = prompt_composer.plan_sheets(settings)
    if len(paths) != len(sheets):
        raise ValueError("Informe um PNG por folha, na ordem do pedido.")
    if len(set(paths)) != len(paths):
        raise ValueError("Use um PNG diferente para cada folha.")
    width, height = settings["width"], settings["height"]
    samples, frames = [], []
    sample_step = max(1, 32768 // total)
    for path, plan in zip(paths, sheets):
        sheet = _atlas(path.parent, path.name)
        columns, rows = plan["columns"], plan["rows"]
        sheet_height, sheet_width = sheet.shape[:2]
        if sheet_width < columns or sheet_height < rows:
            raise ValueError(f'A folha {plan["number"]} é menor que a grade.')
        for index, cell in enumerate(plan["cells"]):
            row, col = divmod(index, columns)
            y, bottom = round(row * sheet_height / rows), round((row + 1) * sheet_height / rows)
            x, right = round(col * sheet_width / columns), round((col + 1) * sheet_width / columns)
            source = sheet[y:bottom, x:right]
            opaque = source[..., 3] >= 160
            where = f'folha {plan["number"]}, célula {index + 1}'
            if not opaque.any():
                raise ValueError(f"Posição sem sprite em {where}.")
            if opaque[0].any() or opaque[-1].any() or opaque[:, 0].any() or opaque[:, -1].any():
                raise ValueError(f"Sprite ou fundo encosta no recorte em {where}. Revise a grade e a transparência.")
            scale = min(width / source.shape[1], height / source.shape[0])
            w, h = max(1, round(source.shape[1] * scale)), max(1, round(source.shape[0] * scale))
            prepared = source.copy()
            prepared[~opaque] = 0
            sprite = generation.reconstruct(prepared, w, h, 256)
            visual = sprite[sprite[..., 3] > 0]
            if not len(visual):
                raise ValueError(f"A resolução final apagou o sprite em {where}.")
            samples.append(visual[::max(1, math.ceil(len(visual) / sample_step))])
            native = np.zeros((height, width, 4), np.uint8)
            nx, ny = (width - w) // 2, (height - h) // 2
            native[ny:ny+h, nx:nx+w] = sprite
            frames.append((native, cell))
        for index in range(len(plan["cells"]), rows * columns):
            row, col = divmod(index, columns)
            y, bottom = round(row * sheet_height / rows), round((row + 1) * sheet_height / rows)
            x, right = round(col * sheet_width / columns), round((col + 1) * sheet_width / columns)
            if (sheet[y:bottom, x:right, 3] >= 160).any():
                raise ValueError(f'A folha {plan["number"]} tem arte numa célula que deveria estar vazia.')
    pooled = np.concatenate(samples).reshape(1, -1, 4)
    quantized = palette.quantize(pooled, settings["colors"], method="median")
    colors = [row["rgba"] for row in palette.palette_info(quantized, settings["colors"])]
    entries = ((palette.apply_palette(native, colors), cell["duration_ms"],
                prompt_composer.ACTIONS[cell["action"]][0], cell["direction"], {})
               for native, cell in frames)
    return _assemble(settings["subject"], (width, height), entries)


def prepare_prompt_sheets(paths, options):
    """Importa e identifica na grade os quadros que merecem revisão."""
    document = import_prompt_sheets(paths, options)
    sheets, _ = prompt_composer.plan_sheets(prompt_composer.normalize(options))
    report = pose_review.review(document)
    locations = ((page["number"], cell) for page in sheets for cell in range(1, len(page["cells"]) + 1))
    for row, (sheet, cell) in zip(report["frames"], locations, strict=True):
        row.update({"sheet": sheet, "cell": cell})
    return document, report
