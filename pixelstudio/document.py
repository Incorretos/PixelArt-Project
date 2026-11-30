"""Modelo editável e operações transacionais em pixels nativos."""
from contextlib import contextmanager
from dataclasses import dataclass, field
from collections import deque
import copy

import numpy as np

RGBA = tuple[int, int, int, int]
MAX_SIDE = 256
MAX_FRAMES = 128
MAX_LAYERS = 32
FULL, COLOR, ALPHA, SILHOUETTE = 1, 2, 4, 8
LOCKS = {"posição": FULL, "cor": COLOR, "transparência": ALPHA, "silhueta": SILHOUETTE}


def rgba(value) -> RGBA:
    if not isinstance(value, (tuple, list, np.ndarray)) or len(value) != 4:
        raise ValueError("Informe quatro canais RGBA")
    if any(isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer))
           or not 0 <= int(v) <= 255 for v in value):
        raise ValueError("Os canais RGBA devem ser inteiros entre 0 e 255")
    return tuple(int(v) for v in value)


def dimensions(width, height):
    if any(type(n) is not int or not 1 <= n <= MAX_SIDE for n in (width, height)):
        raise ValueError(f"As dimensões devem estar entre 1 e {MAX_SIDE}")
    return height, width, 4


def matrix(value, shape=None):
    array = np.asarray(value)
    if (array.ndim != 3 or array.shape[2] != 4 or array.dtype.kind not in "iu"
            or (shape is not None and array.shape != shape)):
        raise ValueError("Matriz RGBA inválida ou com dimensões incompatíveis")
    dimensions(array.shape[1], array.shape[0])
    if array.min() < 0 or array.max() > 255:
        raise ValueError("Os canais RGBA devem estar entre 0 e 255")
    return array.astype(np.uint8, copy=True)


def boolean_mask(value, shape):
    array = np.asarray(value)
    if array.shape != shape or array.dtype.kind not in "biu" or np.any((array != 0) & (array != 1)):
        raise ValueError("Máscara deve ter as dimensões do sprite e valores booleanos")
    return array.astype(bool, copy=True)


def line_points(x1, y1, x2, y2):
    dx, dy = abs(x2 - x1), -abs(y2 - y1)
    sx, sy = (1 if x1 < x2 else -1), (1 if y1 < y2 else -1)
    error = dx + dy
    while True:
        yield x1, y1
        if (x1, y1) == (x2, y2):
            return
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x1 += sx
        if doubled <= dx:
            error += dx
            y1 += sy


@dataclass(eq=False)
class Layer:
    name: str
    pixels: np.ndarray
    visible: bool = True
    opacity: int = 255
    locked: bool = False
    mask: np.ndarray | None = None


@dataclass(eq=False)
class Frame:
    layers: list[Layer]
    locks: np.ndarray
    duration: int = 120
    clip: str = "Idle"
    direction: str = "S"
    anchors: dict[str, tuple[int, int]] = field(default_factory=dict)
    regions: dict[str, np.ndarray] = field(default_factory=dict)


@dataclass(eq=False)
class State:
    frames: list[Frame]
    frame: int = 0
    layer: int = 0
    name: str = "Sem título"
    alpha_mode: str = "gradual"
    palette: list[RGBA] = field(default_factory=list)
    palette_locked: bool = False
    notes: dict = field(default_factory=dict)


