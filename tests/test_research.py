from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import json
import unittest

import numpy as np

from pixelstudio import discrete, generation, imaging, motion, research
from pixelstudio.document import Document
from pixelstudio.models import CompatibleVision, OnnxGrid


def proto(number, value):
    if isinstance(value, int):
        return bytes((number * 8, value))
    size = len(value)
    length = bytes((size,)) if size < 128 else bytes((128 | (size & 127), size >> 7))
    return bytes((number * 8 + 2,)) + length + value


def identity_onnx():
    dimensions = b"".join(proto(1, proto(1, n)) for n in (1, 4, 2, 3))
    tensor = proto(1, 1) + proto(2, dimensions)
    def info(name):
        return proto(1, name) + proto(2, proto(1, tensor))
    node = proto(1, b"rgba") + proto(2, b"out") + proto(4, b"Identity")
    graph = proto(1, node) + proto(2, b"qa-grid") + proto(11, info(b"rgba")) + proto(12, info(b"out"))
    return proto(1, 8) + proto(7, graph) + proto(8, proto(2, 13))


class ResearchTests(unittest.TestCase):
    def test_grid_inference_with_real_onnx_runtime(self):
        try:
            import onnxruntime
        except ImportError:
            self.skipTest("Extra ONNX indisponível")
        with TemporaryDirectory() as root:
            model = Path(root) / "identity.onnx"
            model.write_bytes(identity_onnx())
            pixels = np.random.default_rng(4).integers(0, 256, (2, 3, 4), dtype=np.uint8)
            np.testing.assert_equal(OnnxGrid(model).generate(pixels), pixels)

    def test_multimodal_contract_through_http(self):
        requests = []
        class Endpoint(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(body)
                value = {"choices": [{"message": {"content": json.dumps({"summary": "Teste do contrato",
                         "notes": ["fixture"], "confidence": .42, "patch": [[1, 2, [10, 20, 30, 255]]]})}}]}
                result = json.dumps(value).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(result)))
                self.end_headers()
                self.wfile.write(result)
        with HTTPServer(("127.0.0.1", 0), Endpoint) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
                pixels = generation.generate("poção", 16, 24).pixels
                data = CompatibleVision(url, "fixture").review("Analise a silhueta", pixels, {"test": True})
                self.assertEqual(data["patch"][0][:2], [1, 2])
                content = requests[0]["messages"][1]["content"]
                self.assertEqual(len([p for p in content if p["type"] == "image_url"]), 3)
                self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/png;base64,"))
            finally:
                server.shutdown()
                thread.join()

    def test_sensitivity_and_patch_codebook(self):
        sword = generation.generate("espada", seed=7)
        shield = generation.generate("escudo", seed=9)
        result = research.sensitivity(sword.pixels, sword.regions)
        self.assertEqual(result["map"].shape, (32, 32))
        self.assertGreater(result["map"].max(), 0.)
        self.assertTrue(result["regions"])
        a = research.patch_codebook([sword.pixels, shield.pixels], codes=7, seed=5, samples=400)
        b = research.patch_codebook([sword.pixels, shield.pixels], codes=7, seed=5, samples=400)
        self.assertEqual(a, b)
        self.assertEqual(sum(p["count"] for p in a["patterns"]), a["samples"])
        self.assertGreater(len(a["patterns"]), 2)

    def test_training_and_evaluation_use_separate_original_corpus(self):
        from benchmarks.train_demo import corpus
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus(root / "train", ("Espada de metal", "Poção", "Escudo"), (3, 5))
            corpus(root / "validation", ("Espada de ferro", "Poção azul"), (800,))
            result = discrete.train(root / "train", root / "validation", root / "model.json", root / "report.json")
            self.assertEqual(len(result["images"]), 2)
            self.assertGreater(result["masked"], 0)
            self.assertGreater(result["exact_model"], 0)
            with self.assertRaises(ValueError):
                discrete.train(root / "train", root / "train", root / "other.json", root / "other-report.json")
            model = discrete.DiscreteGrid.load(root / "model.json")
            original = generation.generate("Escudo").pixels
            result = model.generate(original)
            np.testing.assert_equal(result[..., 3], original[..., 3])

    def test_native_pose_generation_keeps_approved_pixels_and_undoes(self):
        generated = generation.generate("personagem")
        doc = Document(32, 32, pixels=generated.pixels)
        doc.current.regions = generated.regions
        doc.current.anchors = {"pivô": (15, 16), "pé": (10, 27)}
        lock = generated.regions["rosto"]
        doc.set_lock(lock)
        frames = motion.append_sequence(doc, "Caminhada", "L", count=6, duration=85)
        self.assertEqual(frames, list(range(1, 7)))
        signatures = set()
        for i in frames:
            frame = doc.state.frames[i]
            self.assertEqual((frame.clip, frame.direction, frame.duration), ("Caminhada", "L", 85))
            np.testing.assert_equal(frame.layers[0].pixels[lock], generated.pixels[lock])
            signatures.add(frame.layers[0].pixels.tobytes())
        self.assertGreater(len(signatures), 2)
        self.assertTrue(doc.undo())
        self.assertEqual(len(doc.state.frames), 1)

    def test_context_keeps_native_pixels_and_real_dimensions(self):
        shield = generation.generate("escudo", 16, 20).pixels
        sword = generation.generate("espada", 30, 24).pixels
        view = np.array(imaging.context(shield, [sword], 1, "inventário"))
        self.assertEqual(view.shape, (30, 72, 4))
        y, x = np.argwhere(shield[...,3] > 0)[0]
        np.testing.assert_equal(view[y + 5, x + 10], shield[y, x])


if __name__ == "__main__":
    unittest.main()
