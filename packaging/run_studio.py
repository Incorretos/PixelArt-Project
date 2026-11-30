from pixelstudio.__main__ import main


def smoke(destination):
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from threading import Thread
    from time import monotonic, sleep
    from urllib.request import Request, urlopen
    import json

    import numpy as np
    from PySide6.QtWidgets import QApplication

    from pixelstudio import analysis, experiments, imaging
    from pixelstudio.ui.live_api import LiveApi
    from pixelstudio.ui.main import Studio

    app = QApplication([])
    app.setStyle("Fusion")
    with TemporaryDirectory() as temporary:
        window = Studio(temporary, restore_settings=False)
        window.show()
        app.processEvents()
        doc = window.doc
        pixels = doc.composite()
        path = Path(temporary) / "native.png"
        imaging.export(doc, path)
        assert np.array_equal(imaging.load_pixels(path), pixels)
        results = analysis.analyze(pixels)
        assert results["measured"]["visible"] > 0
        research, candidates = experiments.run(pixels, {"iterations": 6, "seconds": 10})
        assert len(candidates) == 7 and research["status"] == "completed"
        api = window.live_api = LiveApi(window, 0)
        results_rpc = []

        def edit():
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "set_pixel",
                               "params": {"x": 0, "y": 0, "color": [71, 80, 90, 255]}}).encode()
            url = f"http://127.0.0.1:{api.server.server_port}/rpc"
            with urlopen(Request(url, body, {"Authorization": "Bearer " + api.token,
                                             "Content-Type": "application/json"}), timeout=6) as response:
                results_rpc.append(json.load(response))

        request = Thread(target=edit, daemon=True)
        request.start()
        deadline = monotonic() + 6
        while request.is_alive() and monotonic() < deadline:
            app.processEvents()
            sleep(.01)
        assert results_rpc and results_rpc[0]["result"]["changed"] == [[0, 0]]
        assert doc.get_pixel(0, 0) == [71, 80, 90, 255]
        result = {"window": window.windowTitle(), "size": [doc.width, doc.height],
                  "colors": len(results["measured"]["palette"]), "search": research["status"],
                  "export_pixels_equal": True, "gui_modes": window.stack.count(), "live_api_edited_canvas": True}
        window.dirty = False
        window.close()
    Path(destination).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    import sys
    from pathlib import Path
    if len(sys.argv) == 3 and sys.argv[1] == "--smoke-check":
        raise SystemExit(smoke(sys.argv[2]))
    if Path(sys.executable).stem.lower() == "pixelartstudiomcp" and len(sys.argv) == 1:
        sys.argv.append("mcp")
    raise SystemExit(main())
