"""Superfície independente de Qt para agentes, com argumentos estruturados."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from inspect import signature
from pathlib import Path
from threading import Event, RLock
from types import UnionType
from typing import get_args, get_origin, get_type_hints
import copy

import numpy as np

from . import analysis, animation_io, art_direction, effects, experiments, generation, grid, imaging, motion, palette, research, rig
from .document import Document, FULL, LOCKS, boolean_mask, matrix, rgba
from .knowledge import Knowledge
from . import pose_review, prompt_catalog, prompt_composer


def tool(write=False):
    def wrap(function):
        function.tool_write = write
        return function
    return wrap


def schema(typ):
    origin, args = get_origin(typ), get_args(typ)
    if origin is UnionType:
        return {"anyOf": [schema(t) for t in args]}
    if typ in (bool, int, float, str, type(None)):
        return {"type": {bool: "boolean", int: "integer", float: "number", str: "string", type(None): "null"}[typ]}
    if typ is list or origin is list:
        return {"type": "array", "items": schema(args[0]) if args else {}}
    if typ is dict or origin is dict:
        return {"type": "object"}
    return {}


def validate(value, shape, name):
    if "anyOf" in shape:
        for alternate in shape["anyOf"]:
            try:
                validate(value, alternate, name)
                return
            except ValueError:
                continue
        raise ValueError(f"Tipo inválido para {name}")
    key = shape.get("type")
    expected = {"integer": (int,), "number": (int, float), "array": (list,), "object": (dict,),
                "boolean": (bool,), "string": (str,), "null": (type(None),)}.get(key)
    if expected and type(value) not in expected:
        raise ValueError(f"Tipo inválido para {name}: {key}")
    if key == "array" and shape.get("items"):
        for item in value:
            validate(item, shape["items"], name)


def serialize(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {key: serialize(data) for key, data in value.items()}
    if isinstance(value, (tuple, list)):
        return [serialize(item) for item in value]
    return value


@lru_cache(maxsize=20)
def _analysis_cache(shape, data, connectivity, maps):
    return analysis.analyze(np.frombuffer(data, np.uint8).reshape(shape), connectivity, maps)


class Service:
    def __init__(self, root, database=None, writable=True, vision=None, grid_model=None):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("O workspace precisa ser uma pasta existente")
        self.writable = writable
        self.vision, self.grid_model = vision, grid_model
        self.database = Knowledge(database or self.root / ".pixelstudio.sqlite3")
        self.document = Document()
        self._lock = RLock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pixel-experiments")
        self._jobs = OrderedDict()

    def close(self):
        for event, _, _ in self._jobs.values():
            event.set()
        self._executor.shutdown(wait=True, cancel_futures=True)

    def path(self, value, exists=False):
        path = Path(value)
        if path.is_absolute() or path.drive or path.root or ":" in value or ".." in path.parts:
            raise ValueError("Use caminho relativo contido no workspace")
        checked = (self.root / path).resolve(strict=exists)
        if not checked.is_relative_to(self.root):
            raise ValueError("Caminho fora do workspace")
        reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$", *
                    (f"{prefix}{i}" for prefix in ("LPT", "COM") for i in "123456789¹²³")}
        if any(part.rstrip(" .").split(".")[0].upper() in reserved for part in path.parts):
            raise ValueError("Nome de arquivo reservado")
        relative = checked.relative_to(self.root)
        if not relative.parts or any(part.startswith(".") for part in relative.parts):
            raise ValueError("O caminho precisa apontar para um arquivo ou uma pasta de trabalho")
        return checked

    @classmethod
    @lru_cache(maxsize=1)
    def registry(cls):
        tools = {}
        for name in dir(cls):
            function = getattr(cls, name)
            if not hasattr(function, "tool_write"):
                continue
            properties, required = {}, []
            annotations = get_type_hints(function)
            for param in list(signature(function).parameters.values())[1:]:
                properties[param.name] = schema(annotations.get(param.name))
                if param.default is param.empty:
                    required.append(param.name)
                else:
                    properties[param.name]["default"] = param.default
            tools[name] = {"name": name, "description": function.__doc__.strip(),
                           "inputSchema": {"type": "object", "properties": properties,
                                           "required": required, "additionalProperties": False},
                           "annotations": {"readOnlyHint": not function.tool_write}}
        return tools

    def list_tools(self):
        return [tool for name, tool in self.registry().items() if self.writable or tool["annotations"]["readOnlyHint"]]

    def call(self, name, args=None):
        specification = self.registry().get(name)
        if not specification:
            raise KeyError(f"Ferramenta desconhecida: {name}")
        if not self.writable and not specification["annotations"]["readOnlyHint"]:
            raise PermissionError("Serviço configurado para leitura")
        args = {} if args is None else args
        if not isinstance(args, dict):
            raise ValueError("Argumentos devem ser um objeto")
        shape = specification["inputSchema"]
        if set(args) - set(shape["properties"]) or set(shape["required"]) - set(args):
            raise ValueError("Argumentos obrigatórios ausentes ou desconhecidos")
        for key, value in args.items():
            validate(value, shape["properties"][key], key)
        with self._lock:
            return serialize(getattr(self, name)(**args))

    def _pixels(self, composite=True):
        return self.document.composite() if composite else self.document.active.pixels.copy()

    def _mask(self, rectangle=None, region=None):
        if rectangle is not None and region is not None:
            raise ValueError("Escolha retângulo ou região semântica")
        if rectangle is not None:
            if len(rectangle) != 4:
                raise ValueError("Retângulo no formato [x,y,largura,altura]")
            return self.document.box_mask(*rectangle)
        if region is not None:
            if region not in self.document.current.regions:
                raise ValueError("Região semântica desconhecida")
            return self.document.current.regions[region]
        return np.ones(self.document.shape[:2], bool)

    def _change(self, result):
        return {**result, "sprite": self.document.metadata()}

    @tool(True)
    def create_sprite(self, width: int = 32, height: int = 32, name: str = "Sem título", alpha_mode: str = "gradual"):
        """Inicia um sprite transparente na resolução pedida."""
        self.document._standalone()
        self.document = Document(width, height, name, alpha_mode=alpha_mode)
        return self.document.metadata()

    @tool(True)
    def load_sprite(self, path: str):
        """Carrega um projeto editável ou uma imagem nativa do workspace."""
        self.document._standalone()
        path = self.path(path, True)
        if path.suffix.lower() == ".pixelstudio":
            self.document = imaging.load_project(path)
        else:
            pixels = imaging.load_pixels(path)
            self.document = Document(pixels.shape[1], pixels.shape[0], path.stem, pixels)
        return self.document.metadata()

    @tool(True)
    def import_spritesheet(self, path: str, width: int, height: int, margin: int = 0, spacing: int = 0,
                           count: int | None = None):
        """Extrai uma grade sem reamostrar os frames."""
        self.document._standalone()
        self.document = imaging.import_sheet(self.path(path, True), width, height, margin, spacing, count)
        return self.document.metadata()

    @tool(True)
    def import_animation(self, path: str):
        """Abre um manifesto de animação com folhas PNG locais e quadros editáveis."""
        self.document._standalone()
        self.document = animation_io.import_animation(self.path(path, True))
        return self.document.metadata()

    @tool()
    def get_sprite_prompt_options(self):
        """Lista movimentos, direções, detalhes, valores padrão e limites para preparar um pedido de sprite."""
        return prompt_composer.options_catalog()

    @tool()
    def list_prompt_templates(self):
        """Lista os prompts incluídos no estúdio. Os arquivos pessoais ficam na interface local."""
        prompts, _ = prompt_catalog.load_catalog(self.root, include_personal=False)
        return [{"id": item.filename, "name": item.title, "summary": item.summary, "example": item.is_example}
                for item in prompts]

    def _studio_prompt(self, template):
        prompts, _ = prompt_catalog.load_catalog(self.root, include_personal=False)
        for item in prompts:
            if item.filename == template:
                return item
        raise ValueError("Escolha um ID da ferramenta list_prompt_templates.")

    @tool()
    def get_prompt_template(self, template: str):
        """Lê o texto de um prompt do estúdio pelo ID retornado por list_prompt_templates."""
        item = self._studio_prompt(template)
        return {"id": item.filename, "name": item.title, "summary": item.summary, "prompt": item.text,
                "example": item.is_example}

    @tool()
    def build_sprite_prompt(self, options: dict, template: str | None = None):
        """Monta o pedido completo e o prompt de cada folha sem gerar imagem nem alterar o documento."""
        return prompt_composer.compose(options, self._studio_prompt(template) if template is not None else None)

    def _prepare_prompt_sheets(self, paths, options):
        if not 1 <= len(paths) <= prompt_composer.MAX_SHEETS:
            raise ValueError("Informe de 1 a 12 folhas PNG do workspace.")
        return animation_io.prepare_prompt_sheets([self.path(path, True) for path in paths], options)

    @tool()
    def review_sprite_prompt_sheets(self, paths: list[str], options: dict):
        """Confere a grade, escala aparente e linha de apoio dos PNGs antes de alterar o projeto."""
        return self._prepare_prompt_sheets(paths, options)[1]

    @tool(True)
    def import_sprite_prompt_sheets(self, paths: list[str], options: dict):
        """Importa os PNGs do pedido e inclui um relatório de escala e apoio por folha e célula."""
        self.document, report = self._prepare_prompt_sheets(paths, options)
        return {**self.document.metadata(), "geometry_review": report}

    @tool()
    def get_sprite_metadata(self):
        """Retorna dimensões, revisão, camada e frame ativos."""
        return self.document.metadata()

    @tool()
    def get_pixel(self, x: int, y: int, composite: bool = False):
        """Consulta o pixel na camada ativa ou na composição do frame."""
        self.document._coord(x, y)
        return {"x": x, "y": y, "rgba": self._pixels(composite)[y, x].tolist()}

    @tool()
    def get_pixel_matrix(self, indexed: bool = False, composite: bool = True):
        """Retorna a matriz RGBA ou índices e paleta sem perdas."""
        pixels = self._pixels(composite)
        if indexed:
            colors, indices = palette.index_pixels(pixels)
            return {"palette": colors, "indices": indices}
        return {"rgba": pixels}

    @tool()
    def get_region(self, x: int, y: int, width: int, height: int, composite: bool = True):
        """Consulta um recorte retangular com origem na grade nativa."""
        self.document.box_mask(x, y, width, height)
        return {"x": x, "y": y, "rgba": self._pixels(composite)[y:y + height, x:x + width]}

    @tool()
    def get_region_statistics(self, x: int, y: int, width: int, height: int):
        """Mede a paleta, a silhueta e outras propriedades de um recorte."""
        return analysis.analyze(self.get_region(x, y, width, height)["rgba"])

    @tool()
    def get_pixel_neighborhood(self, x: int, y: int, radius: int = 1):
        """Consulta a vizinhança quadrada com recorte nas bordas."""
        self.document._coord(x, y)
        if not 0 <= radius <= 16:
            raise ValueError("Raio fora do intervalo")
        x0, y0 = max(0, x - radius), max(0, y - radius)
        return self.get_region(x0, y0, min(self.document.width, x + radius + 1) - x0,
                               min(self.document.height, y + radius + 1) - y0)

    @tool(True)
    def set_pixel(self, x: int, y: int, color: list[int]):
        """Edita um pixel RGBA na camada ativa."""
        return self._change(self.document.paint([(x, y, color)]))

    @tool(True)
    def set_pixels(self, pixels: list[list], region: str | None = None, symmetry: str = "none"):
        """Edita um lote de [x,y,[r,g,b,a]] em uma operação."""
        if symmetry not in ("none", "x", "y", "xy") or len(pixels) > 65536:
            raise ValueError("Simetria ou quantidade de pixels inválida")
        return self._change(self.document.paint(pixels, self._mask(region=region) if region else None, symmetry))

    @tool(True)
    def draw_pixel_line(self, x1: int, y1: int, x2: int, y2: int, color: list[int], region: str | None = None):
        """Desenha uma linha discreta pelo algoritmo de Bresenham."""
        return self._change(self.document.line(x1, y1, x2, y2, color, self._mask(region=region)))

    @tool(True)
    def fill_region(self, x: int, y: int, color: list[int], region: str | None = None):
        """Preenche a região de mesma cor conectada ao pixel semente."""
        return self._change(self.document.fill(x, y, color, self._mask(region=region)))

    @tool(True)
    def replace_color(self, old: list[int], new: list[int], region: str | None = None):
        """Substitui uma cor por outra com escopo opcional."""
        return self._change(self.document.replace_color(old, new, self._mask(region=region)))

    @tool(True)
    def transform_region(self, rectangle: list[int] | None = None, region: str | None = None, dx: int = 0,
                         dy: int = 0, mirror_x: bool = False, mirror_y: bool = False):
        """Desloca ou espelha pixels como uma operação indivisível."""
        return self._change(self.document.transform(self._mask(rectangle, region), dx, dy, mirror_x, mirror_y))

    @tool(True)
    def composite_reference(self, reference_id: str, dx: int = 0, dy: int = 0, region: str | None = None):
        """Combina uma referência autorizada com a camada ativa no deslocamento dado."""
        _, other = self.database.reference(reference_id)
        from PIL import Image
        base = Image.fromarray(self._pixels(False))
        base.alpha_composite(Image.fromarray(other), (dx, dy))
        return self._change(self.document.replace(np.array(base), self._mask(region=region), "Combinar referência"))

    @tool(True)
    def lock_region(self, rectangle: list[int] | None = None, region: str | None = None, mode: str = "posição"):
        """Protege uma área retangular, semântica ou a grade inteira."""
        return {"coordinates": self.document.set_lock(self._mask(rectangle, region), mode),
                "sprite": self.document.metadata()}

    @tool(True)
    def unlock_region(self, rectangle: list[int] | None = None, region: str | None = None, mode: str = "posição"):
        """Remove um tipo de proteção da região selecionada."""
        return {"coordinates": self.document.set_lock(self._mask(rectangle, region), mode, False),
                "sprite": self.document.metadata()}

    @tool()
    def get_locked_regions(self):
        """Retorna por tipo as coordenadas protegidas e o estado da camada/paleta."""
        flags = self.document.current.locks
        return {"coordinates": {k: Document._coordinates((flags & v) != 0) for k, v in LOCKS.items()},
                "layer": self.document.active.locked, "palette": self.document.state.palette_locked}

    @tool(True)
    def set_semantic_region(self, name: str, mask: list[list]):
        """Salva uma máscara semântica com as dimensões do sprite."""
        self.document.set_region(name, mask)
        return self.document.metadata()

    @tool()
    def get_semantic_regions(self):
        """Retorna as máscaras semânticas do frame."""
        return self.document.current.regions

    @tool(True)
    def create_palette(self, colors: list[list[int]], locked: bool = False):
        """Define a paleta do projeto e, se solicitado, limita novas cores."""
        self.document.set_palette(colors, locked)
        return {"palette": self.document.state.palette, "locked": self.document.state.palette_locked}

    @tool(True)
    def quantize_palette(self, count: int = 12, method: str = "perceptual", protected: list[list[int]] | None = None,
                         region: str | None = None, seed: int = 0):
        """Quantiza cores visíveis dentro da região e preserva cores indicadas."""
        mask = self._mask(region=region)
        result = palette.quantize(self._pixels(False), count, method, protected or (), mask, seed)
        return self._change(self.document.replace(result, mask, "Quantizar paleta"))

    @tool()
    def analyze_palette(self):
        """Mede cores RGBA e frequências dos pixels visíveis."""
        return {"used": palette.palette_info(self._pixels()), "project": self.document.state.palette}

    @tool()
    def analyze_sprite(self, connectivity: int = 8, include_maps: bool = False):
        """Analisa métricas, estimativas e, opcionalmente, mapas de um frame."""
        pixels = self._pixels()
        return _analysis_cache(pixels.shape, pixels.tobytes(), connectivity, include_maps)

    @tool()
    def analyze_silhouette(self):
        """Mede silhueta, espessura, simetria, esqueleto e descritores."""
        return analysis.silhouette(self._pixels())

    @tool()
    def get_silhouette_mask(self):
        """Retorna a máscara booleana da região visível."""
        return {"mask": self._pixels()[..., 3] > 0}

    @tool()
    def analyze_pixel_clusters(self, connectivity: int = 8, criterion: str = "color", tolerance: float = .08):
        """Mede agrupamentos e retorna um mapa rotulado."""
        labels, groups = analysis.topology(self._pixels(), connectivity, criterion, tolerance)
        return {"groups": groups, "labels": labels}

    @tool()
    def get_connected_components(self, connectivity: int = 8):
        """Segmenta a silhueta em componentes visíveis conectados."""
        return self.analyze_pixel_clusters(connectivity, "visible")

    @tool()
    def get_color_adjacency(self):
        """Conta fronteiras entre pares de cores em quatro direções."""
        return analysis.color_adjacency(self._pixels())

    @tool()
    def get_pixel_cluster(self, identifier: int, connectivity: int = 8, criterion: str = "color",
                          tolerance: float = .08):
        """Recupera coordenadas e características de um agrupamento na camada ativa."""
        labels, clusters = analysis.topology(self._pixels(False), connectivity, criterion, tolerance)
        if not 1 <= identifier <= len(clusters):
            raise ValueError("Agrupamento inexistente")
        return {"cluster": clusters[identifier - 1], "coordinates": Document._coordinates(labels == identifier)}

    @tool(True)
    def modify_pixel_cluster(self, identifier: int, action: str, color: list[int] | None = None,
                             dx: int = 0, dy: int = 0, connectivity: int = 8, criterion: str = "color",
                             tolerance: float = .08):
        """Remove, recolore, protege ou desloca um agrupamento da camada ativa."""
        labels, clusters = analysis.topology(self._pixels(False), connectivity, criterion, tolerance)
        if not 1 <= identifier <= len(clusters):
            raise ValueError("Agrupamento inexistente")
        mask = labels == identifier
        if action == "move":
            return self._change(self.document.transform(mask, dx, dy))
        if action == "lock":
            return self._change({"coordinates": self.document.set_lock(mask)})
        if action not in ("remove", "recolor"):
            raise ValueError("Ação de agrupamento desconhecida")
        pixels = self._pixels(False)
        pixels[mask] = (0, 0, 0, 0) if action == "remove" else rgba(color)
        return self._change(self.document.replace(pixels, mask, "Modificar agrupamento"))

    @tool()
    def analyze_lighting(self):
        """Devolve uma hipótese de luz com confiança e mapas de sombra e reflexo."""
        return analysis.lighting(self._pixels())

    @tool()
    def analyze_material(self):
        """Devolve uma hipótese de material e seus indícios."""
        pixels = self._pixels()
        return analysis.interpret(pixels, analysis.silhouette(pixels, False), analysis.lighting(pixels))

    @tool()
    def analyze_perspective(self):
        """Estima orientação e perspectiva com indicadores geométricos."""
        result = self.analyze_material()
        return {k: v for k, v in result.items() if k.startswith(("orientation", "perspective")) or k == "kind"}

    @tool()
    def detect_pixel_artifacts(self):
        """Destaca indicadores de artefatos sem modificar a imagem."""
        return analysis.artifacts(self._pixels())

    @tool()
    def analyze_patches(self, size: int = 3, limit: int = 16):
        """Conta padrões locais recorrentes de pixels."""
        return analysis.patch_frequencies(self._pixels(), size, limit)

    @tool()
    def analyze_ablation(self, rectangle: list[int] | None = None, region: str | None = None):
        """Mede as diferenças que a remoção de uma região produziria."""
        return analysis.ablation(self._pixels(), self._mask(rectangle, region))

    @tool()
    def analyze_sensitivity(self):
        """Calcula mapa de sensibilidade a ablações e compara as regiões do projeto."""
        return research.sensitivity(self._pixels(), self.document.current.regions)

    @tool()
    def learn_patch_vocabulary(self, reference_ids: list[str], size: int = 3, codes: int = 16, seed: int = 0,
                               samples: int = 4000):
        """Ajusta um vocabulário visual discreto a referências selecionadas e mede sua reconstrução."""
        if len(reference_ids) > 100:
            raise ValueError("Use até 100 referências por vocabulário")
        sprites = [self.database.reference(identifier)[1] for identifier in dict.fromkeys(reference_ids)]
        return research.patch_codebook(sprites or [self._pixels()], size, codes, seed, samples)

    @tool()
    def compare_sprites(self, other: list[list] | None = None, path: str | None = None, with_diff: bool = False):
        """Compara o frame atual com uma matriz ou um PNG de mesma resolução."""
        if (other is None) == (path is None):
            raise ValueError("Forneça uma matriz ou caminho")
        target = imaging.load_pixels(self.path(path, True)) if path is not None else matrix(other)
        return analysis.compare(self._pixels(), target, with_diff)

    @tool()
    def get_pixel_diff(self, other: list[list], composite: bool = False):
        """Retorna [x,y,antes,depois] da camada ativa para a matriz recebida."""
        return analysis.compare(self._pixels(composite), matrix(other), True)

    @tool()
    def compare_native_resolution(self, other: list[list], scale: int = 1, background: str = "transparente"):
        """Retorna duas imagens na mesma escala mais medidas de comparação."""
        pixels = self._pixels()
        target = matrix(other, pixels.shape)
        return {"images": [imaging.image_data(imaging.preview(frame, scale, background)) for frame in (pixels, target)],
                "metrics": analysis.compare(pixels, target)}

    @tool(True)
    def apply_pixel_patch(self, diff: list[list], reverse: bool = False):
        """Aplica um diff verificando a cor anterior de cada pixel antes de editar."""
        before = self._pixels(False)
        proposed = before.copy()
        seen = set()
        for x, y, a, b in diff:
            self.document._coord(x, y)
            source, target = (rgba(b), rgba(a)) if reverse else (rgba(a), rgba(b))
            if (x, y) in seen or not np.array_equal(before[y, x], source):
                raise ValueError(f"Patch divergente em ({x}, {y})")
            seen.add((x, y))
            proposed[y, x] = target
        return self._change(self.document.replace(proposed, label="Aplicar patch"))

    @tool(True)
    def revert_pixel_patch(self, diff: list[list]):
        """Reverte um patch compatível com as cores atuais."""
        return self.apply_pixel_patch(diff, True)

    @tool(True)
    def begin_transaction(self, label: str = "Edição pela IA"):
        """Agrupa comandos em uma edição reversível."""
        self.document.begin(label)
        return self.document.metadata()

    @tool(True)
    def commit_transaction(self):
        """Confirma a transação como uma alteração no histórico."""
        return self._change({"committed": self.document.commit()})

    @tool(True)
    def rollback_transaction(self):
        """Descarta as alterações da transação em andamento."""
        self.document.rollback()
        return self.document.metadata()

    @tool(True)
    def apply_transaction(self, operations: list[dict]):
        """Executa comandos de edição em bloco atômico; uma falha restaura todos os pixels."""
        allowed = {"set_pixel", "set_pixels", "draw_pixel_line", "fill_region", "replace_color", "transform_region",
                   "lock_region", "unlock_region", "set_semantic_region", "create_palette", "quantize_palette",
                   "apply_pixel_patch", "revert_pixel_patch", "modify_pixel_cluster"}
        if not 1 <= len(operations) <= 256:
            raise ValueError("Forneça entre 1 e 256 operações")
        self.document.begin("Operação em lote")
        try:
            results = []
            for spec in operations:
                name = spec.get("tool")
                if name not in allowed:
                    raise ValueError("Ferramenta fora do conjunto transacional")
                results.append(self.call(name, spec.get("arguments", {})))
                if results[-1].get("blocked"):
                    raise ValueError("Uma operação atingiu pixels protegidos")
        except BaseException:
            self.document.rollback()
            raise
        return self._change({"results": results, "committed": self.document.commit()})

    @tool(True)
    def undo(self):
        """Desfaz a última edição confirmada."""
        return self._change({"undone": self.document.undo()})

    @tool(True)
    def redo(self):
        """Refaz a última edição desfeita."""
        return self._change({"redone": self.document.redo()})

    @tool(True)
    def create_checkpoint(self, name: str):
        """Registra uma versão nomeada e persistível do projeto."""
        return {"checkpoint": self.document.checkpoint(name)}

    @tool(True)
    def restore_checkpoint(self, name: str):
        """Torna ativa uma versão nomeada do projeto."""
        self.document.restore(name)
        return self.document.metadata()

    @tool()
    def get_history(self):
        """Lista entradas de desfazer e checkpoints persistentes."""
        return {"history": self.document.history, "checkpoints": self.document.checkpoint_labels.copy()}

    @tool()
    def render_preview(self, scale: int = 1, background: str = "transparente"):
        """Retorna PNG em escala inteira com o fundo escolhido."""
        return imaging.image_data(imaging.preview(self._pixels(), scale, background))

    @tool()
    def get_visual_feedback(self, scales: list[int] | None = None, background: str = "transparente",
                            include_matrix: bool = False):
        """Entrega imagens PNG, metadados, paleta e mapas de inspeção ao agente."""
        scales = list(imaging.SCALES) if scales is None else scales
        if len(scales) > 6 or len(set(scales)) != len(scales):
            raise ValueError("Forneça até seis escalas diferentes")
        pixels = self._pixels()
        result = {"sprite": self.document.metadata(), "images": [self.render_preview(s, background) for s in scales],
                  "analysis": self.analyze_sprite(include_maps=True), "regions": self.document.current.regions}
        if include_matrix:
            result["rgba"] = pixels
        return result

    @tool(True)
    def save_sprite(self, path: str):
        """Grava PNG nativo ou projeto editável dentro do workspace."""
        return self.export_sprite(path)

    @tool(True)
    def export_sprite(self, path: str, kind: str | None = None, scale: int = 1, columns: int = 8, group: bool = False):
        """Exporta PNG, JSON, paleta, ICO, GIF, APNG, spritesheet ou projeto."""
        destination = self.path(path)
        if (kind or destination.suffix.lstrip(".")).lower() == "sheet":
            self.path(str(destination.with_suffix(".json").relative_to(self.root)))
        data = imaging.export(self.document, destination, kind, scale, columns, group)
        data["path"] = str(destination.relative_to(self.root))
        return data

    @tool(True)
    def export_analysis(self, path: str):
        """Grava medições, estimativas e mapas do sprite em JSON."""
        imaging.json_file(self.path(path), self.analyze_sprite(include_maps=True))
        return {"path": path}

    @tool(True)
    def add_layer(self, name: str = "Camada"):
        """Cria uma camada transparente acima da ativa."""
        self.document.add_layer(name)
        return self.document.metadata()

    @tool(True)
    def configure_layer(self, settings: dict):
        """Define nome, visibilidade, opacidade, máscara ou bloqueio da camada."""
        self.document.layer_settings(**settings)
        return self.document.metadata()

    @tool(True)
    def select_frame_layer(self, frame: int | None = None, layer: int | None = None):
        """Muda o frame ou a camada ativa."""
        self.document.select(frame, layer)
        return self.document.metadata()

    @tool(True)
    def add_animation_frame(self, duplicate: bool = True, pixels: list[list] | None = None):
        """Insere um frame nativo em branco, duplicado ou com pixels fornecidos."""
        if pixels is not None and duplicate:
            raise ValueError("Para fornecer pixels, use duplicate=false")
        self.document.add_frame(duplicate, pixels)
        return self.document.metadata()

    @tool(True)
    def configure_frame(self, duration: int | None = None, clip: str | None = None, direction: str | None = None,
                        anchors: dict | None = None):
        """Configura duração em milissegundos, animação, direção ou âncoras."""
        self.document.frame_settings(duration, clip, direction, anchors)
        return self.document.metadata()

    @tool(True)
    def generate_animation(self, clip: str = "Idle", direction: str = "S", count: int = 6, duration: int = 100,
                           rectangle: list[int] | None = None, region: str | None = None):
        """Cria poses nativas editáveis por translações inteiras e efeitos específicos da ação."""
        frames = motion.append_sequence(self.document, clip, direction, count, duration, self._mask(rectangle, region))
        return {"frames": frames, "sprite": self.document.metadata()}

    @tool()
    def get_animation_frames(self, include_pixels: bool = False):
        """Lista frames, durações, âncoras, ações e direções."""
        return [{"index": i, "duration": frame.duration, "clip": frame.clip, "direction": frame.direction,
                 "anchors": frame.anchors, **({"rgba": self.document.composite(i)} if include_pixels else {})}
                for i, frame in enumerate(self.document.state.frames)]

    def _animation_strip(self, indices, scale, overlays=None):
        doc = self.document
        if (not isinstance(indices, list) or not 1 <= len(indices) <= 9
                or any(type(i) is not int or not 0 <= i < len(doc.state.frames) for i in indices)):
            raise ValueError("Escolha de 1 a 9 quadros existentes para a prévia")
        if type(scale) is not int or scale not in (1, 2):
            raise ValueError("Use a prévia em escala 1× ou 2×")
        frames = []
        for i in indices:
            base = doc.composite(i)
            if overlays and i in overlays:
                base = np.array(imaging.preview(base, scene=[(overlays[i], 0, 0)]))
            frames.append(base)
        return {"frames": indices, "durations_ms": [doc.state.frames[i].duration for i in indices],
                "image": imaging.image_data(imaging.context(frames[0], frames[1:], scale, "xadrez"))}

    @tool()
    def preview_animation_strip(self, frames: list[int], scale: int = 1):
        """Mostra até 9 poses em ordem e suas durações. A grade usa três colunas e não altera o projeto."""
        return self._animation_strip(frames, scale)

    @tool(True)
    def assemble_animation_clip(self, clip: str, direction: str, sources: list[int],
                                durations: list[int] | None = None):
        """Copia de 2 a 24 poses desenhadas para uma nova ação, na ordem de sources, mantendo camadas e âncoras."""
        frames = motion.assemble_clip(self.document, clip, direction, sources, durations)
        return {"frames": frames, "sprite": self.document.metadata()}

    @tool()
    def analyze_frame_consistency(self, clip: str | None = None, direction: str | None = None):
        """Mede tremulação, mudanças de paleta, proporções e deslocamentos por sequência."""
        groups = {}
        for index, item in enumerate(self.document.state.frames):
            if (clip is None or clip == item.clip) and (direction is None or direction == item.direction):
                groups.setdefault((item.clip, item.direction), []).append(index)
        reports = []
        for (action, facing), sequence in groups.items():
            frames = [self.document.composite(i) for i in sequence]
            feet = [motion.foot_anchor(self.document.state.frames[i], frame) for i, frame in zip(sequence, frames)]
            reports.append({"clip": action, "direction": facing, "frames": sequence, "foot_anchors": feet,
                            "loop_seam": analysis.compare(frames[-1], frames[0]) if len(frames) > 1 else None,
                            **analysis.temporal(frames)})
        return reports

    @tool(True)
    def normalize_animation(self, align_feet: bool = True, colors: int | None = None, contacts_only: bool = False):
        """Alinha o clipe. Com contacts_only, move apenas no eixo Y os quadros com âncora 'apoio'."""
        return motion.normalize_clip(self.document, align_feet, colors, contacts_only)

    @tool()
    def review_animation_geometry(self, reference_frame: int | None = None):
        """Mede mudanças de silhueta e de apoio por quadro, excluindo as camadas de efeito do estúdio."""
        return pose_review.review(self.document, reference_frame)

    @tool(True)
    def add_animation_effect(self, kind: str, radius: int = 6, position: list[int] | None = None,
                             whole_clip: bool = False):
        """Desenha Brilho, Faíscas, Corte, Impacto, Poeira ou Chama em uma camada independente."""
        return effects.add_effect(self.document, kind, radius, position, whole_clip)

    @tool()
    def preview_clip_effect(self, kind: str, start_frame: int, duration_ms: int, radius: int = 6,
                            anchor: str | None = None, color: list[int] | None = None):
        """Mostra amostras do efeito composto sobre a ação atual, a partir do quadro de início."""
        entries = effects.clip_effect_frames(self.document, kind, start_frame, duration_ms, radius, anchor, color)
        sampled = [entries[i] for i in np.linspace(0, len(entries)-1, min(9, len(entries)), dtype=int)]
        return self._animation_strip([i for i, _ in sampled], 1, dict(sampled))

    @tool(True)
    def add_clip_effect(self, kind: str, start_frame: int, duration_ms: int, radius: int = 6,
                        anchor: str | None = None, color: list[int] | None = None):
        """Aplica efeito nativo em camadas editáveis da ação atual, com início, duração e âncora por quadro."""
        return effects.add_clip_effect(self.document, kind, start_frame, duration_ms, radius, anchor, color)

    @tool(True)
    def generate_rig_animation(self, action: str, parts: dict, count: int = 6, duration: int = 100):
        """Cria poses articuladas a partir das camadas do quadro ativo."""
        return {"frames": rig.append_rig(self.document, action, parts, count, duration), "sprite": self.document.metadata()}

    @tool(True)
    def append_sprite_poses(self, paths: list[str], clip: str, durations: list[int] | None = None):
        """Insere poses PNG nativas aprovadas no projeto aberto."""
        if not 2 <= len(paths) <= 24 or durations is not None and len(durations) != len(paths):
            raise ValueError("Informe 2 a 24 poses e uma duração por arquivo")
        frames = [(imaging.load_pixels(self.path(path, True)), duration)
                  for path, duration in zip(paths, durations if durations is not None else [100]*len(paths))]
        return {"frames": art_direction.append_poses(self.document, frames, clip), "sprite": self.document.metadata()}

    @tool(True)
    def import_reference(self, path: str, name: str, category: str, source: str, license: str):
        """Importa uma referência com origem e licença/autorização declaradas."""
        return self.database.import_reference(imaging.load_pixels(self.path(path, True)), name, category, source, license)

    @tool()
    def find_similar_references(self, category: str = "", query: str = "", lighting: str = "", material: str = "",
                                max_colors: int | None = None, dark_outline: bool | None = None,
                                limit: int = 20, similar: bool = True, preference_profile: str = ""):
        """Busca referências por metadados, inspeção e distância entre descritores."""
        return self.database.find(self._pixels() if similar else None, category.lower(), query, lighting,
                                  material, max_colors, dark_outline, limit, preference_profile)

    @tool()
    def get_reference(self, reference_id: str, scales: list[int] | None = None):
        """Consulta uma referência autorizada com as prévias solicitadas."""
        data, pixels = self.database.reference(reference_id)
        return {**data, "images": [imaging.image_data(imaging.preview(pixels, s)) for s in
                                   ([1, 4] if scales is None else scales[:6])]}

    @tool(True)
    def create_style_profile(self, name: str, reference_ids: list[str], category: str = ""):
        """Agrega traços visuais de uma coleção de referências."""
        return self.database.style(name, reference_ids, category)

    @tool()
    def list_style_profiles(self):
        """Lista perfis visuais persistentes."""
        return self.database.styles()

    def _style(self, style_id):
        if style_id is None:
            return None
        for item in self.database.styles():
            if item["id"] == style_id:
                return item
        raise ValueError("Perfil de estilo inexistente")

    @tool(True)
    def export_dataset(self, directory: str, reference_ids: list[str]):
        """Exporta referências selecionadas com proveniência e licença no manifesto."""
        destination = self.path(directory)
        destination.mkdir(parents=True, exist_ok=True)
        for name in reference_ids:
            if len(name) != 32 or any(c not in "0123456789abcdef" for c in name):
                raise ValueError("Identificador de referência inválido")
            self.path(str((destination / (name + ".png")).relative_to(self.root)))
        self.path(str((destination / "manifest.json").relative_to(self.root)))
        return self.database.export_dataset(destination, reference_ids)

    @tool(True)
    def export_frames(self, directory: str):
        """Exporta todos os frames em PNG nativo com um manifesto de animação."""
        destination = self.path(directory)
        destination.mkdir(parents=True, exist_ok=True)
        entries = self.get_animation_frames()
        for item in entries:
            name = f"frame-{item['index']:03d}.png"
            path = self.path(str((destination / name).relative_to(self.root)))
            with imaging.atomic_file(path) as temporary:
                temporary.write_bytes(imaging.png_bytes(self.document.composite(item["index"])))
            item["file"] = name
        imaging.json_file(self.path(str((destination / "manifest.json").relative_to(self.root))), entries)
        return {"count": len(entries), "directory": directory}

    @tool()
    def generate_variation(self, prompt: str, width: int = 32, height: int = 32, seed: int = 0,
                           colors: list[list[int]] | None = None, constraints: dict | None = None,
                           style_id: str | None = None, use_references: bool = False, preference_profile: str = ""):
        """Gera uma proposta nativa original com semente e regiões semânticas."""
        style = self._style(style_id)
        if use_references and style is None:
            category = generation.interpret_prompt(prompt)["category"]
            selected = self.database.find(self._pixels(), category=category, limit=3,
                                          preference_profile=preference_profile)
            if selected:
                from collections import Counter
                counts = Counter()
                shapes = []
                lights = Counter()
                for item in selected:
                    data, _ = self.database.reference(item["id"])
                    report = data["analysis"]
                    for entry in report["measured"]["palette"]:
                        counts[tuple(entry["rgba"])] += entry["fraction"]
                    shapes.append(report["measured"]["silhouette"]["aspect_ratio"])
                    lights[report["estimated"]["lighting"]["direction"]] += 1
                style = {"palette": [c for c, _ in counts.most_common(12)], "reference_ids": [r["id"] for r in selected],
                         "aspect_ratio": float(np.mean(shapes)), "lighting": lights.most_common(1)[0][0]}
        result = generation.generate(prompt, width, height, seed, colors, constraints, style)
        return {"rgba": result.pixels, "regions": result.regions, "config": result.config,
                "references": (style or {}).get("reference_ids", []),
                "images": [imaging.image_data(imaging.preview(result.pixels, s)) for s in (1, 4)]}

    @tool()
    def generate_batch(self, prompt: str, width: int = 32, height: int = 32, count: int = 8, seed: int = 0,
                       workers: int = 1, colors: list[list[int]] | None = None, style_id: str | None = None):
        """Gera alternativas nativas independentes e ordenadas pela semente, com paralelismo opcional."""
        if not 1 <= count <= 64 or not 1 <= workers <= 4 or count * width * height > 1_000_000:
            raise ValueError("Use até 64 propostas, quatro workers e um milhão de posições no lote")
        style = self._style(style_id)
        def produce(index):
            result = generation.generate(prompt, width, height, seed + index, colors, style=style)
            return {"config": result.config, "rgba": result.pixels,
                    "preview": imaging.image_data(imaging.preview(result.pixels, 1))}
        if workers == 1:
            return [produce(index) for index in range(count)]
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="pixel-batch") as batch:
            return list(batch.map(produce, range(count)))

    @tool()
    def reconstruct_image(self, path: str, width: int, height: int, colors: int = 12, mode: str = "structure", seed: int = 0):
        """Reconstrói uma imagem de origem pela estrutura ou pelo baseline convencional."""
        source = imaging.load_pixels(self.path(path, True), native=False)
        result = generation.reconstruct(source, width, height, colors, mode, seed)
        return {"rgba": result, "mode": mode,
                "images": [imaging.image_data(imaging.preview(result, scale)) for scale in (1, 4)]}

    @tool()
    def recover_pixel_grid(self, path: str, colors: int = 16, width: int | None = None, height: int | None = None):
        """Sugere uma grade e uma paleta ou usa dimensões manuais para a prévia."""
        pixels, info = grid.recover(imaging.load_pixels(self.path(path, True), native=False), colors, width, height)
        return {**info, "rgba": pixels,
                "images": [imaging.image_data(imaging.preview(pixels, scale)) for scale in (1, 4)]}

    @tool()
    def preview_directed_sprite(self, path: str, width: int, height: int, colors: int = 16,
                                fixed_palette: list[list[int]] | None = None):
        """Prepara um candidato de imagem local na resolução e na paleta escolhidas."""
        source = imaging.load_pixels(self.path(path, True), native=False)
        pixels = art_direction.prepare(source, width, height, colors, fixed_palette or ())
        return {**art_direction.candidate(pixels),
                "images": [imaging.image_data(imaging.preview(pixels, scale)) for scale in (1, 4)]}

    @tool()
    def preview_pixel_review(self, patch: list[list], rectangle: list[int] | None = None,
                             region: str | None = None):
        """Valida sugestões locais antes de aplicar e preserva os pixels protegidos."""
        result = art_direction.review_patch(self.document, patch, self._mask(rectangle, region))
        before = self.document.active.pixels
        diff = [[x, y, before[y, x].tolist(), result["rgba"][y, x].tolist()] for x, y in result["changed"]]
        return {**result, "diff": diff,
                "images": [imaging.image_data(imaging.preview(result["rgba"], scale)) for scale in (1, 4)]}

    @tool(True)
    def apply_candidate(self, pixels: list[list], rectangle: list[int] | None = None,
                        region: str | None = None, regions: dict | None = None):
        """Aplica uma proposta respeitando escopo e proteções, como uma entrada no histórico."""
        candidate = matrix(pixels, self.document.shape)
        masks = {key: boolean_mask(value, self.document.shape[:2]) for key, value in (regions or {}).items()}
        with self.document.change("Aplicar candidato"):
            target = self._mask(rectangle, region)
            result = self.document.replace(candidate, target, "Aplicar candidato")
            if masks and result["changed"]:
                affected = np.zeros(self.document.shape[:2], bool)
                for x, y in result["changed"]:
                    affected[y, x] = True
                for key, value in masks.items():
                    previous = self.document.current.regions.get(key, np.zeros_like(affected))
                    self.document.set_region(key, (previous & ~affected) | (value & affected))
        return self._change(result)

    @tool()
    def create_candidate(self, pixels: list[list] | None = None):
        """Cria uma proposta independente do histórico editável."""
        from .knowledge import digest
        value = self._pixels(False) if pixels is None else matrix(pixels, self.document.shape)
        return {"id": digest(value), "rgba": value}

    @tool()
    def mutate_candidate(self, pixels: list[list], seed: int = 0, intensity: int = 2, strategy: str | None = None,
                         keep_silhouette: bool = True, rectangle: list[int] | None = None, region: str | None = None):
        """Muta uma proposta sem gravar no documento e respeita proteções."""
        original = matrix(pixels, self.document.shape)
        result, strategy = experiments.mutate(original, np.random.default_rng(seed), self.document.current.locks != 0,
                                              self._mask(rectangle, region), intensity, strategy, keep_silhouette)
        return {**self.create_candidate(result), "strategy": strategy, "diff": analysis.compare(original, result, True)}

    @tool()
    def evaluate_candidate(self, pixels: list[list], weights: dict | None = None, style_id: str | None = None,
                           preference_profile: str = "", category: str | None = None):
        """Mede objetivos individuais e a combinação de pesos configuráveis."""
        candidate = self.create_candidate(pixels)
        bias = self.database.preference_bias(preference_profile, experiments.CRITERIA) if preference_profile else None
        return experiments.evaluate(candidate["id"], candidate["rgba"], self._pixels(False),
                                    regions=self.document.current.regions, category=category,
                                    profile=self._style(style_id), weights=weights, bias=bias).summary()

    @tool()
    def rank_candidates(self, candidates: list[list], weights: dict | None = None):
        """Compara propostas em relação à camada ativa e retorna ranking e fronteira de Pareto."""
        if not 1 <= len(candidates) <= 128:
            raise ValueError("Informe entre 1 e 128 candidatos")
        values = [experiments.evaluate(str(i), matrix(candidate, self.document.shape), self._pixels(False),
                                       weights=weights) for i, candidate in enumerate(candidates)]
        return {"ranking": [v.summary() for v in sorted(values, key=lambda c: -c.value)],
                "pareto": [v.id for v in experiments.pareto(values)]}

    @tool(True)
    def refine_with_grid_model(self, region: str | None = None):
        """Executa o modelo de grade configurado pelo operador e devolve uma proposta protegida."""
        if self.grid_model is None:
            raise ValueError("Nenhum modelo de grade foi configurado")
        proposal = self.grid_model.generate(self._pixels(False))
        source = self._pixels(False)
        result, changed, blocked = self.document.permitted(proposal, self._mask(region=region))
        source[changed] = result[changed]
        return {"rgba": source, "blocked": Document._coordinates(blocked),
                "images": [imaging.image_data(imaging.preview(source, 1))]}

    @tool(True)
    def review_with_vision(self, instruction: str):
        """Envia prévias reais e contexto ao adaptador multimodal configurado pelo operador."""
        if self.vision is None:
            raise ValueError("Nenhum modelo multimodal foi configurado")
        return self.vision.review(instruction, self._pixels(), {"analysis": self.analyze_sprite(),
                                   "regions": list(self.document.current.regions), "locks": self.get_locked_regions()})

    @tool(True)
    def start_generation_experiment(self, config: dict, rectangle: list[int] | None = None, region: str | None = None,
                                    style_id: str | None = None, preference_profile: str = "",
                                    parent_experiment: str | None = None, parent_candidate: str | None = None):
        """Inicia uma busca assíncrona reproduzível com limite de tempo e iterações."""
        if any(not future.done() for _, future, _ in self._jobs.values()):
            raise ValueError("Aguarde ou cancele a execução em andamento")
        snapshot = Document(self.document.width, self.document.height)
        snapshot.state = copy.deepcopy(self.document.state)
        source = snapshot.active.pixels.copy()
        base = source
        config = dict(config)
        if (parent_experiment is None) != (parent_candidate is None):
            raise ValueError("Informe o experimento e o candidato de origem")
        style = self._style(style_id)
        if style:
            config["style"] = style
        config.setdefault("base_revision", self.document.revision)
        config["region"] = (self._mask(rectangle, region) & boolean_mask(
            config.get("region", np.ones(base.shape[:2], bool)), base.shape[:2])).tolist()
        supplied = boolean_mask(config.get("protected", np.zeros(base.shape[:2], bool)), base.shape[:2])
        config["protected"] = (supplied | ((snapshot.current.locks & FULL) != 0)).tolist()
        if config.get("model_calls") and self.vision is None:
            raise ValueError("Configure um adaptador multimodal")
        if preference_profile:
            config["preference_notes"] = [{"decision": record["decision"], "note": record["note"]}
                                          for record in self.database.preferences(preference_profile, 15)]
        bias = self.database.preference_bias(preference_profile, experiments.CRITERIA) if preference_profile else None
        def filter_pixels(pixels):
            proposed, changed, _ = snapshot.permitted(pixels)
            value = source.copy()
            value[changed] = proposed[changed]
            return value

        regions = snapshot.current.regions
        area = np.asarray(config["region"], bool)
        if parent_experiment is not None:
            _, proposal = self.database.candidate(parent_experiment, parent_candidate)
            proposal = matrix(proposal, snapshot.shape)
            proposal[~area | supplied] = source[~area | supplied]
            base = filter_pixels(proposal)
            config["branch"] = {"experiment_id": parent_experiment, "candidate_id": parent_candidate}
        elif config.get("prompt") and (config.get("initialize") or not (source[..., 3] > 0).any()):
            drafted = generation.generate(config["prompt"], snapshot.width, snapshot.height, config.get("seed", 0),
                                          style=style)
            drafted.pixels[supplied] = source[supplied]
            drafted.pixels[~area] = source[~area]
            base = filter_pixels(drafted.pixels)
            regions = {name: mask & area for name, mask in drafted.regions.items()}
            config.setdefault("category", drafted.config["category"])
            config["initialization"] = {**drafted.config, "region_names": list(drafted.regions),
                                        "changed": int(np.any(base != source, axis=-1).sum())}
        identifier = self.database.start_experiment(config)
        event = Event()
        vision = self.vision
        status = {"step": 0, "total": config.get("iterations", 30)}

        def progress(step, total, last):
            status.update({"step": step, "total": total, "last": last})

        def worker():
            try:
                report, items = experiments.run(base, config, event, progress, regions, bias, vision, filter_pixels)
            except Exception as error:
                report, items = {"status": "failed", "error": str(error), "config": config}, []
            self.database.save_experiment(identifier, report, items)
            return report

        self._jobs[identifier] = (event, self._executor.submit(worker), status)
        while len(self._jobs) > 32:
            self._jobs.popitem(last=False)
        return {"id": identifier, "status": "running"}

    @tool()
    def list_experiments(self):
        """Lista os experimentos salvos no laboratório."""
        return self.database.experiments()

    @tool()
    def get_experiment_results(self, experiment_id: str):
        """Consulta o estado, o histórico e o ranking do experimento."""
        item = self.database.experiment(experiment_id)
        job = self._jobs.get(experiment_id)
        if job:
            if job[1].done() and job[1].exception():
                return {**item, "status": "failed", "report": {"error": str(job[1].exception())}}
            item["progress"] = dict(job[2])
        return item

    @tool(True)
    def cancel_experiment(self, experiment_id: str):
        """Solicita cancelamento entre avaliações e preserva candidatos já produzidos."""
        job = self._jobs.get(experiment_id)
        if not job or job[1].done():
            return {"requested": False, "status": self.database.experiment(experiment_id)["status"]}
        job[0].set()
        return {"requested": True}

    @tool()
    def get_experiment_candidate(self, experiment_id: str, candidate_id: str):
        """Recupera a matriz, a imagem e os critérios de um candidato salvo."""
        data, pixels = self.database.candidate(experiment_id, candidate_id)
        return {**data, "rgba": pixels, "images": [imaging.image_data(imaging.preview(pixels, s)) for s in (1, 4)]}

    @tool(True)
    def export_experiment(self, experiment_id: str, path: str):
        """Grava o relatório reprodutível de um experimento."""
        imaging.json_file(self.path(path), self.database.experiment(experiment_id))
        return {"path": path}

    @tool()
    def render_context(self, background: str = "inventário", scale: int = 4, companion_ids: list[str] | None = None):
        """Renderiza o sprite em um cenário com referências selecionadas em células vizinhas."""
        current = self._pixels()
        companions = [self.database.reference(identifier)[1] for identifier in (companion_ids or [])[:8]]
        return imaging.image_data(imaging.context(current, companions, scale, background))

    @tool(True)
    def record_preference(self, profile: str, decision: str, left_id: str | None = None, right_id: str | None = None,
                          context: dict | None = None, note: str = ""):
        """Registra aprovação, rejeição ou preferência explícita entre alternativas."""
        identifier = self.database.record_preference(profile, decision, left_id, right_id, context, note)
        return {"id": identifier}

    @tool()
    def get_preferences(self, profile: str):
        """Consulta avaliações persistentes e o ajuste estatístico dos critérios."""
        return {"records": self.database.preferences(profile),
                "bias": self.database.preference_bias(profile, experiments.CRITERIA)}

    @tool(True)
    def save_work_session(self, title: str, state: dict, session_id: str | None = None, project_path: str | None = None):
        """Persiste objetivos, decisões e, opcionalmente, o projeto associado à sessão."""
        if project_path is not None:
            target = self.path(project_path)
            if target.suffix.lower() != ".pixelstudio":
                raise ValueError("Use a extensão .pixelstudio para retomar o projeto")
            imaging.save_project(self.document, target)
            state = {**state, "project_path": project_path, "sprite": self.document.metadata()}
        return {"id": self.database.save_session(title, state, session_id)}

    @tool(True)
    def append_session_event(self, session_id: str, category: str, payload: dict):
        """Registra uma hipótese, falha, aprovação ou próxima ação."""
        self.database.append_event(session_id, category, payload)
        return {"id": session_id, "category": category}

    @tool()
    def list_work_sessions(self):
        """Lista sessões disponíveis para retomada."""
        return self.database.sessions()

    @tool()
    def get_work_session(self, session_id: str):
        """Consulta objetivos, restrições, decisões e eventos anteriores."""
        return self.database.session(session_id)

    @tool(True)
    def resume_work_session(self, session_id: str):
        """Retoma uma sessão e carrega o projeto associado quando existe."""
        data = self.database.session(session_id)
        path = data["state"].get("project_path")
        if path:
            self.load_sprite(path)
        return {**data, "sprite": self.document.metadata()}
