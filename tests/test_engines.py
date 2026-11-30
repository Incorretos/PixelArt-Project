import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest

import numpy as np
from PIL import Image

from pixelstudio import analysis, experiments, generation, imaging, palette
from pixelstudio.document import Document
from pixelstudio.knowledge import Knowledge
from pixelstudio.service import Service


class DocumentTests(unittest.TestCase):
    def test_dimensions_locks_history_rgba(self):
        doc = Document(8, 5)
        color = (44, 22, 11, 90)
        doc.paint([(1, 1, color), (3, 2, color)])
        self.assertEqual(doc.shape, (5, 8, 4))
        self.assertEqual(doc.get_pixel(1, 1), list(color))
        mask = doc.box_mask(1, 1, 1, 1)
        doc.set_lock(mask, "cor")
        result = doc.paint([(1, 1, (0, 0, 0, 90)), (3, 2, (0, 0, 0, 255))])
        self.assertEqual(result["blocked"], [[1, 1]])
        self.assertEqual(result["changed"], [[3, 2]])
        self.assertTrue(doc.undo())
        self.assertEqual(doc.get_pixel(3, 2), list(color))
        self.assertTrue(doc.redo())
        self.assertEqual(doc.get_pixel(3, 2), [0, 0, 0, 255])

    def test_binary_and_palette_guard(self):
        doc = Document(12, 12, alpha_mode="binary")
        doc.paint([(1, 1, (20, 30, 40, 127)), (4, 4, (90, 60, 30, 128))])
        self.assertEqual(doc.get_pixel(1, 1), [20, 30, 40, 0])
        safe = doc.get_pixel(4, 4)
        self.assertEqual(safe[-1], 255)
        doc.set_palette([safe], True)
        self.assertTrue(doc.paint([(2, 2, (1, 1, 1, 255))])["blocked"])
        self.assertEqual(doc.paint([(2, 2, safe)])["changed"], [[2, 2]])

    def test_transform_atomic_inside_larger_transaction(self):
        doc = Document(6, 6)
        doc.paint([(1, 1, (200, 0, 0, 255))])
        doc.set_lock(doc.box_mask(2, 1, 1, 1))
        before = doc.revision
        doc.begin("Grupo")
        doc.paint([(5, 2, (0, 30, 200, 255))])
        result = doc.transform(doc.box_mask(1, 1, 1, 1), 1)
        self.assertEqual(result, {"changed": [], "blocked": [[2, 1]]})
        self.assertTrue(doc.commit())
        self.assertEqual(doc.revision, before + 1)
        self.assertEqual(doc.get_pixel(1, 1), [200, 0, 0, 255])
        self.assertEqual(doc.get_pixel(5, 2), [0, 30, 200, 255])

    def test_flood_respects_locks_and_symmetry(self):
        doc = Document(8, 5)
        doc.line(3, 0, 3, 4, (16, 20, 28, 255))
        doc.set_lock(doc.box_mask(2, 1, 1, 1))
        result = doc.fill(0, 0, (255, 0, 20, 255))
        self.assertEqual(len(result["changed"]), 14)
        self.assertEqual(doc.get_pixel(4, 0), [0, 0, 0, 0])
        self.assertEqual(doc.get_pixel(2, 1), [0, 0, 0, 0])
        doc.paint([(1, 1, (4, 5, 6, 255))], symmetry="xy")
        self.assertEqual(doc.get_pixel(6, 3), [4, 5, 6, 255])

    def test_checkpoint_and_project_roundtrip(self):
        with TemporaryDirectory() as root:
            doc = Document(8, 16, "Teste")
            doc.paint([(1, 2, (44, 33, 22, 0)), (2, 2, (72, 100, 24, 212))])
            doc.set_region("gema", doc.box_mask(2, 2, 1, 1))
            doc.frame_settings(140, "Caminhada", "NE", {"pivô": (2, 3)})
            doc.checkpoint("Inicial")
            doc.add_frame()
            doc.add_layer("Realce")
            doc.layer_settings(mask=doc.box_mask(1, 1, 4, 4), opacity=45)
            doc.paint([(2, 2, (100, 55, 80, 255))])
            doc.undo()
            path = Path(root) / "a.pixelstudio"
            imaging.save_project(doc, path)
            restored = imaging.load_project(path)
            self.assertEqual(restored.metadata(), doc.metadata())
            self.assertTrue(restored.redo())
            np.testing.assert_equal(restored.current.layers[0].pixels, doc.current.layers[0].pixels)
            self.assertTrue(restored.active.mask[2, 2])
            restored.restore("Inicial")
            self.assertEqual(restored.current.direction, "NE")
            self.assertEqual(restored.get_pixel(1, 2), [44, 33, 22, 0])
            self.assertTrue(restored.current.regions["gema"][2, 2])

    def test_indexed_roundtrip_large_palette(self):
        original = np.random.default_rng(11).integers(0, 256, (32, 24, 4), dtype=np.uint8)
        original[0, :, 3] = 0
        colors, indices = palette.index_pixels(original)
        self.assertGreater(len(colors), 256)
        np.testing.assert_equal(palette.decode_pixels(colors, indices), original)


