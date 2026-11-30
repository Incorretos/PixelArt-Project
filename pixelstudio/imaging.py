"""Persistência versionada, composição contextual e exportação de sprites."""
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
import base64
import json
import os
import zipfile

import numpy as np
from PIL import Image, ImageDraw

from .document import Document, Frame, Layer, MAX_FRAMES, MAX_LAYERS, State, dimensions, rgba

SCALES = (1, 2, 4, 8, 16, 32)
BACKGROUNDS = ("transparente", "xadrez", "branco", "preto", "cinza", "inventário", "floresta", "pedra", "loja")
FORMAT = "pixelstudio/1"
RASTER_FORMATS = ("PNG", "WEBP", "GIF", "BMP", "JPEG", "ICO", "TIFF", "TGA")


@contextmanager
def atomic_file(path):
    target = Path(path)
    with NamedTemporaryFile(dir=target.parent, prefix=".pixelstudio-", suffix=".tmp", delete=False) as temporary:
        name = temporary.name
    try:
        yield Path(name)
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


def png_bytes(pixels):
    out = BytesIO()
    Image.fromarray(pixels).save(out, format="PNG")
    return out.getvalue()


def load_pixels(path, native=True):
    with Image.open(path, formats=RASTER_FORMATS) as image:
        if native:
            dimensions(*image.size)
        elif image.width * image.height > 16_000_000:
            raise ValueError("Imagem de origem excede 16 milhões de pixels")
        return np.array(image.convert("RGBA"))


