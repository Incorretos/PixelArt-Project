from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

import numpy as np
from PIL import Image

from pixelstudio import animation_io, effects, generation, grid, imaging, motion
from pixelstudio.document import Document
from pixelstudio.service import Service


def original_frame(dx=0, dy=0, body=(237, 116, 52, 255)):
    pixels = np.zeros((12, 16, 4), np.uint8)
    pixels[3+dy:9+dy, 5+dx:10+dx] = body
    pixels[4+dy, 6+dx] = pixels[4+dy, 8+dx] = (27, 21, 49, 255)
    pixels[9+dy, 6+dx:9+dx] = (46, 70, 131, 255)
    return pixels


class SpriteWorkflowTests(unittest.TestCase):
    def test_grid_recovers_offset_rectangular_cells_and_suggests_palette(self):
        original = original_frame()
        original[7, 6] = (249, 208, 85, 255)
        source = original.repeat(5, axis=0).repeat(7, axis=1)[2:, 3:]
        restored, info = grid.recover(source, 8)
        self.assertEqual(info["method"], "detectada")
        self.assertEqual(info["pitch"], [7, 5])
        self.assertEqual(info["offset"], [4, 3])
        np.testing.assert_array_equal(restored, original)
        baseline = generation.reconstruct(source, 16, 12, 8)
        self.assertGreater(np.count_nonzero(np.any(original != baseline, axis=-1)), 0)
        self.assertEqual(len(info["palette"]), 4)

        manual, info = grid.recover(source, 3, 7, 9)
        self.assertEqual(manual.shape, (9, 7, 4))
        self.assertEqual(info["method"], "manual")
        self.assertLessEqual(len(info["palette"]), 3)
        flat = np.broadcast_to([80, 57, 120, 255], (100, 100, 4)).astype(np.uint8)
        self.assertEqual(grid.recover(flat)[1]["method"], "incerta")

    def test_native_manifest_keeps_frame_order_pivots_and_alpha_after_reopen(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pixels = original_frame()
            pixels[2, 2] = (28, 44, 65, 0)
            doc = Document(16, 12, "Teste", pixels)
            doc.frame_settings(90, "Passo", "L", {"pé": [6, 9]})
            doc.add_frame(False, original_frame(1))
            doc.frame_settings(65, "Ataque", "S")
            doc.add_frame(False, original_frame(-1))
            doc.frame_settings(137, "Passo", "L", {"pé": [5, 9]})
            imaging.export(doc, root / "anim.png", "sheet", columns=2, group=True)
            imported = animation_io.import_animation(root / "anim.json")
            self.assertEqual(imported.history, [])
            imaging.save_project(imported, root / "anim.pixelstudio")
            restored = imaging.load_project(root / "anim.pixelstudio")
            self.assertEqual([frame.clip for frame in restored.state.frames], ["Passo", "Ataque", "Passo"])
            self.assertEqual([frame.duration for frame in restored.state.frames], [90, 65, 137])
            self.assertEqual(tuple(restored.state.frames[2].anchors["pé"]), (5, 9))
            for i in range(3):
                np.testing.assert_array_equal(doc.composite(i), restored.composite(i))

    def test_forge_atlas_uses_playback_order_and_rejects_outside_paths(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected = [original_frame(), original_frame(1), original_frame(-1)]
            Image.fromarray(np.concatenate(expected[:2], axis=1)).save(root / "folha-a.png")
            Image.fromarray(expected[2]).save(root / "folha-b.png")
            data = {"schemaVersion": "3.0", "frameCount": 3, "name": "Passo",
                    "encodedAnchor": [8.4, 12.0], "sourceIndices": [70, 12, 12], "durationsMs": [90, 80, 130],
                    "fallback": {"type": "png-atlas", "cellSize": [16, 12], "pages": [
                        {"file": "folha-b.png", "firstFrame": 2, "frameCount": 1, "columns": 1},
                        {"file": "folha-a.png", "firstFrame": 0, "frameCount": 2, "columns": 2}
                    ]}}
            manifest = root / "animation.json"
            manifest.write_text(json.dumps(data), encoding="utf-8")
            service = Service(root)
            self.addCleanup(service.close)
            self.assertEqual(service.call("import_animation", {"path": manifest.name})["frames"], 3)
            doc = service.document
            for i, frame in enumerate(doc.state.frames):
                self.assertEqual((frame.clip, frame.duration, frame.anchors),
                                 ("Passo", data["durationsMs"][i], {"pivô": (8, 11)}))
                np.testing.assert_array_equal(doc.composite(i), expected[i])
            page = data["fallback"]["pages"][1]
            for invalid in ("../folha-a.png", "https://example.org/atlas.png", r"C:\folha.png"):
                page["file"] = invalid
                manifest.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    service.call("import_animation", {"path": manifest.name})
                self.assertIs(service.document, doc)

    def test_clip_alignment_shared_palette_and_reversible_effect_layers(self):
        doc = Document(16, 12, "Original", original_frame())
        doc.frame_settings(90, "Ataque", "L")
        doc.add_frame(False, original_frame(2, 1, (225, 113, 59, 255)))
        doc.frame_settings(125, "Ataque", "L", {"pé": [9, 10]})
        doc.add_frame(False, original_frame(1))
        doc.frame_settings(80, "Idle", "L")
        doc.select(0)
        result = motion.normalize_clip(doc, True, 3)
        self.assertEqual(result["frames"], [0, 1])
        self.assertEqual(result["shifts"][1], {"frame": 1, "dx": -2, "dy": -1})
        self.assertGreater(result["recolored"], 0)
        self.assertEqual(doc.state.frames[1].duration, 125)
        self.assertEqual(doc.state.frames[1].anchors["pé"], (7, 9))
        np.testing.assert_array_equal(doc.composite(0), doc.composite(1))
        np.testing.assert_array_equal(doc.composite(2), original_frame(1))
        reference = doc.composite()
        for kind in effects.KINDS:
            info = effects.add_effect(doc, kind, 4, [8, 6], whole_clip=True)
            self.assertEqual(info["frames"], [0, 1])
            self.assertEqual(doc.active.name, "Efeito · " + kind)
            self.assertFalse(np.array_equal(doc.composite(), reference))
            self.assertEqual(len(doc.state.frames[2].layers), 1)
            doc.undo()
            np.testing.assert_array_equal(doc.composite(), reference)

    def test_alignment_enforces_protections_and_rolls_back_all_frames(self):
        doc = Document(16, 12, "Original", original_frame())
        doc.add_frame(False, original_frame(1))
        doc.add_frame(False, original_frame(2))
        doc.set_lock(doc.box_mask(6, 3, 3, 4))
        doc.select(0)
        revision = doc.revision
        with self.assertRaisesRegex(ValueError, "protegido"):
            motion.normalize_clip(doc)
        self.assertEqual(doc.revision, revision)
        self.assertEqual(doc.state.frame, 0)
        np.testing.assert_array_equal(doc.composite(1), original_frame(1))
        np.testing.assert_array_equal(doc.composite(2), original_frame(2))