class ImagingTests(unittest.TestCase):
    def test_png_raw_rgba_and_integer_scaling(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "sprite.png"
            data = np.random.default_rng(20).integers(0, 256, (8, 17, 4), dtype=np.uint8)
            data[0, :, 3] = 0
            doc = Document(17, 8, pixels=data)
            imaging.export(doc, path)
            np.testing.assert_equal(imaging.load_pixels(path), data)
            expected = np.repeat(np.repeat(data, 4, 0), 4, 1)
            np.testing.assert_equal(np.array(imaging.preview(data, 4)), expected)

    def test_sheet_gif_apng_and_ico(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            doc = Document(24, 24)
            doc.paint([(2, 1, (40, 80, 100, 255)), (6, 2, (255, 255, 255, 100))])
            doc.frame_settings(100, "Attack", "S", {"pivot": (2, 3)})
            doc.add_frame()
            doc.paint([(1, 2, (100, 80, 40, 255)), (6, 2, (0, 0, 0, 0))])
            doc.frame_settings(170)
            imaging.export(doc, root / "sheet.png", "sheet", columns=1, group=True)
            restored = imaging.import_sheet(root / "sheet.png", 24, 24, count=2)
            self.assertEqual(len(restored.state.frames), 2)
            np.testing.assert_equal(restored.composite(1), doc.composite(1))
            meta = json.loads((root / "sheet.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["frames"][1]["rect"]["y"], 24)
            self.assertEqual(meta["frames"][1]["duration_ms"], 170)
            gif = imaging.export(doc, root / "loop.gif")
            self.assertTrue(gif["warnings"])
            with Image.open(root / "loop.gif") as image:
                self.assertEqual(image.n_frames, 2)
                self.assertEqual(image.convert("RGBA").getpixel((6, 2))[3], 0)
                image.seek(1)
                self.assertEqual(image.info["duration"], 170)
            imaging.export(doc, root / "exact.png", "apng")
            with Image.open(root / "exact.png") as image:
                self.assertEqual(image.n_frames, 2)
                np.testing.assert_equal(np.array(image.convert("RGBA")), doc.composite(0))
            imaging.export(doc, root / "sprite.ico")
            with Image.open(root / "sprite.ico") as image:
                self.assertEqual(image.size, (24, 24))

    def test_atomic_failure_preserves_existing_file(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "saved.pixelstudio"
            path.write_bytes(b"version")
            doc = Document()
            doc.state.notes["bad"] = object()
            with self.assertRaises(TypeError):
                imaging.save_project(doc, path)
            self.assertEqual(path.read_bytes(), b"version")
            self.assertEqual(len(list(Path(root).iterdir())), 1)


class AnalysisTests(unittest.TestCase):
    def test_topology_connectivity_and_multi_criteria(self):
        sprite = np.zeros((8, 8, 4), np.uint8)
        sprite[[1, 2], [1, 2]] = (150, 120, 100, 255)
        sprite[2, 3] = (152, 121, 100, 255)
        self.assertEqual(len(analysis.topology(sprite, 4)[1]), 3)
        self.assertEqual(len(analysis.topology(sprite, 8)[1]), 2)
        self.assertEqual(len(analysis.topology(sprite, 8, "perceptual")[1]), 1)
        report = analysis.analyze(sprite, include_maps=True)
        self.assertEqual(report["measured"]["visible"], 3)
        self.assertEqual(report["estimated"]["kind"], "estimativa")
        self.assertEqual(len(report["maps"]["clusters"]), 8)

    def test_patch_and_temporal_measurements(self):
        pixels = generation.generate("poção", 32, 32, 15).pixels
        other = pixels.copy()
        other[5, 5] = (255, 55, 0, 255)
        report = analysis.compare(pixels, other, True)
        self.assertEqual(report["changed"], 1)
        self.assertEqual(report["diff"][0][:2], [5, 5])
        self.assertEqual(analysis.temporal([pixels, other, pixels])["transient_pixels"], [1])
        self.assertTrue(analysis.patch_frequencies(pixels, 3))
        self.assertEqual(analysis.ablation(pixels, pixels[..., 3] > 0)["silhouette_iou"], 0)

    def test_thin_grids(self):
        for shape in ((1, 1), (6, 1), (1, 8)):
            pixels = np.full((*shape, 4), 255, np.uint8)
            report = analysis.analyze(pixels)
            self.assertEqual(report["measured"]["silhouette"]["area"], shape[0] * shape[1])


class GenerationTests(unittest.TestCase):
    def test_native_non_square_deterministic_and_semantic(self):
        for size in (8, 16, 24, 32, 48, 64, 96, 128):
            with self.subTest(size=size):
                a = generation.generate("espada de cristal", size, size + 2, 432)
                b = generation.generate("espada de cristal", size, size + 2, 432)
                self.assertEqual(a.pixels.shape, (size + 2, size, 4))
                np.testing.assert_equal(a.pixels, b.pixels)
                self.assertTrue(a.regions["guarda"].any())
                self.assertTrue(a.regions["cabo"].any())
                self.assertTrue(a.regions["lâmina"].any())

    def test_condition_and_quantization(self):
        rng = np.random.default_rng(6)
        shape = (16, 16)
        mask = rng.random(shape) > .35
        protect = ~mask
        original = np.zeros((*shape, 4), np.uint8)
        result = generation.generate("escudo de ouro", 16, 16, 7,
                                     constraints={"silhouette": mask, "protected": protect, "original": original}).pixels
        np.testing.assert_equal(result[..., 3] > 0, mask)
        source = generation.generate("espada de metal", 32, 32, 7).pixels
        highlight = [215, 100, 250, 255]
        source[11, 11] = highlight
        for algorithm in ("perceptual", "kmeans", "median", "octree"):
            reduced = palette.quantize(source, 6, algorithm, protected=[highlight])
            np.testing.assert_equal(reduced[11, 11], highlight)
            self.assertLessEqual(len(palette.palette_info(reduced)), 6)
            np.testing.assert_equal(source[..., 3], reduced[..., 3])

    def test_algorithms_keep_protections_and_reproduce(self):
        result = generation.generate("espada", 32, 32, 12)
        hold = result.regions["cabo"]
        for method in experiments.METHODS:
            config = {"method": method, "seed": 432, "iterations": 24, "seconds": 20, "protected": hold.tolist()}
            report, runs = experiments.run(result.pixels, config, regions=result.regions)
            rep, second = experiments.run(result.pixels, config, regions=result.regions)
            self.assertEqual(report["ranking"], rep["ranking"])
            self.assertEqual(report["status"], "completed")
            self.assertEqual(len(report["trials"]), 25)
            self.assertTrue(report["pareto"])
            self.assertGreaterEqual(max(candidate.value for candidate in runs), runs[0].value)
            self.assertGreater(len({candidate.pixels.tobytes() for candidate in runs}), 2)
            for a, b in zip(runs, second):
                np.testing.assert_equal(a.pixels, b.pixels)
                np.testing.assert_equal(a.pixels[hold], result.pixels[hold])
                np.testing.assert_equal(a.pixels[..., 3] > 0, result.pixels[..., 3] > 0)

    def test_cancellation_returns_existing_candidates(self):
        base = generation.generate("escudo").pixels
        event = Event()
        def progress(step, *_):
            if step == 3:
                event.set()
        report, candidates = experiments.run(base, {"iterations": 200}, stop=event, progress=progress)
        self.assertEqual(report["status"], "cancelled")
        self.assertEqual(len(candidates), 4)


class KnowledgeTests(unittest.TestCase):
    def test_licensed_library_search_preference_and_resume(self):
        with TemporaryDirectory() as root:
            db = Knowledge(Path(root) / "library.sqlite3")
            pixels = generation.generate("escudo de metal").pixels
            row = db.import_reference(pixels, "Escudo", "escudo", "Fixture original", "CC0-1.0")
            self.assertFalse(row["duplicate"])
            self.assertTrue(db.import_reference(pixels, "Outro", "escudo", "Fixture original", "CC0-1.0")["duplicate"])
            entries = db.find(pixels, category="escudo")
            self.assertEqual(entries[0]["distance"], 0.)
            np.testing.assert_equal(db.reference(row["id"])[1], pixels)
            profile = db.style("Forja", [row["id"]], "escudo")
            self.assertTrue(profile["palette"])
            rejected = db.import_reference(generation.generate("Escudo de ferro", seed=100).pixels,
                                           "Escudo alternativo", "escudo", "Fixture original", "CC0-1.0")
            db.record_preference("jogo:forja", "right", rejected["id"], row["id"])
            self.assertEqual(db.find(category="escudo", preference_profile="jogo:forja")[0]["id"], row["id"])
            db.record_preference("jogo:forja", "left", "a", "b",
                                 {"left": {"contrast": .85}, "right": {"contrast": .2}})
            self.assertGreater(db.preference_bias("jogo:forja", experiments.CRITERIA)["contrast"], 0)
            self.assertFalse(db.preference_bias("outro projeto", experiments.CRITERIA))
            identifier = db.save_session("Contexto", {"goal": "Preservar alça"})
            db.append_event(identifier, "rejeição", {"reason": "Perdeu a alça"})
            self.assertEqual(db.session(identifier)["events"][0]["payload"]["reason"], "Perdeu a alça")
            self.assertEqual(db.export_dataset(root, [row["id"]])["count"], 1)


if __name__ == "__main__":
    unittest.main()
