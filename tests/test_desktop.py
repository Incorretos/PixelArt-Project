from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import Request, urlopen
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from pixelstudio import imaging
from pixelstudio.document import Document
from pixelstudio.ui.main import Studio
from pixelstudio.ui.live_api import LiveApi
from pixelstudio.ui.mcp_host import WindowAlreadyOpen, WindowMcp
from pixelstudio.transport import META, MODERN


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["teste-qt"])
        cls.app.setStyle("Fusion")

    def setUp(self):
        self.root = TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.window = Studio(self.root.name, restore_settings=False)
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.close)

    def close(self):
        self.window.dirty = False
        self.window.close()
        self.app.processEvents()

    def wait_for_job(self):
        for _ in range(250):
            self.app.processEvents()
            if self.window.job is None:
                return
            QTest.qWait(20)
        self.fail("Job Qt não concluiu")

    def test_smoke_canvas_and_shortcuts(self):
        win = self.window
        initial = win.doc.get_pixel(1, 1)
        target = win.canvas.pixel_rect(win.canvas.board(), 1, 1).center()
        QTest.mouseClick(win.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target)
        self.assertNotEqual(win.doc.get_pixel(1, 1), initial)
        self.assertTrue(win.undo_button.isEnabled())
        self.assertTrue(win.dirty)
        win.undo_button.click()
        self.assertEqual(win.doc.get_pixel(1, 1), initial)
        win.redo_button.click()
        self.assertNotEqual(win.doc.get_pixel(1, 1), initial)
        win.tool_buttons["rect"].click()
        end = win.canvas.pixel_rect(win.canvas.board(), 3, 3).center()
        QTest.mousePress(win.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target)
        QTest.mouseMove(win.canvas, end)
        QTest.mouseRelease(win.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
        self.assertEqual(int(win.canvas.selection.sum()), 9)

    def test_project_picker_and_save_use_a_separate_project_folder(self):
        win = self.window
        root = Path(self.root.name).resolve()
        self.assertEqual(win.project_folder(), root / "Projetos")
        folder = root / "Personagens"
        folder.mkdir()
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(folder)):
            win.choose_project_folder()

        doc = Document(12, 10, "Cavaleiro: prova")
        doc.frame_settings(110, "Repouso", "L")
        doc.add_frame(False)
        doc.frame_settings(165, "Pulo", "L")
        win.set_doc(doc, dirty=True)
        project = folder / "Cavaleiro_ prova.pixelstudio"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(project.with_suffix("")), "")) as picker:
            self.assertTrue(win.save_as())
        self.assertEqual(Path(picker.call_args.args[2]), project)
        self.assertEqual(win.path, project)

        png = folder / "Cavaleiro.png"
        Image.new("RGBA", (12, 10), (1, 2, 3, 124)).save(png)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(png), "")) as picker:
            win.import_image()
            self.assertNotIn("*.pixelstudio", picker.call_args.args[3])
        self.assertIsNone(win.path)
        self.assertEqual(win.doc.get_pixel(0, 0), [1, 2, 3, 124])
        self.assertEqual(len(win.doc.state.frames), 1)

        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(project), "")) as picker:
            win.open_project()
        self.assertEqual(picker.call_args.args[2:], (str(folder), "Projetos editáveis (*.pixelstudio)"))
        self.assertEqual(win.path, project)
        self.assertEqual([(frame.clip, frame.duration) for frame in win.doc.state.frames],
                         [("Repouso", 110), ("Pulo", 165)])

    def test_pan_tool_drags_the_zoomed_view_without_editing_pixels(self):
        win = self.window
        canvas = win.canvas
        canvas.set_zoom(32)
        canvas.selection = win.doc.box_mask(3, 4, 6, 5)
        selection = canvas.selection.copy()
        pixels, revision = win.doc.composite().copy(), win.doc.revision
        origin = canvas.rect().center()
        delta = QPoint(72, -85)
        win.tool_buttons["pan"].click()
        self.assertEqual(canvas.cursor().shape(), Qt.CursorShape.OpenHandCursor)
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=origin)
        self.assertEqual(canvas.cursor().shape(), Qt.CursorShape.ClosedHandCursor)
        QTest.mouseMove(canvas, origin + delta)
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=origin + delta)
        self.assertEqual(canvas.offset, delta)
        self.assertEqual(canvas.cursor().shape(), Qt.CursorShape.OpenHandCursor)
        self.assertEqual(canvas.zoom, 32)

        win.tool_buttons["pencil"].click()
        QTest.mousePress(canvas, Qt.MouseButton.MiddleButton, pos=origin)
        QTest.mouseMove(canvas, origin - delta)
        QTest.mouseRelease(canvas, Qt.MouseButton.MiddleButton, pos=origin - delta)
        self.assertEqual(canvas.offset, QPoint())
        self.assertEqual(canvas.cursor().shape(), Qt.CursorShape.CrossCursor)
        self.assertEqual(win.doc.revision, revision)
        self.assertFalse(win.dirty)
        np.testing.assert_array_equal(canvas.selection, selection)
        np.testing.assert_array_equal(win.doc.composite(), pixels)

    def test_prompt_catalog_search_preview_and_copy(self):
        win = self.window
        page = win.prompt_page
        clipboard = self.app.clipboard()
        original_clipboard = clipboard.text()
        doc, revision = win.doc, win.doc.revision
        with patch("pixelstudio.ui.prompt_page.QDesktopServices.openUrl", return_value=True) as open_url:
            page.open_folder()
        folder = Path(self.root.name) / "local" / "prompts"
        self.assertTrue(folder.is_dir())
        self.assertEqual(Path(open_url.call_args.args[0].toLocalFile()).resolve(), folder.resolve())
        (folder / "01-direcao-e-escala.txt").write_text(
            "Revisão da lâmina\n\nVerifica brilho e contorno.\n\nPROMPT\n\n<b>Confira</b> a ponta.\n", encoding="utf-8"
        )
        (folder / "quebrado.txt").write_text("Arquivo sem cabeçalho", encoding="utf-8")
        (folder / "ignorado.py").write_text("raise Exception('Não executar')", encoding="utf-8")
        win.mode_buttons[win.prompts_mode].click()
        self.assertEqual(win.stack.currentWidget(), page)
        page.tabs.setCurrentWidget(page.library)
        self.assertEqual(page.list.count(), 18)
        self.assertIn("quebrado.txt", page.status.toolTip())
        page.origin.setCurrentIndex(1)
        self.assertEqual(page.list.count(), 17)
        page.search.setText("pulo duplo")
        self.assertGreaterEqual(page.list.count(), 1)
        self.assertIn("pulo duplo", page.preview.toPlainText().lower())
        page.origin.setCurrentIndex(2)
        self.assertFalse(page.copy_button.isEnabled())
        page.search.setText("lamina contorno")
        self.assertEqual(page.title.text(), "Revisão da lâmina")
        self.assertEqual(page.summary.text(), "Verifica brilho e contorno.")
        self.assertTrue(page.preview.isReadOnly())
        self.assertEqual(clipboard.text(), original_clipboard)
        with patch("pixelstudio.ui.prompt_page.QApplication.clipboard") as copy_target:
            page.copy_button.click()
        copy_target.return_value.setText.assert_called_once_with("<b>Confira</b> a ponta.")
        self.assertIs(win.doc, doc)
        self.assertEqual(win.doc.revision, revision)

    def test_visual_prompt_builder_updates_sheets_and_leaves_editor_intact(self):
        win = self.window
        doc = win.doc
        page = win.prompt_page
        win.mode_buttons[win.prompts_mode].click()
        self.assertTrue(win.left_dock.isHidden())
        builder = page.builder
        self.assertEqual(builder.subject.text(), "")
        self.assertFalse(builder.copy_button.isEnabled())
        builder.subject.setText("Cavaleiro com elmo de leão-marinho")
        self.assertEqual(builder.draft["total_frames"], 6)
        builder.directions["O"].setChecked(True)
        builder.effects["landing_dust"].setChecked(True)
        builder.sheets.setValue(2)
        self.assertEqual(builder.draft["total_frames"], 12)
        self.assertEqual(builder.sheet.count(), 3)
        self.assertIn("A poeira nasce no contato", builder.preview.toPlainText())
        builder.sheet.setCurrentIndex(2)
        self.assertIn("esquerda", builder.preview.toPlainText())
        self.assertNotIn("direita, poses", builder.preview.toPlainText())
        builder.actions["jump"].click()
        self.assertFalse(builder.copy_button.isEnabled())
        self.assertFalse(builder.effects["landing_dust"].isEnabled())
        builder.actions["climb"].click()
        self.assertTrue(builder.copy_button.isEnabled())
        self.assertNotIn("A poeira nasce", builder.preview.toPlainText())
        win.switch(0)
        self.assertFalse(win.left_dock.isHidden())
        self.assertIs(win.doc, doc)
        self.assertFalse(win.dirty)

    def test_prompt_builder_applies_one_frame_count_to_selected_movements(self):
        win = self.window
        win.switch(win.prompts_mode)
        builder = win.prompt_page.builder
        builder.subject.setText("Cavaleiro com elmo de leão-marinho")
        for key in ("still", "walk"):
            builder.actions[key].click()
        for key in ("O", "S"):
            builder.directions[key].click()
        builder.batch_count.setValue(10)
        builder.apply_count_button.click()
        self.assertEqual(builder.draft["options"]["frames_per_action"], {"still": 1, "walk": 10, "jump": 10})
        self.assertEqual(builder.counts["run"].value(), 8)
        self.assertEqual(builder.draft["total_frames"], 63)
        self.assertEqual(len(builder.draft["sheets"]), 6)
        builder.counts["jump"].setValue(8)
        self.assertEqual(builder.draft["total_frames"], 57)

        for key in ("run", "attack"):
            builder.actions[key].click()
        builder.batch_count.setValue(16)
        before = builder.draft
        builder.apply_count_button.click()
        self.assertIs(builder.draft, before)
        self.assertIn("195 quadros", builder.status.text())

    def test_prompt_library_distinguishes_guides_from_complete_examples(self):
        win = self.window
        win.switch(win.prompts_mode)
        page = win.prompt_page
        page.builder.subject.setText("Cavaleiro com elmo de leão-marinho")
        page.tabs.setCurrentWidget(page.library)
        page.search.setText("gato cavaleiro")
        self.assertIn("Exemplo", page.usage.text())
        self.assertTrue(page.copy_button.isEnabled())
        self.assertTrue(page.configure_button.isHidden())
        page.search.setText("animar pulo e pulo duplo")
        self.assertIn("Guia opcional", page.usage.text())
        page.configure_button.click()
        self.assertIs(page.tabs.currentWidget(), page.builder)
        text = page.builder.preview.toPlainText()
        self.assertIn("Assunto: Cavaleiro com elmo de leão-marinho.", text)
        self.assertIn("Guia de técnica opcional", text)
        self.assertNotIn("gato cavaleiro", text)
        page.builder.remove_template.click()
        self.assertIsNone(page.builder.draft["template"])
        self.assertEqual(page.builder.draft["total_frames"], 6)

    def test_analysis_generation_timeline_and_save(self):
        win = self.window
        for i in range(7):
            win.mode_buttons[i].click()
            self.assertEqual(win.stack.currentIndex(), i)
        win.mode_buttons[1].click()
        win.work.run_analysis()
        self.wait_for_job()
        self.assertGreater(win.work.analysis_tree.topLevelItemCount(), 0)
        win.mode_buttons[3].click()
        win.work.prompt.setText("Poção azul")
        win.work.generate()
        self.wait_for_job()
        self.assertEqual(win.work.proposal.shape, (32, 32, 4))
        self.assertTrue(win.work.new_button.isEnabled())
        win.work.new_button.click()
        self.assertEqual(win.doc.state.name, "Poção azul")
        win.mode_buttons[5].click()
        win.edit(win.doc.add_frame, True)
        self.assertEqual(win.timeline.frames.count(), 2)
        win.edit(win.doc.frame_settings, 40)
        self.assertTrue(win._save(Path(self.root.name) / "demo.pixelstudio"))
        self.assertFalse(win.dirty)

    def test_grid_preview_and_editable_animation_from_desktop(self):
        win = self.window
        root = Path(self.root.name)
        sprite = np.zeros((12, 16, 4), np.uint8)
        sprite[3:9, 5:10] = (211, 121, 64, 255)
        sprite[4, 6:9] = (31, 17, 55, 255)
        sprite[9, 6:9] = (70, 86, 179, 255)
        path = root / "original.png"
        Image.fromarray(sprite.repeat(6, axis=0).repeat(6, axis=1)).save(path)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            win.work.choose_grid_image()
        self.wait_for_job()
        self.assertEqual(win.stack.currentIndex(), 4)
        np.testing.assert_array_equal(win.work.proposal, sprite)
        win.work.new_button.click()
        self.assertEqual(win.doc.state.name, "original")
        self.assertEqual(len(win.doc.state.palette), 3)
        self.assertTrue(win._save(root / "original.pixelstudio"))

        attack = Document(16, 12, "Ataque", sprite)
        attack.frame_settings(75, "Ataque", "L", {"arma": [8, 5]})
        attack.add_frame(False, np.roll(sprite, 1, axis=1))
        attack.frame_settings(140, "Ataque", "L", {"arma": [9, 5]})
        imaging.export(attack, root / "ataque.png", "sheet")
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(root / "ataque.json"), "")):
            win.import_animation()
        self.wait_for_job()
        self.assertEqual(win.stack.currentIndex(), 5)
        self.assertTrue(win.dirty)
        self.assertEqual(win.timeline.frames.count(), 2)
        self.assertEqual([frame.duration for frame in win.doc.state.frames], [75, 140])
        def align_all(title, fields):
            fields[0][1].setCurrentIndex(2)
            return True

        with patch.object(win, "form", side_effect=align_all):
            win.normalize_animation()
        with patch.object(win, "form", return_value=True):
            win.add_animation_effect()
        np.testing.assert_array_equal(win.doc.composite(1), sprite)
        np.testing.assert_array_equal(win.doc.current.layers[0].pixels, sprite)
        self.assertEqual(win.doc.active.name, "Efeito · Brilho")
        win.toggle_play()
        win.play_next()
        self.assertEqual(win.doc.state.frame, 1)
        win.play_next()
        self.assertEqual(win.doc.state.frame, 0)
        win.stop_play()

    def test_playback_scope_keeps_order_duration_and_clip_direction(self):
        win = self.window
        doc = Document(16, 16)
        doc.frame_settings(350, "Pose única", "L", {})
        for duration, direction in ((310, "L"), (420, "O"), (530, "L")):
            doc.add_frame(False)
            doc.frame_settings(duration, "Pulo", direction, {})
        win.set_doc(doc)
        win.select_frame(1)
        revision = doc.revision
        timeline, animation_scope = win.timeline, win.work.animation_playback_scope
        self.assertEqual(timeline.playback_scope.currentData(), "clip")
        timeline.play_button.click()
        self.assertEqual(win.play_timer.interval(), 310)
        self.assertEqual(timeline.play_button.accessibleName(), "Pausar (Espaço)")
        for index, duration in ((3, 530), (1, 310)):
            win.play_next()
            self.assertEqual(doc.state.frame, index)
            self.assertEqual(win.play_timer.interval(), duration)

        animation_scope.setCurrentIndex(animation_scope.findData("all"))
        self.assertEqual(timeline.playback_scope.currentText(), "Todos os quadros")
        self.assertTrue(win.playing)
        for index, duration in ((2, 420), (3, 530), (0, 350), (1, 310)):
            win.play_next()
            self.assertEqual(doc.state.frame, index)
            self.assertEqual(timeline.frames.currentRow(), index)
            self.assertEqual(win.play_timer.interval(), duration)

        timeline.play_button.click()
        self.assertFalse(win.play_timer.isActive())
        self.assertEqual(timeline.play_button.accessibleName(), "Reproduzir (Espaço)")
        win.select_frame(0)
        timeline.play_button.click()
        self.assertTrue(win.playing)
        self.assertEqual(doc.revision, revision)
        self.assertFalse(win.dirty)

    def test_directed_candidates_and_motion_preview_in_desktop(self):
        win = self.window
        root = Path(self.root.name)
        original = np.zeros((32, 32, 4), np.uint8)
        original[8:24, 12:21] = (39, 145, 140, 255)
        variant = original.copy()
        variant[11, 18] = (255, 211, 92, 255)
        paths = [root / "base.png", root / "variante.png"]
        for path, pixels in zip(paths, (original, variant)):
            Image.fromarray(pixels).save(path)
        with patch.object(QFileDialog, "getOpenFileNames", return_value=(list(map(str, paths)), "")):
            win.work.import_directed()
        self.wait_for_job()
        self.assertEqual(win.work.art_choice.count(), 2)
        win.work.art_choice.setCurrentIndex(1)
        win.work.art_compare.setCurrentIndex(1)
        win.work.show_directed_candidate()
        np.testing.assert_array_equal(win.work.original, original)
        np.testing.assert_array_equal(win.work.proposal, variant)
        win.work.new_from_proposal()
        self.assertEqual(win.doc.state.name, "variante")
        self.assertEqual(len(win.doc.state.palette), 2)

        class TestArtist:
            def animate(self, _pixels, _action, _count, _direction):
                return [(original, 90), (variant, 135)]

        win.artist = TestArtist()
        with patch.object(win, "form", return_value=True) as dialogs:
            win.generate_motion_with_artist()
            self.wait_for_job()
        self.assertEqual([call.args[0] for call in dialogs.call_args_list],
                         ["Gerar poses com IA", "Revisar e inserir poses"])
        self.assertEqual([frame.duration for frame in win.doc.state.frames[1:]], [90, 135])
        np.testing.assert_array_equal(win.doc.composite(0), variant)

    def test_live_desktop_rpc_updates_canvas_document(self):
        win = self.window
        api = win.live_api = LiveApi(win, 0)
        received = []
        def request():
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "set_pixel",
                               "params": {"x": 0, "y": 0, "color": [25, 65, 95, 250]}}).encode()
            with urlopen(Request(f"http://127.0.0.1:{api.server.server_port}/rpc", body,
                                 {"Authorization": "Bearer " + api.token, "Content-Type": "application/json"}),
                         timeout=5) as response:
                received.append(json.load(response))
        thread = Thread(target=request)
        thread.start()
        for _ in range(100):
            self.app.processEvents()
            if received:
                break
            QTest.qWait(20)
        thread.join(5)
        self.assertTrue(received)
        self.assertEqual(win.doc.get_pixel(0, 0), [25, 65, 95, 250])
        self.assertEqual(received[0]["result"]["changed"], [[0, 0]])
        self.assertTrue(win.dirty)

    def test_native_mcp_clients_share_visible_canvas_and_respect_pause(self):
        win = self.window
        env = {"LOCALAPPDATA": self.root.name, "PYTHONUTF8": "1"}
        with patch.dict(os.environ, env):
            win.mcp_host = WindowMcp(win)
            with self.assertRaises(WindowAlreadyOpen):
                WindowMcp(win)
            companion_env = dict(os.environ)
        win.mcp_pace.setValue(0)
        win.switch(3)

        def run_message(messages, read_only=False):
            replies = []
            failures = []
            command = [sys.executable, "-m", "pixelstudio", "--workspace", self.root.name]
            if read_only:
                command.append("--read-only")

            def client():
                try:
                    raw = "\n".join(json.dumps({"jsonrpc": "2.0", **message}) for message in messages) + "\n"
                    result = subprocess.run(command + ["mcp"], input=raw, text=True, encoding="utf-8",
                                            capture_output=True, env=companion_env, timeout=25, check=True)
                    replies.extend(json.loads(line)["result"] for line in result.stdout.splitlines())
                except Exception as error:
                    failures.append(error)

            thread = Thread(target=client, daemon=True)
            thread.start()
            for _ in range(1000):
                self.app.processEvents()
                if not thread.is_alive():
                    break
                QTest.qWait(20)
            self.assertFalse(thread.is_alive(), "Cliente MCP não respondeu")
            self.assertFalse(failures, failures)
            return replies

        def call(name, arguments, extra=None):
            return {"id": 3, "method": "tools/call", "params": {
                "name": name, "arguments": arguments, **(extra or {})}}

        a = run_message([
            {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25",
                                                            "clientInfo": {"name": "Agente A", "version": "1"}}},
            call("set_pixels", {"pixels": [[0, 0, [11, 22, 33, 255]], [1, 0, [70, 90, 100, 255]]]})])
        self.assertEqual(a[-1]["structuredContent"]["changed"], [[0, 0], [1, 0]])
        self.assertEqual(win.stack.currentIndex(), 0)
        self.assertTrue(win.mcp_dock.isVisible())
        self.assertIn("Agente A", win.mcp_events.item(0).text())
        self.assertIn("2 px alterados", win.mcp_events.item(0).text())
        self.assertEqual(win.doc.get_pixel(1, 0), [70, 90, 100, 255])
        last = {META + "protocolVersion": MODERN, META + "clientCapabilities": {},
                META + "clientInfo": {"name": "Agente B", "version": "1"}}
        modern = run_message([
            {"id": 1, "method": "server/discover", "params": {"_meta": last}},
            call("get_pixel", {"x": 1, "y": 0}, {"_meta": last})])
        self.assertIn(MODERN, modern[0]["supportedVersions"])
        self.assertEqual(modern[-1]["structuredContent"]["rgba"], [70, 90, 100, 255])
        self.assertIn("Agente B", win.mcp_events.item(0).text())
        shown = run_message([call("show_sprite_prompt", {
            "options": {"subject": "Cachorro subindo uma árvore", "actions": ["climb"], "sheet_count": 2}
        })])[-1]
        self.assertFalse(shown["isError"])
        self.assertEqual(win.stack.currentWidget(), win.prompt_page)
        self.assertEqual(win.prompt_page.builder.preview.toPlainText(), shown["structuredContent"]["prompt"])
        clip = run_message([
            call("assemble_animation_clip", {"clip": "Defesa", "direction": "L", "sources": [0, 0]}),
            call("set_animation_playback", {"playing": True}),
        ])
        self.assertEqual(clip[0]["structuredContent"]["frames"], [1, 2])
        self.assertTrue(clip[1]["structuredContent"]["playing"])
        self.assertEqual(clip[1]["structuredContent"]["scope"], "clip")
        self.assertTrue(win.playing)
        whole = run_message([call("set_animation_playback", {"playing": True, "scope": "all"})])[-1]
        self.assertEqual(whole["structuredContent"]["scope"], "all")
        self.assertEqual(win.timeline.playback_scope.currentData(), "all")
        invalid = run_message([call("set_animation_playback", {"playing": True, "scope": "invalid"})])[-1]
        self.assertTrue(invalid["isError"])
        self.assertEqual(win.timeline.playback_scope.currentData(), "all")
        stopped = run_message([call("set_animation_playback", {"playing": False})])
        self.assertFalse(stopped[-1]["structuredContent"]["playing"])
        self.assertFalse(win.playing)
        self.assertTrue(run_message([call("export_sprite", {"path": "../fora.png"})])[-1]["isError"])
        self.assertTrue(run_message([call("export_sprite", {"path": "programa.py", "kind": "png"})])[-1]["isError"])
        self.assertTrue(run_message([call("start_generation_experiment", {"config": {"model_calls": 1}})])[-1]["isError"])
        self.assertTrue(run_message([call("set_pixel", {"x": 1, "y": 0, "color": [0, 0, 0, 0]})], read_only=True)[-1]["isError"])
        endpoint = win.mcp_host.endpoint
        descriptor = endpoint.read_text(encoding="utf-8")
        try:
            endpoint.write_text(json.dumps({**json.loads(descriptor), "token": "X" * 43}), encoding="utf-8")
            invalid = run_message([call("get_pixel", {"x": 1, "y": 0})])[-1]
            self.assertTrue(invalid["isError"])
            self.assertIn("Credencial local inválida", invalid["structuredContent"]["error"])
        finally:
            endpoint.write_text(descriptor, encoding="utf-8")
        win.mcp_access.setChecked(False)
        self.assertTrue(run_message([call("get_pixel", {"x": 1, "y": 0})])[-1]["isError"])
        self.assertEqual(win.doc.get_pixel(1, 0), [70, 90, 100, 255])


if __name__ == "__main__":
    unittest.main()
