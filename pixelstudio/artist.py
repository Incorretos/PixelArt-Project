"""Conector opcional para imagens e animações do Retro Diffusion."""
from dataclasses import dataclass, field
from io import BytesIO
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, build_opener
import base64
import binascii
import json
import re

import numpy as np
from PIL import Image

from .imaging import png_bytes
from .models import _NoRedirect

BASE_URL = "https://api.retrodiffusion.ai/v2/inferences"
ACTIONS = {"Idle": "idle", "Caminhada": "walking", "Ataque": "attack"}


@dataclass(frozen=True)
class RetroDiffusion:
    token: str = field(repr=False)
    style: str = "rd_core__default"

    def __post_init__(self):
        if not self.token or any(c.isspace() for c in self.token):
            raise ValueError("Informe a chave do Retro Diffusion")
        if self.style not in ("rd_core__default", "rd_pro__default"):
            raise ValueError("Escolha RD Core ou RD Pro")

    def _request(self, suffix="", payload=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"X-RD-Token": self.token, "Content-Type": "application/json"}
        try:
            with build_opener(_NoRedirect()).open(Request(BASE_URL + suffix, data, headers), timeout=25) as response:
                raw = response.read(10_000_001)
        except HTTPError as exc:
            raise ValueError(f"Retro Diffusion respondeu com HTTP {exc.code}. Confira a chave, o saldo ou o pedido.") from exc
        if len(raw) > 10_000_000:
            raise ValueError("A resposta do gerador excedeu o limite")
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError("Resposta do gerador fora do contrato")
        return result

    def _infer(self, payload):
        accepted = self._request(payload=payload)
        status = accepted.get("status")
        if status == "accepted":
            task = accepted.get("task_id")
            if not isinstance(task, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", task):
                raise ValueError("O gerador devolveu um identificador inválido")
            deadline = monotonic() + 180
            while monotonic() < deadline:
                sleep(2)
                current = self._request("/tasks/" + task)
                if current.get("status") == "succeeded":
                    return current.get("result")
                if current.get("status") not in ("pending", "running"):
                    raise ValueError("O provedor não concluiu a geração. Confira o histórico da sua conta.")
            raise ValueError("Tempo de espera excedido. Confira o histórico da sua conta antes de repetir.")
        if "base64_images" in accepted:
            return accepted
        raise ValueError("Resposta do gerador fora do contrato")

    @staticmethod
    def _outputs(result, limit):
        outputs = result.get("base64_images") if isinstance(result, dict) else None
        if not isinstance(outputs, list) or not 1 <= len(outputs) <= limit:
            raise ValueError("O provedor não enviou as imagens incorporadas esperadas")
        for value in outputs:
            if not isinstance(value, str) or len(value) > 5_000_000:
                raise ValueError("Imagem do provedor fora do limite")
            try:
                yield BytesIO(base64.b64decode(value, validate=True))
            except binascii.Error as exc:
                raise ValueError("Codificação de imagem inválida") from exc

    def generate(self, brief, count, seed, reference=None, colors=()):
        if min(brief.width, brief.height) < 12 or type(count) is not int or not 1 <= count <= 4:
            raise ValueError("O gerador aceita de 1 a 4 imagens, com ao menos 12 pixels por eixo")
        if type(seed) is not int or not 0 <= seed <= 2_147_483_647:
            raise ValueError("Semente inválida")
        data = {"prompt": brief.prompt(reference is not None), "prompt_style": self.style,
                "width": brief.width, "height": brief.height, "num_images": count, "seed": seed, "remove_bg": True}
        if reference is not None:
            data["reference_images"] = [base64.b64encode(png_bytes(reference)).decode("ascii")]
        if colors:
            data["input_palette"] = base64.b64encode(png_bytes(np.asarray([colors], np.uint8))).decode("ascii")
        images = []
        for stream in self._outputs(self._infer(data), count):
            with Image.open(stream, formats=("PNG",)) as image:
                if max(image.size) > 1024:
                    raise ValueError("Dimensões de imagem inesperadas")
                images.append(np.array(image.convert("RGBA")))
        return images

    def animate(self, pixels, action, count, direction):
        h, w = pixels.shape[:2]
        if (action not in ACTIONS or count not in (4, 6, 8, 10, 12, 16)
                or not all(32 <= side <= 256 for side in (w, h))):
            raise ValueError("Use uma ação disponível, 4 a 16 quadros e de 32 a 256 pixels por eixo")
        data = {"prompt": direction, "prompt_style": "rd_advanced_animation__" + ACTIONS[action],
                "width": w, "height": h, "num_images": 1, "frames_duration": count,
                "input_image": base64.b64encode(png_bytes(pixels)).decode("ascii")}
        stream = next(self._outputs(self._infer(data), 1))
        with Image.open(stream, formats=("GIF",)) as image:
            if image.size != (w, h) or not 2 <= image.n_frames <= 24:
                raise ValueError("O GIF retornado tem resolução ou número de quadros incompatível")
            frames = []
            for index in range(image.n_frames):
                image.seek(index)
                duration = max(10, min(60000, image.info.get("duration", 100)))
                frames.append((np.array(image.convert("RGBA")), duration))
        return frames
