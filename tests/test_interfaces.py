import base64
from io import BytesIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
import sys
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image

from pixelstudio import generation, imaging
from pixelstudio.service import Service
from pixelstudio.transport import dispatch, http_server


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.service = Service(self.root)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.service.close)

    def rpc(self, name, arguments=None):
        return self.service.call(name, arguments)

    def test_atomic_operations_schema_and_diff(self):
        tools = {row["name"]: row for row in self.service.list_tools()}
        self.assertIn("x", tools["set_pixel"]["inputSchema"]["required"])
        self.rpc("create_sprite", {"width": 12, "height": 8})
        green = [10, 220, 0, 255]
        blue = [20, 40, 240, 255]
        ops = [{"tool": "set_pixel", "arguments": {"x": 4, "y": 2, "color": green}},
               {"tool": "set_pixel", "arguments": {"x": 12, "y": 4, "color": blue}}]
        with self.assertRaises(ValueError):
            self.rpc("apply_transaction", {"operations": ops})
        self.assertEqual(self.rpc("get_pixel", {"x": 4, "y": 2})["rgba"], [0, 0, 0, 0])
        ops[1]["arguments"]["x"] = 3
        self.assertTrue(self.rpc("apply_transaction", {"operations": ops})["committed"])
        self.assertEqual(self.rpc("get_sprite_metadata")["revision"], 1)
        before = self.rpc("get_pixel_matrix")["rgba"]
        diff = [[4, 2, green, blue]]
        self.assertEqual(self.rpc("apply_pixel_patch", {"diff": diff})["changed"], [[4, 2]])
        self.rpc("revert_pixel_patch", {"diff": diff})
        self.assertEqual(self.rpc("get_pixel_matrix")["rgba"], before)
        self.rpc("undo")
        self.assertEqual(self.rpc("get_pixel", {"x": 4, "y": 2})["rgba"], blue)
        with self.assertRaises(ValueError):
            self.rpc("get_pixel", {"x": True, "y": 2})

    def test_directory_restrictions_and_session(self):
        with self.assertRaises(ValueError):
            self.rpc("load_sprite", {"path": "../other.png"})
        with self.assertRaises(ValueError):
            self.rpc("export_sprite", {"path": str(self.root / "outside.png")})
        data = self.rpc("set_pixel", {"x": 4, "y": 6, "color": [31, 22, 23, 225]})
        self.assertEqual(data["changed"], [[4, 6]])
        session = self.rpc("save_work_session", {"project_path": "session.pixelstudio", "title": "Retomar",
                                                  "state": {"constraints": "Preservar contorno"}})["id"]
        self.rpc("append_session_event", {"session_id": session, "category": "falha", "payload": {"seed": 4}})
        self.rpc("create_sprite")
        resumed = self.rpc("resume_work_session", {"session_id": session})
        self.assertEqual(resumed["events"][0]["payload"]["seed"], 4)
        self.assertEqual(self.rpc("get_pixel", {"x": 4, "y": 6})["rgba"], [31, 22, 23, 225])

    def test_live_json_rpc(self):
        with http_server(self.service, 0, "token-local") as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/rpc"
                body = json.dumps({"jsonrpc": "2.0", "id": 42, "method": "create_sprite",
                                   "params": {"width": 16, "height": 24}}).encode()
                with self.assertRaises(HTTPError) as failure:
                    urlopen(Request(url, body, {"Content-Type": "application/json"}), timeout=5)
                self.assertEqual(failure.exception.code, 401)
                failure.exception.close()
                with urlopen(Request(url, body, {"Authorization": "Bearer token-local",
                                                 "Content-Type": "application/json"}), timeout=5) as result:
                    data = json.load(result)
                self.assertEqual(data["result"]["width"], 16)
                self.assertEqual(data["result"]["height"], 24)
            finally:
                server.shutdown()
                thread.join()

    def test_mcp_stdio_and_real_images(self):
        requests = [
            {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/list"},
            {"id": 3, "method": "tools/call", "params": {"name": "set_pixel", "arguments": {"x": 2, "y": 5, "color": [10, 20, 30, 255]}}},
            {"id": 4, "method": "tools/call", "params": {"name": "get_visual_feedback", "arguments": {"scales": [1, 4]}}},
        ]
        text = "\n".join(json.dumps({"jsonrpc": "2.0", **item}) for item in requests)
        result = subprocess.run([sys.executable, "-m", "pixelstudio", "--workspace", str(self.root), "mcp", "--headless"],
                                input=text, text=True, encoding="utf-8", capture_output=True, timeout=30, check=True)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([row["id"] for row in rows], [1, 2, 3, 4])
        self.assertEqual(rows[0]["result"]["protocolVersion"], "2025-11-25")
        self.assertGreater(len(rows[1]["result"]["tools"]), 80)
        parts = rows[-1]["result"]["content"]
        self.assertEqual(parts[1]["mimeType"], "image/png")
        with Image.open(BytesIO(base64.b64decode(parts[1]["data"]))) as image:
            self.assertEqual(image.size, (32, 32))
            self.assertEqual(image.getpixel((2, 5)), (10, 20, 30, 255))
        with Image.open(BytesIO(base64.b64decode(parts[2]["data"]))) as image:
            self.assertEqual(image.size, (128, 128))

    def test_readonly_registry_and_dispatch(self):
        read = Service(self.root, writable=False)
        self.addCleanup(read.close)
        tools = {item["name"] for item in read.list_tools()}
        self.assertIn("analyze_sprite", tools)
        self.assertNotIn("set_pixel", tools)
        result = dispatch(read, {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                 "params": {"name": "set_pixel", "arguments": {"x": 1, "y": 2, "color": [0, 0, 0, 0]}}},
                          mcp=True)
        self.assertTrue(result["result"]["isError"])

    def test_background_experiment_persistence_and_cancel(self):
        proposed = generation.generate("espada de cristal azul", 32, 32, 5)
        self.service.document.replace(proposed.pixels)
        self.service.document.set_region("cabo", proposed.regions["cabo"])
        self.rpc("lock_region", {"region": "cabo"})
        started = self.rpc("start_generation_experiment", {"config": {"iterations": 22, "seed": 42}})
        deadline = monotonic() + 10
        while monotonic() < deadline:
            done = self.rpc("get_experiment_results", {"experiment_id": started["id"]})
            if done["status"] != "running":
                break
            sleep(.025)
        self.assertEqual(done["status"], "completed")
        candidate = self.rpc("get_experiment_candidate", {"experiment_id": started["id"],
                                                           "candidate_id": done["report"]["best"]})
        self.assertIn("rgba", candidate)
        ys, xs = proposed.regions["cabo"].nonzero()
        for y, x in zip(ys, xs):
            self.assertEqual(candidate["rgba"][y][x], proposed.pixels[y, x].tolist())
        second = self.rpc("start_generation_experiment", {"config": {"iterations": 500}})
        self.assertTrue(self.rpc("cancel_experiment", {"experiment_id": second["id"]})["requested"])
        deadline = monotonic() + 10
        while monotonic() < deadline:
            result = self.rpc("get_experiment_results", {"experiment_id": second["id"]})
            if result["status"] != "running":
                break
            sleep(.025)
        self.assertEqual(result["status"], "cancelled")

    def test_parallel_generation_keeps_deterministic_order(self):
        params = {"prompt": "Poção", "width": 16, "height": 17, "seed": 52, "count": 8}
        serial = self.rpc("generate_batch", params)
        parallel = self.rpc("generate_batch", {**params, "workers": 3})
        self.assertEqual(serial, parallel)
        self.assertEqual([result["config"]["seed"] for result in serial], list(range(52, 60)))


if __name__ == "__main__":
    unittest.main()
