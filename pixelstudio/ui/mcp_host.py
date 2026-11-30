"""Servidor IPC do estúdio. As mutações operam no documento ativo, na thread Qt."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from copy import copy, deepcopy
from dataclasses import dataclass
from pathlib import Path
from secrets import compare_digest, token_hex, token_urlsafe
from threading import RLock
import json
import os

import numpy as np
from PySide6.QtCore import QLockFile, QObject, QTimer, Qt, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from ..desktop_mcp import MAX_REPLY, desktop_registry, endpoint_file
from ..imaging import json_file
from ..transport import MAX_BODY, parse
from .live_api import apply_window_tool

BACKGROUND = {"analyze_frame_consistency", "analyze_patches", "analyze_sensitivity", "analyze_sprite",
              "compare_native_resolution", "compare_sprites", "find_similar_references", "generate_batch",
              "generate_variation", "get_visual_feedback", "learn_patch_vocabulary", "rank_candidates",
              "reconstruct_image", "recover_pixel_grid", "preview_directed_sprite", "preview_pixel_review",
              "render_context", "render_preview", "preview_animation_strip", "preview_clip_effect",
              "review_animation_geometry", "review_sprite_prompt_sheets"}
EXPORT_EXTENSIONS = {"pixelstudio": {".pixelstudio"}, "png": {".png"}, "ico": {".ico"}, "gif": {".gif"},
                     "apng": {".apng", ".png"}, "json": {".json"}, "palette": {".json", ".palette"},
                     "gpl": {".gpl"}, "sheet": {".png"}}


@dataclass
class Call:
    socket: QLocalSocket
    tool: str
    arguments: dict
    client: str
    writing: bool
    generation: int
    activity: object = None


class WindowAlreadyOpen(RuntimeError):
    pass


class WindowMcp(QObject):
    completed = Signal(object, object, object)

    def __init__(self, studio):
        super().__init__(studio)
        self.studio = studio
        self.endpoint = endpoint_file(studio.workspace)
        self.endpoint.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt":
            self.endpoint.parent.chmod(0o700)
        self.lock = QLockFile(str(self.endpoint.with_suffix(".lock")))
        self.lock.setStaleLockTime(0)
        if not self.lock.tryLock(0):
            raise WindowAlreadyOpen("Já existe uma janela do Pixel Studio para esta pasta")
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.setMaxPendingConnections(18)
        self.token = token_urlsafe(32)
        self.name = "pixelstudio-" + token_hex(16)
        try:
            if not self.server.listen(self.name):
                raise OSError(self.server.errorString())
            json_file(self.endpoint, {"socket": self.name, "token": self.token})
        except (OSError, ValueError):
            self.server.close()
            self.lock.unlock()
            raise
        self.connections = set()
        self.queue = deque()
        self.busy_background = False
        self.closed = False
        self.generation = 0
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pixel-mcp-inspection")
        self.server.newConnection.connect(self.accept)
        self.completed.connect(self.finish_background, Qt.ConnectionType.QueuedConnection)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.run_next)

    def accept(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            if len(self.connections) >= 18:
                socket.abort()
                socket.deleteLater()
                continue
            self.connections.add(socket)
            socket.setReadBufferSize(MAX_BODY + 2)
            timeout = QTimer(socket)
            timeout.setSingleShot(True)
            timeout.timeout.connect(socket.abort)
            timeout.start(8000)
            socket.disconnected.connect(lambda peer=socket: self.disconnected(peer))
            socket.readyRead.connect(lambda peer=socket, deadline=timeout: self.receive(peer, deadline))
            self.receive(socket, timeout)

    def disconnected(self, socket):
        self.connections.discard(socket)
        socket.deleteLater()

    def receive(self, socket, timeout):
        if not socket.canReadLine() and socket.bytesAvailable() <= MAX_BODY:
            return
        timeout.stop()
        socket.readyRead.disconnect()
        try:
            raw = bytes(socket.readLine(MAX_BODY + 2))
            if len(raw) > MAX_BODY + 1 or not raw.endswith(b"\n"):
                raise ValueError("Chamada MCP grande demais")
            payload = parse(raw)
            if not isinstance(payload, dict):
                raise ValueError("Mensagem IPC inválida")
            token = payload.get("token")
            if not isinstance(token, str) or not compare_digest(token.encode(), self.token.encode()):
                raise PermissionError("Credencial local inválida")
            if not self.studio.mcp_access.isChecked():
                raise PermissionError("O acesso MCP está pausado no estúdio")
            name, arguments = payload.get("tool"), payload.get("arguments")
            read_only = payload.get("read_only")
            if not isinstance(name, str) or not isinstance(arguments, dict) or type(read_only) is not bool:
                raise ValueError("Chamada MCP inválida")
            spec = desktop_registry(read_only).get(name)
            if spec is None:
                raise PermissionError("Ferramenta indisponível no MCP ao vivo com estas permissões")
            client = payload.get("client")
            client = "".join(ch for ch in client[:90] if ch.isprintable()).strip() if isinstance(client, str) else ""
            self.queue.append(Call(socket, name, arguments, client or "Cliente MCP",
                                   not spec["annotations"]["readOnlyHint"], self.generation))
        except (ValueError, OSError, TypeError, RecursionError) as exc:
            self.reply(socket, error=str(exc))
            return
        self.schedule()

    def schedule(self):
        if (self.queue and not self.timer.isActive()
                and not (self.busy_background and self.queue[0].tool in BACKGROUND)):
            self.timer.start(self.studio.mcp_pace.value() if self.studio.mcp_follow.isChecked() else 0)

    def run_next(self):
        if not self.queue:
            return
        call = self.queue.popleft()
        if call.socket in self.connections:
            if call.generation != self.generation or not self.studio.mcp_access.isChecked():
                self.reply(call.socket, error="O acesso MCP está pausado no estúdio")
            else:
                self.execute(call)
        self.schedule()

    def execute(self, call):
        studio = self.studio
        call.activity = studio.start_mcp_activity(call.client, call.tool)
        try:
            if call.tool in {"save_sprite", "export_sprite", "export_analysis", "export_experiment"}:
                path = call.arguments.get("path")
                if isinstance(path, str):
                    suffix = Path(path).suffix.casefold()
                    if call.tool in {"export_analysis", "export_experiment"}:
                        allowed = {".json"}
                    else:
                        kind = call.arguments.get("kind") or suffix.lstrip(".")
                        allowed = EXPORT_EXTENSIONS.get(kind.casefold(), set()) if isinstance(kind, str) else set()
                    if suffix not in allowed:
                        raise ValueError("A extensão do destino deve corresponder ao formato exportado")
            config = call.arguments.get("config")
            if call.tool == "start_generation_experiment" and isinstance(config, dict) and config.get("model_calls"):
                raise PermissionError("O MCP ao vivo usa apenas avaliação local")
            if call.tool == "get_animation_frames" and call.arguments.get("include_pixels"):
                if studio.doc.width * studio.doc.height * len(studio.doc.state.frames) > 1_000_000:
                    raise ValueError("Consulte os pixels de um frame por vez")
            if call.tool in BACKGROUND:
                # A cópia é feita no Qt; o worker lê somente esse estado estável.
                document = copy(studio.doc)
                document.state = deepcopy(studio.doc.state)
                service = copy(studio.service)
                service.document = document
                service._lock = RLock()
                future = self.worker.submit(service.call, call.tool, call.arguments)
                self.busy_background = True
                future.add_done_callback(lambda result: self.background_done(call, result))
                return
            prior = studio.doc
            placement = (prior.revision, prior.state.frame, prior.state.layer)
            before = prior.active.pixels.copy() if call.writing else None
            result = apply_window_tool(studio, call.tool, call.arguments, call.writing)
            after = studio.doc
            document_changed = after is not prior or placement != (after.revision, after.state.frame, after.state.layer)
            pixels = None
            if (before is not None and prior is after and before.shape == after.active.pixels.shape
                    and placement[1:] == (after.state.frame, after.state.layer)):
                pixels = np.any(before != after.active.pixels, axis=-1)
            if call.tool == "start_generation_experiment":
                studio.work.track_experiment(result["id"])
            self.finish(call, result, document_changed=document_changed, pixels=pixels)
        except Exception as exc:
            self.finish(call, error=str(exc))

    def background_done(self, call, future):
        if self.closed:
            return
        try:
            result = future.result()
        except Exception as exc:
            self.completed.emit(call, str(exc), None)
        else:
            self.completed.emit(call, None, result)

    def finish_background(self, call, error, result):
        self.busy_background = False
        if not self.closed:
            self.finish(call, result, error)
            self.schedule()

    def finish(self, call, result=None, error=None, document_changed=False, pixels=None):
        studio = self.studio
        if call.generation == self.generation and studio.mcp_access.isChecked():
            studio.finish_mcp_activity(call.activity, call.tool, error, result, document_changed, pixels)
        else:
            error = "O acesso MCP foi pausado durante a operação"
        self.reply(call.socket, result, error)

    def pause(self):
        self.generation += 1
        while self.queue:
            call = self.queue.popleft()
            self.reply(call.socket, error="O acesso MCP está pausado no estúdio")

    def reply(self, socket, result=None, error=None):
        if socket not in self.connections:
            return
        try:
            message = json.dumps({"result": result} if error is None else {"error": error},
                                 ensure_ascii=False, allow_nan=False).encode("utf-8")
            if len(message) >= MAX_REPLY:
                raise ValueError("Resposta do estúdio excedeu o limite do MCP ao vivo")
        except (ValueError, TypeError, RecursionError) as exc:
            message = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
        socket.write(message + b"\n")
        socket.disconnectFromServer()

    def close(self):
        self.closed = True
        self.timer.stop()
        self.server.close()
        for socket in tuple(self.connections):
            socket.abort()
        self.queue.clear()
        self.worker.shutdown(wait=False, cancel_futures=True)
        try:
            self.endpoint.unlink(missing_ok=True)
        finally:
            self.lock.unlock()
