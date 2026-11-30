"""CLI, JSON-RPC em loopback e MCP por stdio."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import compare_digest, token_urlsafe
import argparse
import json
import os
import sys

from . import __version__
from .models import CompatibleVision, load_grid_model
from .service import Service

MAX_BODY = 12_000_000
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
SERVER = {"name": "pixelstudio", "title": "Pixel Art Intelligence Studio", "version": __version__}
USAGE = "Edite matrizes RGBA em coordenadas nativas. Use ferramentas agrupadas para operações atômicas."
MODERN = "2026-07-28"
META = "io.modelcontextprotocol/"


def parse(raw):
    def reject(value):
        raise ValueError("Valores JSON precisam ser finitos")
    return json.loads(raw, parse_constant=reject)


def error(identifier, code, message):
    return {"jsonrpc": "2.0", "id": identifier, "error": {"code": code, "message": message}}


def _mcp_content(value, images):
    if isinstance(value, dict):
        if all(key in value for key in ("mimeType", "width", "height", "data")):
            images.append({"type": "image", "mimeType": value["mimeType"], "data": value["data"]})
            return {key: item for key, item in value.items() if key != "data"} | {"content_image": len(images)}
        return {key: _mcp_content(item, images) for key, item in value.items()}
    if isinstance(value, list):
        return [_mcp_content(item, images) for item in value]
    return value


def _mcp_result(value, is_error=False):
    images = []
    value = _mcp_content(value, images)
    obj = value if isinstance(value, dict) else {"result": value}
    return {"content": [{"type": "text", "text": json.dumps(obj, ensure_ascii=False, allow_nan=False)}, *images],
            "structuredContent": obj, "isError": is_error}


def dispatch(service, request, mcp=False, http=False):
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
        return error(None, -32600, "JSON-RPC inválido")
    identifier, method = request.get("id"), request["method"]
    if "id" not in request:
        return None
    if identifier is not None and type(identifier) not in (int, str):
        return error(None, -32600, "ID inválido")
    params = request.get("params", {})
    if not isinstance(params, dict):
        return error(identifier, -32602, "params deve ser um objeto")
    meta = params.get("_meta")
    meta = meta if isinstance(meta, dict) else {}
    modern_version = meta.get(META + "protocolVersion")
    modern = mcp and (modern_version is not None or method == "server/discover")
    if modern and modern_version != MODERN and not (modern_version is None and method == "server/discover"):
        result = error(identifier, -32022, "Unsupported protocol version")
        result["error"]["data"] = {"supported": [MODERN, *LEGACY], "requested": modern_version}
        return result
    if mcp and (modern or method == "initialize") and hasattr(service, "set_client_info"):
        client = meta.get(META + "clientInfo") if modern else params.get("clientInfo")
        service.set_client_info(client)
    instructions = getattr(service, "instructions", USAGE)
    try:
        if method == "ping":
            result = {}
        elif mcp and method == "server/discover":
            result = {"supportedVersions": [MODERN, *LEGACY], "capabilities": {"tools": {}},
                      "instructions": instructions}
        elif mcp and method == "initialize" and not modern:
            requested = params.get("protocolVersion")
            result = {"protocolVersion": requested if requested in LEGACY else LEGACY[0],
                      "serverInfo": SERVER, "capabilities": {"tools": {}}, "instructions": instructions}
        elif mcp and method == "tools/list":
            result = {"tools": service.list_tools()}
        elif mcp and method == "tools/call":
            try:
                result = _mcp_result(service.call(params["name"], params.get("arguments", {})))
            except (ValueError, OSError, KeyError, TypeError, IndexError, RuntimeError) as exc:
                result = _mcp_result({"error": str(exc)}, True)
        elif http and method == "list_tools":
            result = service.list_tools()
        elif http and method in service.registry():
            if method in ("begin_transaction", "commit_transaction", "rollback_transaction"):
                raise ValueError("Use apply_transaction no transporte HTTP")
            result = service.call(method, params)
        else:
            return error(identifier, -32601, "Método desconhecido")
        if modern:
            result["_meta"] = {META + "serverInfo": SERVER}
        json.dumps(result, allow_nan=False)
        return {"jsonrpc": "2.0", "id": identifier, "result": result}
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        return error(identifier, -32602, str(exc))
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return error(identifier, -32603, "Falha interna")


def serve_stdio(service):
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    while line := sys.stdin.readline(MAX_BODY + 2):
        if len(line) > MAX_BODY:
            while line and not line.endswith("\n"):
                line = sys.stdin.readline(MAX_BODY + 2)
            response = error(None, -32600, "Mensagem grande")
            print(json.dumps(response, ensure_ascii=False), flush=True)
            continue
        try:
            response = dispatch(service, parse(line), mcp=True)
        except (ValueError, RecursionError):
            response = error(None, -32700, "JSON inválido")
        if response is not None:
            print(json.dumps(response, ensure_ascii=False, allow_nan=False), flush=True)


def http_server(service, port, token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            if sys.stderr is not None:
                super().log_message(format, *args)

        def do_POST(self):
            if self.path != "/rpc":
                self.send_error(404)
                return
            if not compare_digest(self.headers.get("Authorization", "").encode(), ("Bearer " + token).encode()):
                self.send_error(401)
                return
            if self.headers.get_content_type() != "application/json":
                self.send_error(415)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                size = 0
            if size <= 0 or size > MAX_BODY:
                self.send_error(413)
                return
            self.connection.settimeout(15)
            try:
                response = dispatch(service, parse(self.rfile.read(size)), http=True)
            except ValueError:
                response = error(None, -32700, "JSON inválido")
            if response is None:
                self.send_response(204)
                self.end_headers()
                return
            data = json.dumps(response, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def cli(args):
    parser = argparse.ArgumentParser(prog="pixelstudio")
    parser.add_argument("--workspace", help="Pasta autorizada para leitura e gravação")
    parser.add_argument("--read-only", action="store_true")
    parser.add_argument("--version", action="version", version=__version__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("gui", help="Abre o editor")
    modes.add_parser("tools", help="Exibe esquemas JSON das ferramentas")
    call = modes.add_parser("call", help="Executa uma ferramenta")
    call.add_argument("name")
    call.add_argument("arguments", nargs="?", help="Objeto JSON ou @arquivo.json no workspace")
    script = modes.add_parser("script", help="Executa uma lista de chamadas em uma mesma sessão")
    script.add_argument("path", help="Arquivo JSON no workspace ou - para stdin")
    mcp = modes.add_parser("mcp", help="Servidor MCP via stdio conectado à janela")
    mcp.add_argument("--headless", action="store_true", help="Executa em sessão independente, sem abrir a janela")
    train = modes.add_parser("train-grid", help="Treina e valida um modelo experimental discreto")
    train.add_argument("training")
    train.add_argument("validation")
    train.add_argument("model")
    train.add_argument("report")
    train.add_argument("--colors", type=int, default=20)
    train.add_argument("--seed", type=int, default=0)
    http = modes.add_parser("serve", help="JSON-RPC com token, somente em 127.0.0.1")
    http.add_argument("--port", type=int, default=8840)
    options = parser.parse_args(args)
    if options.mode == "gui":
        from .ui.main import start
        return start(options.workspace)
    if options.mode == "mcp" and not options.headless:
        from .desktop_mcp import DesktopClient
        try:
            serve_stdio(DesktopClient(options.workspace, options.read_only))
        except (ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        return 0
    endpoint, model = os.getenv("PIXELSTUDIO_VISION_ENDPOINT"), os.getenv("PIXELSTUDIO_VISION_MODEL")
    vision = CompatibleVision(endpoint, model) if endpoint and model else None
    grid = os.getenv("PIXELSTUDIO_GRID_MODEL") or os.getenv("PIXELSTUDIO_ONNX_MODEL")
    service = Service(options.workspace or ".", writable=not options.read_only, vision=vision,
                      grid_model=load_grid_model(grid) if grid and options.mode != "train-grid" else None)
    try:
        if options.mode == "mcp":
            serve_stdio(service)
            return 0
        if options.mode == "serve":
            token = os.getenv("PIXELSTUDIO_RPC_TOKEN") or token_urlsafe(32)
            with http_server(service, options.port, token) as server:
                print(f"JSON-RPC em http://127.0.0.1:{server.server_port}/rpc", file=sys.stderr)
                if "PIXELSTUDIO_RPC_TOKEN" not in os.environ:
                    print("Token desta execução: " + token, file=sys.stderr)
                server.serve_forever()
            return 0
        if options.mode == "tools":
            output = service.list_tools()
        elif options.mode == "train-grid":
            if options.read_only:
                raise PermissionError("Treinamento grava um modelo e um relatório")
            from .discrete import train
            output = train(service.path(options.training, True), service.path(options.validation, True),
                           service.path(options.model), service.path(options.report), options.colors, options.seed)
        elif options.mode == "call":
            raw = options.arguments or "{}"
            if raw.startswith("@"):
                raw = service.path(raw[1:], True).read_text(encoding="utf-8-sig")
            output = service.call(options.name, parse(raw))
        else:
            raw = sys.stdin.read(MAX_BODY + 1) if options.path == "-" else service.path(options.path, True).read_text(encoding="utf-8-sig")
            calls = parse(raw) if len(raw) <= MAX_BODY else None
            if not isinstance(calls, list):
                raise ValueError("O script precisa conter uma lista de chamadas")
            output = [service.call(item["tool"], item.get("arguments", {})) for item in calls]
        print(json.dumps(output, ensure_ascii=True, allow_nan=False, indent=2))
        return 0
    except KeyboardInterrupt:
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=True), file=sys.stderr)
        return 1
    finally:
        service.close()
