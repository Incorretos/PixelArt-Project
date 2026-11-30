"""Ponte de JSON-RPC da janela ativa para a thread de eventos do Qt."""
from dataclasses import dataclass, field
from secrets import token_urlsafe
from threading import Event, Thread

from PySide6.QtCore import QObject, Signal, Slot

from ..motion import clip_frames
from ..transport import http_server

REPLACE = {"create_sprite", "load_sprite", "import_spritesheet", "import_animation", "import_sprite_prompt_sheets",
           "resume_work_session"}
DESKTOP_EXCLUDED = {"review_with_vision", "refine_with_grid_model", "generate_batch"}


def apply_window_tool(studio, method, arguments, writing):
    """Aplica uma ferramenta na thread do editor e sincroniza o documento visível."""
    prior = studio.doc
    revision, frame, layer = prior.revision, prior.state.frame, prior.state.layer
    if writing and prior._before is not None:
        raise ValueError("Conclua a operação em curso no editor")
    if method == "show_sprite_prompt":
        recipe = studio.service.call("build_sprite_prompt", arguments)
        studio.switch(studio.prompts_mode)
        studio.prompt_page.show_draft(recipe)
        return recipe
    if method == "set_animation_playback":
        if set(arguments) - {"playing", "scope"} or type(arguments.get("playing")) is not bool:
            raise ValueError("Informe playing como verdadeiro ou falso")
        scope = arguments.get("scope", "clip")
        if scope not in ("clip", "all"):
            raise ValueError("Informe scope como clip ou all")
        if arguments["playing"]:
            frames = prior.state.frames if scope == "all" else clip_frames(prior)
            if len(frames) < 2:
                raise ValueError("São necessários pelo menos dois quadros no escopo selecionado")
            studio.set_playback_scope(scope)
            if not studio.playing:
                studio.start_play()
        else:
            studio.stop_play()
        return {"playing": studio.playing, "scope": studio.playback_scope,
                "clip": prior.current.clip, "direction": prior.current.direction}
    if method in REPLACE and studio.dirty:
        raise ValueError("Salve o projeto atual no estúdio antes de substituí-lo remotamente")
    result = studio.service.call(method, arguments)
    current = studio.service.document
    if current is not prior:
        path = arguments.get("path") if method == "load_sprite" else (
            result.get("state", {}).get("project_path") if method == "resume_work_session" else None)
        saved = studio.service.path(path) if path and path.lower().endswith(".pixelstudio") else None
        studio.set_doc(current, path=saved, dirty=method != "load_sprite" and method != "resume_work_session")
    elif (revision, frame, layer) != (current.revision, current.state.frame, current.state.layer):
        studio.dirty |= current.revision != revision
        if frame != current.state.frame:
            studio.canvas.selection = studio.canvas.proposal_diff = None
        studio.work.invalidate()
        studio.update_all()
    elif method == "create_checkpoint":
        studio.dirty = True
        studio.update_status()
    elif method in {"save_sprite", "export_sprite"} and result.get("kind") == "pixelstudio":
        studio.path = studio.service.path(result["path"])
        studio.dirty = False
        studio.update_status()
    return result


@dataclass
class Request:
    method: str
    arguments: dict
    done: Event = field(default_factory=Event)
    expired: bool = False
    error: Exception | None = None
    value: object = None


class LiveApi(QObject):
    requested = Signal(object)

    def __init__(self, studio, port):
        super().__init__(studio)
        self.studio = studio
        self.token = token_urlsafe(32)
        self.requested.connect(self._handle)
        self.server = http_server(self, port, self.token)
        self.thread = Thread(target=self.server.serve_forever, daemon=True, name="pixelstudio-local-rpc")
        self.thread.start()

    def registry(self):
        return {k: v for k, v in self.studio.service.registry().items() if k not in DESKTOP_EXCLUDED}

    def list_tools(self):
        return list(self.registry().values())

    def call(self, name, args):
        request = Request(name, args)
        self.requested.emit(request)
        if not request.done.wait(35):
            request.expired = True
            raise TimeoutError("A janela não conseguiu responder no tempo do cliente")
        if request.error:
            raise request.error
        return request.value

    @Slot(object)
    def _handle(self, request):
        if request.expired:
            return
        try:
            specification = self.registry().get(request.method)
            if specification is None:
                raise ValueError("Ferramenta indisponível na API da janela")
            request.value = apply_window_tool(self.studio, request.method, request.arguments,
                                              not specification["annotations"]["readOnlyHint"])
        except Exception as error:
            request.error = error
        finally:
            request.done.set()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