class Document:
    def __init__(self, width=32, height=32, name="Sem título", pixels=None, alpha_mode="gradual"):
        self.shape = dimensions(width, height)
        if alpha_mode not in ("gradual", "binary"):
            raise ValueError("Use alpha_mode gradual ou binary")
        first = np.zeros(self.shape, np.uint8) if pixels is None else matrix(pixels, self.shape)
        if alpha_mode == "binary":
            first[..., 3] = np.where(first[..., 3] >= 128, 255, 0)
        self.state = State([self._frame(first)], name=name, alpha_mode=alpha_mode)
        self._undo = deque(maxlen=80)
        self._redo = deque(maxlen=80)
        self._history_bytes = 0
        self._before = None
        self._changes = False
        self._label = ""
        self.revision = 0
        self.checkpoints = {}
        self.checkpoint_labels = {}

    def _frame(self, pixels=None):
        data = np.zeros(self.shape, np.uint8) if pixels is None else pixels
        return Frame([Layer("Pixels", data)], np.zeros(self.shape[:2], np.uint8))

    @property
    def width(self): return self.shape[1]

    @property
    def height(self): return self.shape[0]

    @property
    def current(self): return self.state.frames[self.state.frame]

    @property
    def active(self): return self.current.layers[self.state.layer]

    @property
    def history(self): return [label for label, _ in self._undo]

    def metadata(self):
        return {"name": self.state.name, "width": self.width, "height": self.height,
                "revision": self.revision, "frame": self.state.frame, "layer": self.state.layer,
                "frames": len(self.state.frames), "layers": len(self.current.layers),
                "transparency": self.state.alpha_mode, "palette_locked": self.state.palette_locked}

    def begin(self, label="Edição"):
        if self._before is not None:
            raise ValueError("Já existe uma transação em andamento")
        self._before = copy.deepcopy(self.state)
        self._label, self._changes = label, False

    def commit(self):
        if self._before is None:
            raise ValueError("Nenhuma transação em andamento")
        if self._changes:
            self._remember(self._label, self._before)
            self._redo.clear()
            self.revision += 1
        changed = self._changes
        self._before, self._changes = None, False
        return changed

    def rollback(self):
        if self._before is None:
            raise ValueError("Nenhuma transação em andamento")
        self.state, self._before, self._changes = self._before, None, False

    @contextmanager
    def change(self, label):
        own = self._before is None
        if own:
            self.begin(label)
        try:
            yield
        except BaseException:
            if own:
                self.rollback()
            raise
        else:
            if own:
                self.commit()

    @staticmethod
    def _size(state):
        return sum(frame.locks.nbytes + sum(mask.nbytes for mask in frame.regions.values())
                   + sum(layer.pixels.nbytes + (layer.mask.nbytes if layer.mask is not None else 0)
                         for layer in frame.layers) for frame in state.frames)

    def _remember(self, label, state):
        size = self._size(state)
        while self._undo and (len(self._undo) == self._undo.maxlen or
                              self._history_bytes + size > 96 * 1024**2):
            self._history_bytes -= self._size(self._undo.popleft()[1])
        self._undo.append((label, state))
        self._history_bytes += size

    def _standalone(self):
        if self._before is not None:
            raise ValueError("Finalize a transação antes dessa operação")

    def undo(self):
        self._standalone()
        if not self._undo:
            return False
        label, old = self._undo.pop()
        self._history_bytes -= self._size(old)
        self._redo.append((label, self.state))
        self.state = old
        self.revision += 1
        return True

    def redo(self):
        self._standalone()
        if not self._redo:
            return False
        label, newer = self._redo.pop()
        self._remember(label, self.state)
        self.state = newer
        self.revision += 1
        return True

    def checkpoint(self, name):
        self._standalone()
        key = name.strip()
        if not key or len(key) > 100:
            raise ValueError("Nome de checkpoint inválido")
        projected = sum(self._size(state) for label, state in self.checkpoints.items() if label != key)
        if (key not in self.checkpoints and len(self.checkpoints) >= 24
                or projected + self._size(self.state) > 96 * 1024**2):
            raise ValueError("Limite de checkpoints atingido")
        self.checkpoints[key] = copy.deepcopy(self.state)
        self.checkpoint_labels[key] = self.revision
        return key

    def restore(self, name):
        self._standalone()
        if name not in self.checkpoints:
            raise ValueError("Checkpoint inexistente")
        with self.change("Restaurar " + name):
            self.state = copy.deepcopy(self.checkpoints[name])
            self._changes = True

    def _coord(self, x, y):
        if type(x) is not int or type(y) is not int or not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError(f"Coordenada fora do sprite ({x}, {y})")

    def box_mask(self, x, y, width, height):
        if any(type(n) is not int for n in (x, y, width, height)) or width < 1 or height < 1:
            raise ValueError("Retângulo inválido")
        self._coord(x, y)
        self._coord(x + width - 1, y + height - 1)
        mask = np.zeros(self.shape[:2], bool)
        mask[y:y + height, x:x + width] = True
        return mask

    def get_pixel(self, x, y):
        self._coord(x, y)
        return self.active.pixels[y, x].tolist()

    def permitted(self, pixels, mask=None):
        proposed = matrix(pixels, self.shape)
        selected = np.ones(self.shape[:2], bool) if mask is None else boolean_mask(mask, self.shape[:2])
        original = self.active.pixels
        if self.state.alpha_mode == "binary":
            proposed[..., 3] = np.where(proposed[..., 3] >= 128, 255, 0)
        requested = selected & np.any(original != proposed, axis=-1)
        flags = self.current.locks
        blocked = (flags & FULL) != 0
        if self.active.locked:
            blocked = np.ones_like(blocked)
        blocked |= ((flags & COLOR) != 0) & np.any(original[..., :3] != proposed[..., :3], axis=-1)
        blocked |= ((flags & ALPHA) != 0) & (original[..., 3] != proposed[..., 3])
        blocked |= ((flags & SILHOUETTE) != 0) & ((original[..., 3] == 0) != (proposed[..., 3] == 0))
        if self.state.palette_locked:
            allowed = np.zeros(self.shape[:2], bool)
            for color in self.state.palette:
                allowed |= np.all(proposed == color, axis=-1)
            blocked |= ~allowed & (proposed[..., 3] > 0)
        changed = requested & ~blocked
        return proposed, changed, requested & blocked

    def replace(self, pixels, mask=None, label="Editar pixels", atomic=False):
        proposed, changed, blocked = self.permitted(pixels, mask)
        if atomic and blocked.any():
            return {"changed": [], "blocked": self._coordinates(blocked)}
        if changed.any():
            with self.change(label):
                self.active.pixels[changed] = proposed[changed]
                self._changes = True
        return {"changed": self._coordinates(changed), "blocked": self._coordinates(blocked)}

    @staticmethod
    def _coordinates(mask):
        return np.argwhere(mask)[:, ::-1].tolist()

    def paint(self, pixels, selection=None, symmetry="none"):
        proposed = self.active.pixels.copy()
        for entry in pixels:
            if len(entry) != 3:
                raise ValueError("Cada pixel exige [x, y, RGBA]")
            x, y, color = entry
            self._coord(x, y)
            color = rgba(color)
            xs = (x, self.width - 1 - x) if symmetry in ("x", "xy") else (x,)
            ys = (y, self.height - 1 - y) if symmetry in ("y", "xy") else (y,)
            proposed[np.ix_(ys, xs)] = color
        return self.replace(proposed, selection, "Traço")

    def line(self, x1, y1, x2, y2, color, selection=None, symmetry="none"):
        self._coord(x1, y1)
        self._coord(x2, y2)
        return self.paint([(x, y, color) for x, y in line_points(x1, y1, x2, y2)], selection, symmetry)

    def fill(self, x, y, color, selection=None, symmetry="none"):
        from scipy import ndimage
        self._coord(x, y)
        pixels = self.active.pixels
        same = np.all(pixels == pixels[y, x], axis=-1)
        same &= (self.current.locks & FULL) == 0
        if selection is not None:
            same &= boolean_mask(selection, self.shape[:2])
        labels, _ = ndimage.label(same)
        label = labels[y, x]
        if not label:
            return {"changed": [], "blocked": []}
        mask = labels == label
        if symmetry in ("x", "xy"):
            mask |= mask[:, ::-1].copy()
        if symmetry in ("y", "xy"):
            mask |= mask[::-1].copy()
        if selection is not None:
            mask &= selection
        proposed = pixels.copy()
        proposed[mask] = rgba(color)
        return self.replace(proposed, label="Preencher")

    def replace_color(self, old, new, selection=None):
        proposed = self.active.pixels.copy()
        proposed[np.all(proposed == rgba(old), axis=-1)] = rgba(new)
        return self.replace(proposed, selection, "Substituir cor")

    def transform(self, mask, dx=0, dy=0, mirror_x=False, mirror_y=False):
        mask = boolean_mask(mask, self.shape[:2])
        source = self.active.pixels.copy()
        ys, xs = np.where(mask)
        if not len(xs):
            return {"changed": [], "blocked": []}
        new_x = (xs.min() + xs.max() - xs if mirror_x else xs) + dx
        new_y = (ys.min() + ys.max() - ys if mirror_y else ys) + dy
        valid = (new_x >= 0) & (new_y >= 0) & (new_x < self.width) & (new_y < self.height)
        proposed = source.copy()
        proposed[mask] = 0
        proposed[new_y[valid], new_x[valid]] = source[ys[valid], xs[valid]]
        return self.replace(proposed, label="Transformar região", atomic=True)

    def set_lock(self, mask, mode="posição", enabled=True):
        if mode not in LOCKS:
            raise ValueError("Tipo de bloqueio inválido")
        mask = boolean_mask(mask, self.shape[:2])
        with self.change("Bloquear região" if enabled else "Desbloquear região"):
            flags = self.current.locks
            before = flags[mask].copy()
            if enabled:
                flags[mask] |= LOCKS[mode]
            else:
                flags[mask] &= 255 ^ LOCKS[mode]
            self._changes |= not np.array_equal(before, flags[mask])
        return self._coordinates(mask)

    def set_region(self, name, mask):
        if not name.strip() or len(name) > 100:
            raise ValueError("Nome de região inválido")
        region = boolean_mask(mask, self.shape[:2])
        if name not in self.current.regions:
            if len(self.current.regions) >= 128:
                raise ValueError("Limite de regiões por frame atingido")
            self._can_allocate(region.nbytes)
        with self.change("Definir região " + name):
            self.current.regions[name] = region
            self._changes = True

    def select(self, frame=None, layer=None):
        target = self.state.frame if frame is None else frame
        if type(target) is not int or not 0 <= target < len(self.state.frames):
            raise ValueError("Frame inexistente")
        layers = self.state.frames[target].layers
        target_layer = min(self.state.layer, len(layers) - 1) if layer is None else layer
        if type(target_layer) is not int or not 0 <= target_layer < len(layers):
            raise ValueError("Camada inexistente")
        self.state.frame, self.state.layer = target, target_layer

    def _can_allocate(self, added):
        if self._size(self.state) + added > 48 * 1024**2:
            raise ValueError("Limite de memória do projeto atingido")

    def add_layer(self, name="Camada", pixels=None):
        if len(self.current.layers) >= MAX_LAYERS or not name.strip():
            raise ValueError("Nome vazio ou limite de camadas atingido")
        self._can_allocate(int(np.prod(self.shape)))
        data = np.zeros(self.shape, np.uint8) if pixels is None else matrix(pixels, self.shape)
        if self.state.alpha_mode == "binary":
            data[..., 3] = np.where(data[..., 3] >= 128, 255, 0)
        with self.change("Adicionar camada"):
            self.state.layer += 1
            self.current.layers.insert(self.state.layer, Layer(name, data))
            self._changes = True
        return self.state.layer

    def layer_settings(self, **settings):
        if self.active.locked and settings.get("locked") is not False and any(
                key not in ("locked", "name") and
                (key == "mask" or value != getattr(self.active, key, None)) for key, value in settings.items()):
            raise ValueError("Desbloqueie a camada antes de mudar sua aparência")
        for key, value in settings.items():
            if key == "opacity":
                if type(value) is not int or not 0 <= value <= 255:
                    raise ValueError("Opacidade fora do intervalo")
            elif key in ("visible", "locked"):
                if type(value) is not bool:
                    raise ValueError("Esperado booleano")
            elif key == "name":
                if not isinstance(value, str) or not value.strip():
                    raise ValueError("Nome de camada inválido")
            elif key == "mask":
                if value is not None and self.active.mask is None:
                    self._can_allocate(self.width * self.height)
                settings[key] = None if value is None else boolean_mask(value, self.shape[:2])
            else:
                raise ValueError("Propriedade de camada desconhecida")
        with self.change("Configurar camada"):
            layer = self.active
            for key, value in settings.items():
                setattr(layer, key, value)
                self._changes = True

    def reorder_layer(self, step):
        target = self.state.layer + step
        if not 0 <= target < len(self.current.layers):
            return False
        if self.active.locked or self.current.layers[target].locked:
            raise ValueError("Desbloqueie as camadas antes de reordená-las")
        with self.change("Reordenar camada"):
            layer = self.current.layers.pop(self.state.layer)
            self.current.layers.insert(target, layer)
            self.state.layer = target
            self._changes = True
        return True

    def remove_layer(self):
        if len(self.current.layers) <= 1 or self.active.locked:
            raise ValueError("Mantenha ao menos uma camada e desbloqueie a camada antes de removê-la")
        with self.change("Excluir camada"):
            self.current.layers.pop(self.state.layer)
            self.select()
            self._changes = True

    def add_frame(self, duplicate=True, pixels=None, *, source_frame=None):
        if len(self.state.frames) >= MAX_FRAMES:
            raise ValueError("Limite de frames atingido")
        current = self.current
        if source_frame is not None:
            if (not duplicate or type(source_frame) is not int
                    or not 0 <= source_frame < len(self.state.frames)):
                raise ValueError("Escolha um quadro existente para duplicar")
            current = self.state.frames[source_frame]
        needed = self.width * self.height * 5
        if duplicate:
            needed = (current.locks.nbytes + sum(mask.nbytes for mask in current.regions.values())
                      + sum(layer.pixels.nbytes + (layer.mask.nbytes if layer.mask is not None else 0)
                            for layer in current.layers))
        self._can_allocate(needed)
        data = copy.deepcopy(current) if duplicate else self._frame(
            None if pixels is None else matrix(pixels, self.shape))
        if not duplicate and self.state.alpha_mode == "binary":
            for layer in data.layers:
                layer.pixels[..., 3] = np.where(layer.pixels[..., 3] >= 128, 255, 0)
        with self.change("Adicionar frame"):
            self.state.frame += 1
            self.state.frames.insert(self.state.frame, data)
            self.select()
            self._changes = True
        return self.state.frame

    def frame_settings(self, duration=None, clip=None, direction=None, anchors=None):
        if duration is not None and (type(duration) is not int or not 10 <= duration <= 60000):
            raise ValueError("A duração deve estar entre 10 e 60.000 ms")
        if direction is not None and direction not in {"N", "NE", "L", "SE", "S", "SO", "O", "NO"}:
            raise ValueError("Direção inválida")
        if clip is not None and (not isinstance(clip, str) or not clip.strip() or len(clip) > 100):
            raise ValueError("Nome de animação inválido")
        if anchors is not None:
            if not isinstance(anchors, dict) or len(anchors) > 96:
                raise ValueError("Informe até 96 âncoras nomeadas")
            for name, point in anchors.items():
                if (not isinstance(name, str) or not name.strip() or len(name) > 100
                        or not isinstance(point, (tuple, list)) or len(point) != 2):
                    raise ValueError("Use uma âncora nomeada com coordenadas [x,y]")
                self._coord(*point)
            anchors = {name: tuple(point) for name, point in anchors.items()}
        with self.change("Configurar frame"):
            for name, value in (("duration", duration), ("clip", clip), ("direction", direction),
                                ("anchors", anchors)):
                if value is not None:
                    setattr(self.current, name, value)
                    self._changes = True

    def remove_frame(self):
        if len(self.state.frames) <= 1:
            raise ValueError("Mantenha ao menos um frame")
        with self.change("Excluir frame"):
            self.state.frames.pop(self.state.frame)
            self.select(min(self.state.frame, len(self.state.frames) - 1))
            self._changes = True

    def set_palette(self, colors, locked=False):
        colors = list(dict.fromkeys(rgba(color) for color in colors))
        if locked and not colors:
            raise ValueError("Uma paleta bloqueada precisa de cores")
        with self.change("Configurar paleta"):
            self.state.palette = colors
            self.state.palette_locked = locked
            self._changes = True

    def composite(self, frame=None, *, exclude_layers=()):
        from PIL import Image
        layers = (self.current if frame is None else self.state.frames[frame]).layers
        visible = [layer for index, layer in enumerate(layers)
                   if index not in exclude_layers and layer.visible and layer.opacity]
        if len(visible) == 1 and visible[0].opacity == 255 and visible[0].mask is None:
            return visible[0].pixels.copy()
        base = Image.new("RGBA", (self.width, self.height))
        for layer in visible:
            pixels = layer.pixels.copy()
            if layer.mask is not None:
                pixels[~layer.mask, 3] = 0
            if layer.opacity < 255:
                pixels[..., 3] = (pixels[..., 3].astype(np.uint16) * layer.opacity + 127) // 255
            base.alpha_composite(Image.fromarray(pixels))
        result = np.array(base)
        if self.state.alpha_mode == "binary":
            result[..., 3] = np.where(result[..., 3] >= 128, 255, 0)
        return result