def _background(size, mode):
    width, height = size
    if mode.startswith("#") or mode in ("branco", "preto", "cinza"):
        return Image.new("RGBA", size, {"branco": "#ffffff", "preto": "#000000", "cinza": "#787880"}.get(mode, mode))
    if mode not in BACKGROUNDS:
        raise ValueError("Fundo desconhecido")
    if mode == "transparente":
        return Image.new("RGBA", size)
    image = Image.new("RGBA", size, "#242536")
    draw = ImageDraw.Draw(image)
    if mode == "xadrez":
        for y in range(0, height, 4):
            for x in range(0, width, 4):
                if (x // 4 + y // 4) % 2:
                    draw.rectangle((x, y, x + 3, y + 3), fill="#303246")
    elif mode in ("inventário", "loja"):
        draw.rectangle((0, 0, width - 1, height - 1), outline="#57546b")
        if min(size) > 4:
            draw.rectangle((1, 1, width - 2, height - 2), outline="#171925")
            draw.line((2, height - 3, width - 3, height - 3), fill="#393a4d")
        if mode == "loja":
            draw.line((0, height - 1, width - 1, height - 1), fill="#8d713b")
    else:
        colors = ("#374535", "#3c4d38", "#485b40", "#2b392b") if mode == "floresta" else (
            "#4e4853", "#5b5661", "#605967", "#3b3740")
        image.paste(colors[0], (0, 0, width, height))
        for y in range(0, height, 5):
            for x in range(-(y // 5 % 2) * 4, width, 8):
                pick = (x * 13 + y * 31) % 3
                draw.rectangle((x, y, x + 6, y + 3), fill=colors[pick + 1])
    return image


def preview(pixels, scale=1, background="transparente", scene=None):
    if type(scale) is not int or scale not in SCALES:
        raise ValueError("Use escalas 1, 2, 4, 8, 16 ou 32")
    image = Image.fromarray(pixels)
    if background != "transparente" or scene:
        canvas = _background(image.size, background)
        canvas.alpha_composite(image)
        for other, x, y in scene or ():
            canvas.alpha_composite(Image.fromarray(other), (x, y))
        image = canvas
    if image.width * image.height * scale**2 > 40_000_000:
        raise ValueError("Prévia ampliada excede 40 milhões de pixels")
    return image if scale == 1 else image.resize(
        (image.width * scale, image.height * scale), Image.Resampling.NEAREST)


def image_data(image):
    buf = BytesIO()
    image.save(buf, "PNG")
    return {"mimeType": "image/png", "width": image.width, "height": image.height,
            "data": base64.b64encode(buf.getvalue()).decode("ascii")}


def context(current, companions=(), scale=1, background="inventário"):
    """Posiciona sprites em células proporcionais sem mudar sua escala nativa."""
    images = [current, *companions]
    width = max(pixels.shape[1] for pixels in images) + 6
    height = max(pixels.shape[0] for pixels in images) + 6
    cols = min(3, len(images))
    rows = (len(images) + cols - 1) // cols
    size = (cols * width, rows * height)
    if scale not in SCALES or size[0] * size[1] * scale**2 > 40_000_000:
        raise ValueError("O cenário e a escala excedem o limite de renderização")
    canvas = _background(size, background)
    for index, sprite in enumerate(images):
        x, y = (index % cols) * width, (index // cols) * height
        if background in ("inventário", "loja"):
            canvas.alpha_composite(_background((width, height), background), (x, y))
        canvas.alpha_composite(Image.fromarray(sprite),
                               (x + (width - sprite.shape[1]) // 2, y + (height - sprite.shape[0]) // 2))
    if scale == 1:
        return canvas
    return canvas.resize((size[0] * scale, size[1] * scale), Image.Resampling.NEAREST)


def _encode_state(archive, state, prefix):
    frames = []
    for index, frame in enumerate(state.frames):
        root = f"{prefix}/frames/{index}"
        locks = root + "/locks.bin"
        archive.writestr(locks, frame.locks.tobytes())
        layers, regions = [], {}
        for region_index, (name, data) in enumerate(frame.regions.items()):
            entry = f"{root}/region-{region_index}.bin"
            archive.writestr(entry, np.packbits(data).tobytes())
            regions[name] = entry
        for layer_index, layer in enumerate(frame.layers):
            entry = f"{root}/layer-{layer_index}.png"
            archive.writestr(entry, png_bytes(layer.pixels))
            mask = None
            if layer.mask is not None:
                mask = f"{root}/mask-{layer_index}.bin"
                archive.writestr(mask, np.packbits(layer.mask).tobytes())
            layers.append({"name": layer.name, "file": entry, "visible": layer.visible,
                           "opacity": layer.opacity, "locked": layer.locked, "mask": mask})
        frames.append({"locks": locks, "layers": layers, "duration": frame.duration,
                       "clip": frame.clip, "direction": frame.direction,
                       "anchors": frame.anchors, "regions": regions})
    return {"name": state.name, "frames": frames, "frame": state.frame, "layer": state.layer,
            "alpha_mode": state.alpha_mode, "palette": state.palette,
            "palette_locked": state.palette_locked, "notes": state.notes}


def save_project(document, path):
    document._standalone()
    with atomic_file(path) as temp, zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as archive:
        manifest = {"format": FORMAT, "width": document.width, "height": document.height,
                    "revision": document.revision,
                    "state": _encode_state(archive, document.state, "project")}
        manifest["checkpoints"] = [
            {"name": name, "revision": document.checkpoint_labels[name],
             "state": _encode_state(archive, state, f"checkpoints/{i}")}
            for i, (name, state) in enumerate(document.checkpoints.items())]
        manifest["history"] = [
            {"label": label, "state": _encode_state(archive, state, f"history/{i}")}
            for i, (label, state) in enumerate(document._undo)]
        manifest["redo"] = [
            {"label": label, "state": _encode_state(archive, state, f"redo/{i}")}
            for i, (label, state) in enumerate(document._redo)]
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, allow_nan=False))


def _decode_state(archive, raw, shape):
    height, width = shape[:2]
    area = height * width
    if not 1 <= len(raw["frames"]) <= MAX_FRAMES:
        raise ValueError("Quantidade inválida de frames")

    def region(entry):
        data = np.frombuffer(archive.read(entry), np.uint8)
        if data.size != (area + 7) // 8:
            raise ValueError("Máscara incompatível")
        return np.unpackbits(data, count=area).astype(bool).reshape(height, width)

    frames = []
    for row in raw["frames"]:
        if not 1 <= len(row["layers"]) <= MAX_LAYERS:
            raise ValueError("Quantidade inválida de camadas")
        locks = np.frombuffer(archive.read(row["locks"]), np.uint8).copy().reshape(height, width)
        if np.any(locks > 15):
            raise ValueError("Bits de bloqueio inválidos")
        layers = []
        for item in row["layers"]:
            with Image.open(BytesIO(archive.read(item["file"])), formats=("PNG",)) as image:
                if image.size != (width, height):
                    raise ValueError("Camada com dimensões diferentes do projeto")
                pixels = np.array(image.convert("RGBA"))
            if type(item["opacity"]) is not int or not 0 <= item["opacity"] <= 255:
                raise ValueError("Opacidade inválida")
            layers.append(Layer(item["name"], pixels, bool(item["visible"]), item["opacity"],
                                bool(item["locked"]), region(item["mask"]) if item.get("mask") else None))
        duration = row["duration"]
        if type(duration) is not int or not 10 <= duration <= 60000:
            raise ValueError("Duração inválida")
        frames.append(Frame(layers, locks, duration, row["clip"], row["direction"], row["anchors"],
                            {name: region(entry) for name, entry in row["regions"].items()}))
    frame, layer = raw["frame"], raw["layer"]
    if not 0 <= frame < len(frames) or not 0 <= layer < len(frames[frame].layers):
        raise ValueError("Seleção inválida")
    if raw["alpha_mode"] not in ("gradual", "binary"):
        raise ValueError("Modo de transparência inválido")
    return State(frames, frame, layer, raw["name"], raw["alpha_mode"], [rgba(c) for c in raw["palette"]],
                 bool(raw["palette_locked"]), raw["notes"])


def _load_project(path):
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) > 100_000 or sum(e.file_size for e in entries) > 350 * 1024**2:
            raise ValueError("Arquivo de projeto muito grande")
        manifest = json.loads(archive.read("manifest.json"))
        if manifest["format"] != FORMAT:
            raise ValueError("Versão de projeto incompatível")
        document = Document(manifest["width"], manifest["height"])
        document.state = _decode_state(archive, manifest["state"], document.shape)
        document._can_allocate(0)
        document.revision = manifest["revision"]
        for item in manifest.get("checkpoints", [])[:24]:
            document.checkpoints[item["name"]] = _decode_state(archive, item["state"], document.shape)
            document.checkpoint_labels[item["name"]] = item["revision"]
        for item in manifest.get("history", [])[-80:]:
            document._remember(item["label"], _decode_state(archive, item["state"], document.shape))
        for item in manifest.get("redo", [])[-80:]:
            document._redo.append((item["label"], _decode_state(archive, item["state"], document.shape)))
    return document


def load_project(path):
    try:
        return _load_project(path)
    except (zipfile.BadZipFile, KeyError, TypeError, IndexError, OverflowError) as error:
        raise ValueError("Arquivo de projeto incompleto ou corrompido") from error


def import_sheet(path, width, height, margin=0, spacing=0, count=None):
    dimensions(width, height)
    if any(type(v) is not int or v < 0 for v in (margin, spacing)):
        raise ValueError("Margem e espaçamento devem ser inteiros positivos ou zero")
    pixels = load_pixels(path, native=False)
    ys = range(margin, pixels.shape[0] - margin - height + 1, height + spacing)
    xs = range(margin, pixels.shape[1] - margin - width + 1, width + spacing)
    if count is not None and (type(count) is not int or not 1 <= count <= MAX_FRAMES):
        raise ValueError("Quantidade de frames inválida")
    frames = []
    for y in ys:
        for x in xs:
            frames.append(pixels[y:y + height, x:x + width].copy())
            if len(frames) >= (count or MAX_FRAMES + 1):
                break
        if len(frames) >= (count or MAX_FRAMES + 1):
            break
    if not frames or len(frames) > MAX_FRAMES or count is not None and len(frames) != count:
        raise ValueError("Grade sem frames suficientes ou superior ao limite do projeto")
    document = Document(width, height, Path(path).stem, frames[0])
    document._can_allocate(sum(frame.nbytes + width * height for frame in frames[1:]))
    document.state.frames.extend(document._frame(frame) for frame in frames[1:])
    return document


def sheet(document, columns=8, group=False):
    if type(columns) is not int or not 1 <= columns <= 128:
        raise ValueError("Número de colunas inválido")
    groups = {}
    for index, frame in enumerate(document.state.frames):
        key = (frame.clip, frame.direction) if group else ("", "")
        groups.setdefault(key, []).append(index)
    cols = min(columns, max(map(len, groups.values())))
    rows = sum((len(indices) + cols - 1) // cols for indices in groups.values())
    width, height = document.width, document.height
    output = Image.new("RGBA", (cols * width, rows * height))
    row_offset, info = 0, []
    for indices in groups.values():
        for i, index in enumerate(indices):
            frame = document.state.frames[index]
            x, y = i % cols * width, (row_offset + i // cols) * height
            output.paste(Image.fromarray(document.composite(index)), (x, y))
            info.append({"frame": index, "rect": {"x": x, "y": y, "w": width, "h": height},
                         "duration_ms": frame.duration, "clip": frame.clip,
                         "direction": frame.direction, "anchors": frame.anchors})
        row_offset += (len(indices) + cols - 1) // cols
    return output, {"format": "pixelstudio/spritesheet/1", "frames": info, "size": output.size}


def json_file(path, data):
    with atomic_file(path) as temporary:
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def export(document, path, kind=None, scale=1, columns=8, group=False):
    path = Path(path)
    kind = (kind or path.suffix.lstrip(".")).lower()
    pixels = document.composite()
    warnings = []
    if kind == "pixelstudio":
        save_project(document, path)
    elif kind in ("json", "palette", "gpl"):
        if kind == "json":
            json_file(path, {"metadata": document.metadata(), "rgba": pixels.tolist(),
                             "regions": {name: mask.tolist() for name, mask in document.current.regions.items()}})
        else:
            from .palette import palette_info
            colors = document.state.palette or [entry["rgba"] for entry in palette_info(pixels)]
            if kind == "palette":
                json_file(path, {"colors": colors})
            else:
                if any(color[3] != 255 for color in colors):
                    warnings.append("GPL armazena canais RGB. O alfa foi omitido.")
                content = ["GIMP Palette", "Name: " + document.state.name.replace("\n", " "), "#"]
                content.extend(f"{r:3d} {g:3d} {b:3d}\tCor {i}" for i, (r, g, b, _) in enumerate(colors, 1))
                with atomic_file(path) as temporary:
                    temporary.write_text("\n".join(content) + "\n", encoding="utf-8")
    elif kind == "sheet":
        if path.suffix.lower() != ".png":
            raise ValueError("Use .png para o spritesheet; o manifesto recebe .json")
        image, info = sheet(document, columns, group)
        with atomic_file(path) as temporary:
            image.save(temporary, "PNG")
        json_file(path.with_suffix(".json"), info)
    elif kind in ("gif", "apng"):
        images = [Image.fromarray(document.composite(i)) for i in range(len(document.state.frames))]
        durations = [frame.duration for frame in document.state.frames]
        if kind == "gif":
            warnings.append("GIF limita cada frame a 256 cores e transparência binária. Tempos são arredondados a 10 ms.")
            images = [Image.fromarray(np.dstack((p[..., :3], np.where(p[..., 3] >= 128, 255, 0).astype(np.uint8))))
                      for p in (np.array(image) for image in images)]
        with atomic_file(path) as temporary:
            options = {"disposal": 2, "optimize": False} if kind == "gif" else {"disposal": 0, "blend": 0}
            images[0].save(temporary, "GIF" if kind == "gif" else "PNG", save_all=True,
                           append_images=images[1:], duration=durations, loop=0, **options)
    elif kind in ("png", "ico"):
        image = preview(pixels, scale)
        if kind == "ico" and (image.width != image.height or not 1 <= image.width <= 256):
            raise ValueError("ICO requer sprite quadrado de até 256 pixels")
        with atomic_file(path) as temporary:
            if kind == "ico":
                image.save(temporary, "ICO", sizes=[image.size])
            else:
                image.save(temporary, "PNG")
    else:
        raise ValueError("Formato de exportação não suportado")
    return {"path": str(path), "kind": kind, "warnings": warnings}
