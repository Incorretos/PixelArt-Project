from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import base64

import numpy as np
from PIL import Image

from pixelstudio import art_direction, imaging, rig
from pixelstudio.artist import RetroDiffusion
from pixelstudio.document import Document
from pixelstudio.service import Service


def artwork():
    image = np.zeros((32, 32, 4), np.uint8)
    image[9:21, 11:19] = (31, 145, 147, 255)
    image[10:13, 15:18] = (244, 215, 111, 255)
    return image


class ArtDirectionTests(TestCase):
    def test_provider_sends_brief_reference_and_palette_to_fixed_endpoint(self):
        source = artwork()
        encoded = base64.b64encode(imaging.png_bytes(source)).decode("ascii")
        brief = art_direction.Brief("Vigia do brejo", 32, 32, 4, "de lado", "do alto", "fantasia")
        provider = RetroDiffusion("test-value")
        self.assertNotIn("test-value", repr(provider))
        with patch.object(RetroDiffusion, "_request", side_effect=[
            {"status": "accepted", "task_id": "abc-123"}, {"status": "running"},
            {"status": "succeeded", "result": {"base64_images": [encoded, encoded]}},
        ]) as request, patch("pixelstudio.artist.sleep"):
            variants = provider.generate(brief, 2, 42, source, [[244, 215, 111, 255]])
        payload = request.call_args_list[0].kwargs["payload"]
        self.assertIn("Perspectiva: de lado", payload["prompt"])
        self.assertEqual(payload["reference_images"], [encoded])
        self.assertIn("input_palette", payload)
        self.assertEqual(request.call_args.args, ("/tasks/abc-123",))
        self.assertEqual(len(variants), 2)
        np.testing.assert_array_equal(variants[0], source)

    def test_animation_response_keeps_durations_and_rejects_untrusted_downloads(self):
        source = artwork()
        first, second = map(Image.fromarray, (source, np.roll(source, 1, axis=0)))
        stream = BytesIO()
        first.save(stream, "GIF", save_all=True, append_images=[second], duration=[70, 130], disposal=2)
        value = base64.b64encode(stream.getvalue()).decode("ascii")
        provider = RetroDiffusion("test-value")
        with patch.object(RetroDiffusion, "_infer", return_value={"base64_images": [value]}) as infer:
            frames = provider.animate(source, "Ataque", 4, "Um golpe lateral")
        self.assertEqual([duration for _, duration in frames], [70, 130])
        self.assertTrue(infer.call_args.args[0]["prompt_style"].endswith("__attack"))
        self.assertEqual(frames[1][0].shape, source.shape)
        with patch.object(RetroDiffusion, "_infer", return_value={"output_urls": ["https://example.invalid"]}):
            with self.assertRaisesRegex(ValueError, "incorporadas"):
                provider.animate(source, "Ataque", 4, "")

    def test_local_candidate_and_checked_review_through_service(self):
        source = artwork()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "original.png"
            Image.fromarray(source.repeat(2, axis=0).repeat(3, axis=1)).save(path)
            service = Service(tmp)
            try:
                args = {"path": path.name, "width": 32, "height": 32, "colors": 2,
                        "fixed_palette": [[12, 40, 51, 255], [235, 205, 73, 255]]}
                candidate = service.call("preview_directed_sprite", args)
                self.assertEqual(np.asarray(candidate["rgba"]).shape, (32, 32, 4))
                self.assertTrue(1 <= candidate["colors"] <= 2)
                self.assertEqual(service.document.revision, 0)
                service.document.set_lock(service.document.box_mask(0, 0, 1, 1))
                data = service.call("preview_pixel_review", {"patch": [
                    [0, 0, [255, 0, 0, 255]], [1, 1, [12, 40, 51, 255]], [32, 4, [0, 0, 0, 0]],
                    [1, 1, [0, 1, 2, 255]],
                ]})
                self.assertEqual(data["changed"], [[1, 1]])
                self.assertEqual(data["blocked"], [[0, 0]])
                self.assertEqual(data["invalid"], 2)
                self.assertEqual(service.document.get_pixel(1, 1), [0, 0, 0, 0])
                service.call("apply_pixel_patch", {"diff": data["diff"]})
                self.assertEqual(service.document.get_pixel(1, 1), [12, 40, 51, 255])
                service.document.undo()
                self.assertEqual(service.document.get_pixel(1, 1), [0, 0, 0, 0])
            finally:
                service.close()

    def test_rig_builds_poses_from_layers_and_keeps_the_approved_art(self):
        base = artwork()
        doc = Document(32, 32, "Vigia", base)
        weapon = np.zeros_like(base)
        weapon[10:19, 20] = (244, 215, 111, 255)
        doc.add_layer("Arma", weapon)
        doc.frame_settings(anchors={"arma": [20, 17]})
        frames = rig.append_rig(doc, "Ataque", {"arma": 1}, 6, 90)
        self.assertEqual(frames, list(range(1, 7)))
        np.testing.assert_array_equal(doc.state.frames[0].layers[1].pixels, weapon)
        self.assertFalse(np.array_equal(doc.state.frames[3].layers[1].pixels, weapon))
        for frame in doc.state.frames:
            np.testing.assert_array_equal(frame.layers[0].pixels, base)
        doc.undo()
        self.assertEqual(len(doc.state.frames), 1)
        with self.assertRaises(ValueError):
            art_direction.append_poses(doc, [(base, 100), (base, 1)], "Caminhada")
        self.assertEqual(len(doc.state.frames), 1)
