from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from pixelstudio import prompt_composer
from pixelstudio.service import Service


class PromptComposerTests(unittest.TestCase):
    def test_common_frame_count_supports_per_action_overrides(self):
        recipe = prompt_composer.compose({
            "actions": ["still", "walk", "jump"], "directions": ["L", "O", "S"],
            "frames_per_direction": 10, "frames_per_action": {"jump": 8},
        })
        self.assertEqual(recipe["options"]["frames_per_action"], {"still": 1, "walk": 10, "jump": 8})
        self.assertEqual(recipe["total_frames"], 57)
        self.assertEqual(prompt_composer.compose(recipe["options"]), recipe)
        with self.assertRaisesRegex(ValueError, "por direção"):
            prompt_composer.compose({"frames_per_direction": 17})

    def test_plans_exact_pages_directions_and_selected_effects(self):
        recipe = prompt_composer.compose({
            "subject": "Lume",
            "actions": ["attack", "jump"],
            "directions": ["O", "L"],
            "frames_per_action": {"attack": 4, "jump": 6},
            "sheet_count": 3,
            "effects": ["landing_dust", "hit_sparks"],
        })
        self.assertEqual(recipe["total_frames"], 20)
        pages = recipe["sheets"]
        self.assertEqual([len(page["cells"]) for page in pages], [7, 7, 6])
        self.assertEqual([(page["columns"], page["rows"]) for page in pages], [(3, 3), (3, 3), (3, 2)])
        self.assertEqual([(c["action"], c["direction"], c["pose"]) for page in pages for c in page["cells"]],
                         [(a, d, i) for a, count in (("jump", 6), ("attack", 4))
                          for d in ("L", "O") for i in range(1, count + 1)])
        self.assertIn("A poeira nasce no contato", pages[0]["prompt"])
        self.assertNotIn("A poeira nasce", pages[-1]["prompt"])
        self.assertIn("As faíscas aparecem", pages[-1]["prompt"])
        self.assertIn("tamanho da cabeça ou do capacete", pages[0]["prompt"])
        self.assertIn("review_sprite_prompt_sheets", recipe["prompt"])
        with self.assertRaisesRegex(ValueError, "número de folhas"):
            prompt_composer.compose({"actions": ["walk", "run"], "sheet_count": 1})
        with self.assertRaisesRegex(ValueError, "compatível"):
            prompt_composer.compose({"actions": ["attack"], "effects": ["landing_dust"]})
        self.assertEqual(prompt_composer.compose({"actions": ["still"]})["total_frames"], 1)

    def test_geometry_review_locates_drift_across_sheets_before_import(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = Service(root)
            self.addCleanup(service.close)
            original = service.document
            options = {"subject": "Prova de escala", "actions": ["still", "idle"], "width": 24, "height": 24,
                       "frames_per_action": {"idle": 3}, "sheet_count": 2}
            paths = []
            for page, silhouettes in enumerate((((8, 20, 8), (8, 20, 8)), ((6, 14, 6), (3, 20, 10))), 1):
                sheet = np.zeros((24, 48, 4), np.uint8)
                for col, (top, bottom, width) in enumerate(silhouettes):
                    left = col * 24 + (10 if page == 2 and col == 1 else 7)
                    sheet[top:bottom, left:left + width] = [215, 102, 26, 255]
                path = root / f"folha-{page}.png"
                Image.fromarray(sheet).save(path)
                paths.append(path.name)
            request = {"paths": paths, "options": options}
            report = service.call("review_sprite_prompt_sheets", request)
            self.assertIs(service.document, original)
            self.assertEqual(report["review_frames"], 2)
            self.assertEqual(report["references"]["L"]["ground_y"], 19)
            first = report["frames"][2]
            self.assertEqual((first["sheet"], first["cell"]), (2, 1))
            self.assertEqual([(issue["code"], issue["reference"]) for issue in first["issues"]],
                             [("ground_offset", 0), ("silhouette_change", 0)])
            second = report["frames"][3]
            self.assertEqual([issue["code"] for issue in second["issues"]], ["support_shift", "silhouette_change"])
            imported = service.call("import_sprite_prompt_sheets", request)
            self.assertEqual(imported["geometry_review"], report)

    def test_mcp_prompt_and_local_sheet_conversion(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            service = Service(root)
            self.addCleanup(service.close)
            options = {"subject": "Cachorro subindo uma árvore", "actions": ["climb"],
                       "width": 16, "height": 16, "sheet_count": 2}
            plan = service.call("build_sprite_prompt", {"options": options})
            self.assertIn("Escalada", plan["prompt"])
            self.assertEqual(plan["options"]["effects"], [])
            personal = root / "local" / "prompts"
            personal.mkdir(parents=True)
            (personal / "privado.txt").write_text("Privado\nResumo\nPROMPT\nTexto.", encoding="utf-8")
            templates = {item["id"]: item for item in service.call("list_prompt_templates")}
            self.assertNotIn("privado.txt", templates)
            self.assertTrue(templates["17-gato-cavaleiro.txt"]["example"])
            self.assertFalse(templates["06-pulo-e-pulo-duplo.txt"]["example"])
            example = service.call("get_prompt_template", {"template": "17-gato-cavaleiro.txt"})
            self.assertTrue(example["example"])
            with self.assertRaisesRegex(ValueError, "personagem e movimentos próprios"):
                service.call("build_sprite_prompt", {"options": options, "template": example["id"]})
            with self.assertRaises(ValueError):
                service.call("get_prompt_template", {"template": "privado.txt"})
            pngs = []
            for page in range(2):
                source = np.zeros((32, 96, 4), np.uint8)
                for i in range(3):
                    source[10 + page:20 + page, i*32 + 13 + i:i*32 + 19 + i] = [220, 110, 20, 255]
                path = root / f"folha-{page + 1}.png"
                Image.fromarray(source).save(path)
                pngs.append(path.name)
            result = service.call("import_sprite_prompt_sheets", {"paths": pngs, "options": options})
            self.assertEqual((result["width"], result["height"], result["frames"]), (16, 16, 6))
            doc = service.document
            self.assertEqual([frame.clip for frame in doc.state.frames], ["Escalada"] * 6)
            self.assertFalse(np.array_equal(doc.composite(0), doc.composite(1)))
            for frame in range(6):
                self.assertEqual(set(np.unique(doc.composite(frame)[..., 3])), {0, 255})
            with self.assertRaisesRegex(ValueError, "caminho relativo"):
                service.call("import_sprite_prompt_sheets", {"paths": ["../externo.png", pngs[1]], "options": options})
            Image.new("RGB", (96, 32), "white").save(root / pngs[1])
            with self.assertRaisesRegex(ValueError, "encosta no recorte"):
                service.call("import_sprite_prompt_sheets", {"paths": pngs, "options": options})
            self.assertIs(service.document, doc)
