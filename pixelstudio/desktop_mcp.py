"""Cliente stdio para o MCP do estúdio e descoberta privada por workspace."""
from hashlib import sha256
from pathlib import Path
import json
import os
import subprocess
import sys
import time

from .service import Service
from .transport import MAX_BODY

MAX_REPLY = 48_000_000
TIMEOUT = 85
EXCLUDED = {"begin_transaction", "commit_transaction", "rollback_transaction",
            "review_with_vision", "refine_with_grid_model"}


def default_workspace():
    return Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local" / "share") / "PixelStudio"


def endpoint_file(workspace):
    key = os.path.normcase(str(Path(workspace).resolve()))
    digest = sha256(key.encode("utf-8")).hexdigest()[:32]
    return default_workspace() / ".mcp" / (digest + ".json")


def desktop_registry(read_only=False):
    registry = {name: spec for name, spec in Service.registry().items()
                if name not in EXCLUDED and (not read_only or spec["annotations"]["readOnlyHint"])}
    if not read_only:
        registry["show_sprite_prompt"] = {
            "name": "show_sprite_prompt",
            "description": "Preenche o configurador de prompts na janela e devolve o pedido por folha.",
            "inputSchema": registry["build_sprite_prompt"]["inputSchema"],
            "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
        }
        registry["set_animation_playback"] = {
            "name": "set_animation_playback",
            "description": "Reproduz ou pausa na janela visível. Ao iniciar, scope=all toca a linha do tempo inteira; "
                           "o padrão scope=clip toca a ação e direção do quadro atual.",
            "inputSchema": {"type": "object", "properties": {
                                "playing": {"type": "boolean"},
                                "scope": {"type": "string", "enum": ["clip", "all"], "default": "clip"},
                            },
                            "required": ["playing"], "additionalProperties": False},
            "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
        }
    return registry


def launch_studio(workspace):
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).with_name("PixelArtStudio.exe")
        command = [str(executable)]
        cwd = executable.parent
    else:
        command = [sys.executable, "-m", "pixelstudio"]
        cwd = Path(__file__).resolve().parents[1]
    command += ["--workspace", str(workspace), "gui"]
    options = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        options["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    return subprocess.Popen(command, cwd=cwd, **options)


class DesktopClient:
    instructions = (
        "O Pixel Studio é um editor de sprites. Quando pedirem um sprite no programa em linguagem natural, use este MCP: "
        "consulte get_sprite_prompt_options, traduza o pedido para as opções e use show_sprite_prompt para exibir "
        "o plano na janela. Exemplo: 'cachorro subindo uma árvore' vira subject descrevendo cachorro e tronco e "
        "actions=['climb']; um item ou pose única vira actions=['still']. Escolha valores adequados se o usuário "
        "não informar dimensões ou direções. Use build_sprite_prompt se só precisar do texto. "
        "Para arte gerada, use ImageGen se o cliente disponibilizar essa ferramenta: aprove uma referência consistente, "
        "gere a grade com o prompt de cada folha e confira visualmente a ordem. Copie os PNGs para o workspace "
        "autorizado e use review_sprite_prompt_sheets com as opções e caminhos relativos na ordem planejada. "
        "Revise os avisos de escala e chão e gere novamente só as tomadas com problema. "
        "Chame import_sprite_prompt_sheets para montar os clipes e review_animation_geometry depois dos ajustes. "
        "Use preview_animation_strip para inspecionar as poses e "
        "set_animation_playback para reproduzir na janela, com scope='all' para toda a linha do tempo. "
        "Use add_clip_effect com uma âncora e um quadro "
        "de contato se o pedido incluir efeitos. Se o cliente não tiver um gerador de imagens, desenhe com set_pixels "
        "em chamadas sucessivas, ou informe a limitação. Preserve projetos abertos com edições não salvas. "
        "Nenhuma ferramenta deste MCP executa o texto do prompt."
    )

    def __init__(self, workspace=None, read_only=False):
        self.workspace = Path(workspace or default_workspace()).resolve()
        if workspace is not None and not self.workspace.is_dir():
            raise ValueError("A pasta autorizada para MCP precisa existir")
        self.read_only = read_only
        self.client = "Cliente MCP"
        self.endpoint = endpoint_file(self.workspace)
        self._qt = None

    def list_tools(self):
        return list(desktop_registry(self.read_only).values())

    def set_client_info(self, info):
        self.client = "Cliente MCP"
        if isinstance(info, dict):
            name = info.get("title") or info.get("name")
            if isinstance(name, str) and name.strip():
                self.client = name

    def _connect(self):
        from PySide6.QtNetwork import QLocalSocket
        try:
            metadata = json.loads(self.endpoint.read_text(encoding="utf-8"))
            name, token = metadata["socket"], metadata["token"]
            if (not isinstance(name, str) or not name.startswith("pixelstudio-") or len(name) != 44
                    or any(char not in "0123456789abcdef" for char in name[12:])
                    or not isinstance(token, str) or len(token) != 43):
                return None
        except (OSError, ValueError, TypeError, KeyError):
            return None
        socket = QLocalSocket()
        socket.connectToServer(name)
        if not socket.waitForConnected(350):
            return None
        return socket, token

    def call(self, name, args):
        if not isinstance(name, str) or name not in desktop_registry(self.read_only):
            raise PermissionError("Ferramenta indisponível no MCP ao vivo com estas permissões")
        from PySide6.QtCore import QCoreApplication
        self._qt = QCoreApplication.instance() or QCoreApplication(["pixelstudio-mcp"])
        connection = self._connect()
        if connection is None:
            launch_studio(self.workspace)
            deadline = time.monotonic() + 25
            while connection is None and time.monotonic() < deadline:
                time.sleep(.12)
                connection = self._connect()
            if connection is None:
                raise RuntimeError("O estúdio não abriu a conexão MCP para esta pasta")
        socket, token = connection
        try:
            body = json.dumps({"token": token, "tool": name, "arguments": args, "client": self.client,
                               "read_only": self.read_only}, ensure_ascii=False, allow_nan=False).encode("utf-8")
            if len(body) > MAX_BODY:
                raise ValueError("Chamada MCP grande demais")
            socket.write(body + b"\n")
            deadline = time.monotonic() + TIMEOUT
            data = bytearray()
            while True:
                if socket.bytesAvailable():
                    data.extend(bytes(socket.readAll()))
                    if len(data) > MAX_REPLY:
                        raise ValueError("Resposta do estúdio excedeu o limite do MCP ao vivo")
                    if data.endswith(b"\n"):
                        break
                remaining = int((deadline - time.monotonic()) * 1000)
                if remaining <= 0 or not socket.waitForReadyRead(remaining):
                    if socket.bytesAvailable():
                        continue
                    raise RuntimeError("A conexão com a janela terminou antes da resposta")
            result = json.loads(data)
            if "error" in result:
                raise ValueError(result["error"])
            return result["result"]
        finally:
            socket.abort()
