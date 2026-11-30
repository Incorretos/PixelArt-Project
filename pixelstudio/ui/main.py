"""Janela principal e integração dos fluxos de trabalho."""
from pathlib import Path
from time import monotonic, strftime
from uuid import uuid4
import json
import os
import re
import sys

import numpy as np
from PySide6.QtCore import QSettings, QSize, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QDockWidget,
    QFileDialog, QFormLayout, QFrame, QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenuBar,
    QMessageBox, QPlainTextEdit, QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from .canvas import Canvas, thumbnail
from .prompt_page import PromptPage
from .theme import DARK, LIGHT, icon, stylesheet
from .widgets import LayerPanel, PalettePanel, Preview, Timeline, button, combo, horizontal, label, spin, tool_button
from .workspaces import Workspaces, text_output
from .. import analysis, animation_io, art_direction, effects, generation, imaging, motion, palette, rig
from ..artist import ACTIONS, RetroDiffusion
from ..document import Document, LOCKS, matrix
from ..desktop_mcp import default_workspace
from ..models import CompatibleVision, load_grid_model
from ..service import Service

MODES = ("Editor", "Análise", "Biblioteca", "Geração", "Comparação", "Animação", "Laboratório", "Prompts")
TOOLS = (
    ("pencil", "Lápis", "B"), ("eraser", "Borracha", "E"), ("dropper", "Conta-gotas", "I"),
    ("fill", "Preencher", "G"), ("line", "Linha", "L"), ("rect", "Seleção retangular", "M"),
    ("lasso", "Seleção livre", "A"), ("move", "Mover pixels", "V"), ("pan", "Mover vista", "H"),
    ("shade", "Sombra", "D"),
)


class Job(QThread):
    result = Signal(object)
    failure = Signal(str)

    def __init__(self, task, parent):
        super().__init__(parent)
        self.task = task

    def run(self):
        try:
            value = self.task()
        except Exception as error:
            self.failure.emit(str(error))
        else:
            self.result.emit(value)


class Studio(QMainWindow):
    playback_scope_changed = Signal(str)
    playback_changed = Signal(bool)

    def __init__(self, workspace=None, restore_settings=True):
        super().__init__()
        self.settings = QSettings("PixelStudio", "PixelArtIntelligenceStudio")
        self.restore_settings = restore_settings
        if workspace is None:
            workspace = default_workspace()
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        folder = self.settings.value("projects/folder", "", type=str) if restore_settings else ""
        self._project_folder = Path(folder) if folder else None
        self.service = Service(self.workspace)
        self.artist = None
        self.db = self.service.database
        self.doc = self.demo()
        self.service.document = self.doc
        self.path = None
        self.dirty = False
        self.job = None
        self.job_done = None
        self.live_api = None
        self.mcp_host = None
        self._last_mcp_activity = -float("inf")
        self.tool_buttons = {}
        self._prompt_docks = None
        self._clipboard = None
        self._theme = self.settings.value("theme", "dark") if restore_settings else "dark"
        self.colors = DARK if self._theme == "dark" else LIGHT
        self.setStyleSheet(stylesheet(self.colors))
        self.setWindowIcon(icon("logo"))
        self.setMinimumSize(1060, 690)
        self.resize(1360, 862)
        self.setDockNestingEnabled(True)
        self.setCorner(Qt.Corner.BottomLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.setCorner(Qt.Corner.BottomRightCorner, Qt.DockWidgetArea.RightDockWidgetArea)
        self.canvas = Canvas(self.doc, self.colors)
        self.canvas.edited.connect(self._canvas_edited)
        self.canvas.hovered.connect(self.update_hover)
        self.canvas.sampled.connect(self.set_color)
        self.canvas.failed.connect(self.note)
        self.canvas.selection_changed.connect(self.update_status)
        self.stack = QStackedWidget()
        self.play_timer = QTimer(self)
        self.play_timer.setSingleShot(True)
        self.play_timer.timeout.connect(self.play_next)
        self.playing = False
        self.playback_scope = "clip"
        self.play_group = None
        self.stack.addWidget(self._editor())
        self.work = Workspaces(self)
        for widget in (self.work.analysis_page, self.work.library_page, self.work.generation_page,
                       self.work.comparison_page, self.work.animation_page, self.work.lab_page):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(widget)
            self.stack.addWidget(scroll)
        self.prompt_page = PromptPage(self)
        self.prompts_mode = self.stack.addWidget(self.prompt_page)
        self.setCentralWidget(self.stack)
        self.left_dock = self.dock("Ferramentas", self._tools(), Qt.DockWidgetArea.LeftDockWidgetArea)
        self.right_dock = self.dock("Inspetor", self._inspector(), Qt.DockWidgetArea.RightDockWidgetArea)
        self.timeline = Timeline(self)
        self.timeline_dock = self.dock("Linha do tempo", self.timeline, Qt.DockWidgetArea.BottomDockWidgetArea)
        self.mcp_dock = self.dock("MCP ao vivo", self._mcp_panel(), Qt.DockWidgetArea.BottomDockWidgetArea)
        self.tabifyDockWidget(self.timeline_dock, self.mcp_dock)
        self.mcp_dock.hide()
        self.ai_dock = self.dock("Painel de IA", self._ai(), Qt.DockWidgetArea.RightDockWidgetArea)
        self.tabifyDockWidget(self.right_dock, self.ai_dock)
        self.ai_dock.hide()
        self._header()
        self._menus()
        self.status_summary = label("", "Code")
        self.status_cursor = label("x —   y —", "Code")
        self.statusBar().addPermanentWidget(self.status_cursor)
        self.statusBar().addPermanentWidget(self.status_summary)
        self.resizeDocks([self.left_dock, self.right_dock], [169, 301], Qt.Orientation.Horizontal)
        self.resizeDocks([self.timeline_dock], [177], Qt.Orientation.Vertical)
        if restore_settings:
            geometry = self.settings.value("geometry")
            state = self.settings.value("panels")
            if geometry:
                self.restoreGeometry(geometry)
            if state:
                self.restoreState(state)
        self.experiment_timer = QTimer(self)
        self.experiment_timer.timeout.connect(self.work.refresh_experiment)
        self.experiment_timer.start(420)
        self.update_all()
        self.note("Pronto")

    @staticmethod
    def demo():
        sample = generation.generate("Espada de cristal turquesa", 32, 32, 12)
        document = Document(32, 32, "Lâmina prismática", sample.pixels)
        document.active.name = "Sprite base"
        document.current.regions = sample.regions
        document.current.anchors = {"pivô": (7, 27)}
        return document

    def dock(self, title, widget, area):
        dock = QDockWidget(title, self)
        dock.setObjectName("dock-" + title)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def _header(self):
        self.header = QWidget()
        container = QVBoxLayout(self.header)
        container.setContentsMargins(0, 0, 0, 0)
        container.setSpacing(0)
        self.menu = QMenuBar(self.header)
        self.menu.setNativeMenuBar(False)
        container.addWidget(self.menu)
        bar = QWidget()
        bar.setObjectName("TopBar")
        bar.setMinimumHeight(51)
        row = horizontal()
        row.setContentsMargins(13, 5, 12, 5)
        row.setSpacing(3)
        logo = label()
        logo.setPixmap(icon("logo").pixmap(23, 23))
        row.addWidget(logo)
        row.addWidget(label("Pixel Art Intelligence Studio", "StudioTitle"))
        row.addSpacing(8)
        modes = QButtonGroup(self)
        modes.setExclusive(True)
        self.mode_buttons = []
        for i, title in enumerate(MODES):
            control = QToolButton()
            control.setText(title)
            control.setProperty("mode", True)
            control.setCheckable(True)
            control.setChecked(i == 0)
            modes.addButton(control, i)
            control.clicked.connect(lambda checked=False, index=i: self.switch(index))
            row.addWidget(control)
            self.mode_buttons.append(control)
        row.addStretch()
        row.addWidget(button("Painel de IA", self.open_ai, glyph="spark"))
        row.addWidget(button("Exportar", self.export, True))
        bar.setLayout(row)
        container.addWidget(bar)
        self.setMenuWidget(self.header)

    def _editor(self):
        view = QWidget()
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        project = QWidget()
        project.setObjectName("ProjectLine")
        project.setMinimumHeight(43)
        self.project_title = label("", "ProjectName")
        self.project_size = label("", "Code")
        top = horizontal(self.project_title, self.project_size)
        top.setContentsMargins(13, 6, 11, 6)
        top.addStretch()
        top.addWidget(tool_button("new", "Novo projeto (Ctrl+N)", self.new))
        top.addWidget(button("Abrir projeto", self.open_project, glyph="open"))
        top.addWidget(tool_button("save", "Salvar (Ctrl+S)", self.save))
        project.setLayout(top)
        layout.addWidget(project)
        toolbar = QWidget()
        toolbar.setObjectName("CanvasToolbar")
        toolrow = horizontal()
        toolrow.setContentsMargins(8, 4, 8, 4)
        toolrow.setSpacing(4)
        self.active_tool_label = label("Lápis", "Muted")
        self.undo_button = tool_button("undo", "Desfazer (Ctrl+Z)", lambda: self.edit(self.doc.undo))
        self.redo_button = tool_button("redo", "Refazer (Ctrl+Y)", lambda: self.edit(self.doc.redo))
        toolrow.addWidget(self.undo_button)
        toolrow.addWidget(self.redo_button)
        toolrow.addSpacing(7)
        toolrow.addWidget(self.active_tool_label)
        toolrow.addStretch()
        self.grid_button = tool_button("grid", "Grade de pixels", self.toggle_grid, True)
        self.grid_button.setChecked(True)
        toolrow.addWidget(self.grid_button)
        self.zoom_view = spin(1, 48, 12, "×")
        self.zoom_view.setFixedWidth(65)
        self.zoom_view.valueChanged.connect(self.canvas.set_zoom)
        self.canvas.zoom_changed.connect(self._zoom_display)
        toolrow.addWidget(self.zoom_view)
        toolrow.addWidget(button("Ajustar", self.canvas.fit))
        toolbar.setLayout(toolrow)
        layout.addWidget(toolbar)
        layout.addWidget(self.canvas, 1)
        return view

    def _tools(self):
        view = QWidget()
        view.setMinimumWidth(146)
        layout = QVBoxLayout(view)
        layout.setContentsMargins(9, 10, 9, 10)
        layout.setSpacing(3)
        group = QButtonGroup(self)
        group.setExclusive(True)
        for key, title, shortcut in TOOLS:
            control = tool_button(key, f"{title} ({shortcut})", lambda checked=False, kind=key: self.choose_tool(kind), True)
            if key == "pan":
                control.setToolTip("Mover vista (H). Arraste para navegar. O botão do meio funciona em qualquer ferramenta.")
            control.setProperty("tool", True)
            control.setText(title)
            control.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            control.setMinimumHeight(29)
            control.setChecked(key == "pencil")
            group.addButton(control)
            self.tool_buttons[key] = control
            layout.addWidget(control)
        layout.addSpacing(12)
        layout.addWidget(label("Simetria", "Muted"))
        self.symmetry = combo(("Desativada", "Horizontal", "Vertical", "Ambos eixos"))
        self.symmetry.currentIndexChanged.connect(lambda i: setattr(self.canvas, "symmetry", ("none", "x", "y", "xy")[i]))
        layout.addWidget(self.symmetry)
        layout.addSpacing(8)
        layout.addWidget(label("Regiões", "Muted"))
        layout.addWidget(button("Selecionar máscara", self.pick_region))
        layout.addWidget(button("Bloquear seleção", self.lock_dialog, glyph="lock"))
        layout.addWidget(button("Limpar seleção", self.clear_selection))
        layout.addStretch()
        return view

    def _inspector(self):
        view = QWidget()
        view.setMinimumWidth(268)
        layout = QVBoxLayout(view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        for title in ("Prévia de escala", "Paleta do sprite", "Camadas"):
            header = label(title, "PanelLabel")
            header.setContentsMargins(10, 8, 5, 3)
            layout.addWidget(header)
            if title == "Prévia de escala":
                self.preview = Preview()
                self.preview.background_changed.connect(self.change_background)
                layout.addWidget(self.preview)
            elif title == "Paleta do sprite":
                self.palette = PalettePanel(self)
                self.palette.color_changed.connect(lambda color: setattr(self.canvas, "color", color))
                layout.addWidget(self.palette)
            else:
                self.layers = LayerPanel(self)
                layout.addWidget(self.layers, 1)
        return view

    def _ai(self):
        view = QWidget()
        view.setMinimumWidth(274)
        layout = QVBoxLayout(view)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        self.ai_state = label("Adaptador multimodal sem configuração", "Muted")
        self.ai_state.setWordWrap(True)
        layout.addWidget(self.ai_state)
        layout.addWidget(button("Configurar revisor visual", self.configure_vision))
        layout.addWidget(button("Configurar gerador de sprites", self.configure_artist))
        self.ai_instruction = QPlainTextEdit()
        self.ai_instruction.setPlaceholderText("Instrua a IA sobre o que revisar ou corrigir.")
        self.ai_instruction.setMaximumHeight(112)
        layout.addWidget(self.ai_instruction)
        self.ai_scope = QCheckBox("Restringir à seleção atual")
        layout.addWidget(self.ai_scope)
        layout.addLayout(horizontal(button("Pedir revisão", self.ask_vision, True), button("Ir ao laboratório", lambda: self.switch(6))))
        self.ai_output = text_output()
        layout.addWidget(self.ai_output, 1)
        self.preference_profile = QLineEdit("local")
        self.preference_profile.setPlaceholderText("Perfil de preferências")
        layout.addWidget(label("Perfil de preferências", "Muted"))
        layout.addWidget(self.preference_profile)
        layout.addLayout(horizontal(button("Salvar sessão", self.save_session), button("Retomar", self.load_session)))
        endpoint, model = os.getenv("PIXELSTUDIO_VISION_ENDPOINT"), os.getenv("PIXELSTUDIO_VISION_MODEL")
        if endpoint and model:
            try:
                self.service.vision = CompatibleVision(endpoint, model)
                self.ai_state.setText("Modelo: " + model)
            except ValueError as error:
                self.ai_state.setText(str(error))
        return view

    def _action(self, menu, name, callback, shortcut=None, checked=None):
        action = QAction(name, self)
        if checked is not None:
            action.setCheckable(True)
            action.setChecked(checked)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(callback)
        if menu is not None:
            menu.addAction(action)
        else:
            self.addAction(action)
        return action

    def _menus(self):
        files = self.menu.addMenu("Arquivo")
        self._action(files, "Novo sprite…", self.new, "Ctrl+N")
        self._action(files, "Abrir projeto…", self.open_project, "Ctrl+O")
        self._action(files, "Escolher pasta de projetos…", self.choose_project_folder)
        self._action(files, "Abrir exemplo original", self.open_demo)
        files.addSeparator()
        self._action(files, "Importar imagem…", self.import_image)
        self._action(files, "Importar spritesheet…", self.import_sheet)
        self._action(files, "Importar animação (JSON + PNG)…", self.import_animation)
        self._action(files, "Abrir imagem para limpar a grade…", self.work.choose_grid_image)
        files.addSeparator()
        self._action(files, "Salvar", self.save, "Ctrl+S")
        self._action(files, "Salvar como…", self.save_as, "Ctrl+Shift+S")
        self._action(files, "Exportar…", self.export, "Ctrl+Shift+E")
        self._action(files, "Exportar frames…", self.export_frames)
        files.addSeparator()
        self._action(files, "Sair", self.close, "Ctrl+Q")
        edit = self.menu.addMenu("Editar")
        self._action(edit, "Desfazer", lambda: self.edit(self.doc.undo), "Ctrl+Z")
        self._action(edit, "Refazer", lambda: self.edit(self.doc.redo), "Ctrl+Y")
        self._action(edit, "Copiar pixels selecionados", self.copy_pixels, "Ctrl+C")
        self._action(edit, "Colar pixels", self.paste_pixels, "Ctrl+V")
        self._action(edit, "Limpar seleção", self.clear_selection, "Esc")
        edit.addSeparator()
        self._action(edit, "Criar checkpoint…", self.create_checkpoint)
        self._action(edit, "Restaurar checkpoint…", self.restore_checkpoint)
        self._action(edit, "Substituir cor…", self.replace_color)
        self._action(edit, "Quantizar cores…", self.quantize)
        self._action(edit, "Editar paleta…", self.edit_palette)
        self._action(edit, "Espelhar seleção horizontalmente", lambda: self.transform(True))
        self._action(edit, "Espelhar seleção verticalmente", lambda: self.transform(False))
        self._action(edit, "Salvar seleção como região…", self.save_region)
        self._action(edit, "Bloquear/desbloquear região…", self.lock_dialog)
        self._action(edit, "Marcar preferência visual…", self.record_preference)
        view = self.menu.addMenu("Visualizar")
        self._action(view, "Tema claro", self.toggle_theme, checked=self._theme == "light")
        self.grid_action = self._action(view, "Grade", self.toggle_grid, "Ctrl+G", True)
        self._action(view, "Coordenadas detalhadas", self.toggle_coordinates, checked=False)
        self._action(view, "Mostrar diferenças", self.toggle_diff, checked=True)
        self._action(view, "Fundo personalizado…", self.custom_background)
        self._action(view, "Ajustar canvas", self.canvas.fit, "Ctrl+0")
        view.addSeparator()
        for dock in (self.left_dock, self.right_dock, self.timeline_dock, self.ai_dock, self.mcp_dock):
            view.addAction(dock.toggleViewAction())
        tools = self.menu.addMenu("Ferramentas")
        for key, title, shortcut in TOOLS:
            self._action(tools, title, lambda checked=False, kind=key: self.choose_tool(kind), shortcut)
        tools.addSeparator()
        self._action(tools, "MCP ao vivo", self.open_mcp_panel)
        self._action(tools, "API local da janela…", self.configure_live_api)
        self._action(None, "Reproduzir", self.toggle_play, "Space")
        self._action(None, "Anterior", lambda: self.change_frame(-1), "Alt+Left")
        self._action(None, "Próximo", lambda: self.change_frame(1), "Alt+Right")

    def switch(self, index):
        if index == self.prompts_mode:
            if self._prompt_docks is None:
                self._prompt_docks = self.saveState()
                for dock in (self.left_dock, self.right_dock, self.timeline_dock, self.ai_dock, self.mcp_dock):
                    dock.hide()
        elif self._prompt_docks is not None:
            self.restoreState(self._prompt_docks)
            self._prompt_docks = None
        self.stack.setCurrentIndex(index)
        self.mode_buttons[index].setChecked(True)
        if index == 2:
            self.guard(self.work.refresh_library)
        elif index == 3:
            self.guard(self.work.refresh_styles)
        elif index == 5:
            self.work.refresh_animation()
            self.timeline_dock.show()
        elif index == 6:
            self.guard(self.work.refresh_styles)
        elif index == self.prompts_mode:
            self.prompt_page.refresh()
        elif index == 0:
            self.canvas.setFocus()

    def open_ai(self):
        self.ai_dock.show()
        self.ai_dock.raise_()

    def _mcp_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 5, 8, 6)
        self.mcp_access = QCheckBox("Permitir acesso local")
        self.mcp_access.setChecked(not self.restore_settings or self.settings.value("mcp/access", True, type=bool))
        self.mcp_access.toggled.connect(self._mcp_access_changed)
        self.mcp_follow = QCheckBox("Acompanhar no canvas")
        self.mcp_follow.setChecked(not self.restore_settings or self.settings.value("mcp/follow", True, type=bool))
        self.mcp_pace = spin(0, 600, 85, " ms")
        self.mcp_pace.setFixedWidth(78)
        self.mcp_pace.setToolTip("Intervalo entre chamadas para acompanhar os lotes no canvas")
        self.mcp_pace.setAccessibleName("Intervalo de atualização do MCP")
        self.mcp_status = label("Aguardando conexão" if self.mcp_access.isChecked() else "Acesso pausado", "Muted")
        self.mcp_status.setToolTip(str(self.workspace))
        settings = horizontal(self.mcp_access, self.mcp_follow, label("Intervalo", "Muted"), self.mcp_pace)
        settings.addStretch()
        settings.addWidget(self.mcp_status)
        layout.addLayout(settings)
        self.mcp_events = QListWidget()
        self.mcp_events.setAccessibleName("Atividade das ferramentas MCP")
        self.mcp_events.setMinimumHeight(68)
        self.mcp_preview = label()
        self.mcp_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mcp_preview.hide()
        layout.addLayout(horizontal(self.mcp_events, self.mcp_preview), 1)
        return panel

    def open_mcp_panel(self):
        self.mcp_dock.show()
        self.mcp_dock.raise_()

    def _mcp_access_changed(self, enabled):
        if self.restore_settings:
            self.settings.setValue("mcp/access", enabled)
        self.mcp_status.setText("Aguardando conexão" if enabled else "Acesso pausado")
        if not enabled:
            if self.mcp_host is not None:
                self.mcp_host.pause()
            self.canvas.clear_mcp_pixels()
            self.mcp_preview.clear()
            self.mcp_preview.hide()

    def start_mcp_activity(self, client, tool):
        if self.mcp_follow.isChecked() and monotonic() - self._last_mcp_activity > 20:
            if self.isMinimized():
                self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
            self.raise_()
            self.activateWindow()
            if self.stack.currentIndex() != self.prompts_mode and tool != "show_sprite_prompt":
                self.open_mcp_panel()
        self._last_mcp_activity = monotonic()
        self.mcp_status.setText("Executando")
        prefix = f"{strftime('%H:%M:%S')}  {client}  ·  {tool}"
        item = QListWidgetItem(prefix + "  ·  Em andamento")
        self.mcp_events.insertItem(0, item)
        if self.mcp_events.count() > 160:
            self.mcp_events.takeItem(160)
        return item, prefix

    def finish_mcp_activity(self, activity, tool, error, result, document_changed, pixels):
        item, prefix = activity
        if error is not None:
            item.setText(prefix + "  ·  " + error[:150])
            self.mcp_status.setText("Operação recusada")
            return
        count = int(pixels.sum()) if pixels is not None else 0
        item.setText(prefix + (f"  ·  {count} px alterados" if count else "  ·  Concluído"))
        self.mcp_status.setText("Atividade recebida")
        if self.mcp_follow.isChecked():
            if document_changed:
                self.stop_play()
                if self.stack.currentIndex() != 0:
                    self.switch(0)
                self.canvas.flash_mcp_pixels(pixels)
            elif tool == "start_generation_experiment":
                self.switch(6)
        if tool in {"create_candidate", "generate_variation", "get_experiment_candidate",
                    "mutate_candidate", "reconstruct_image", "preview_directed_sprite",
                    "preview_pixel_review"} and isinstance(result, dict) and "rgba" in result:
            proposal = matrix(result["rgba"])
            scale = next((value for value in (4, 2, 1) if max(proposal.shape[:2]) * value <= 94), 1)
            if max(proposal.shape[:2]) <= 94:
                self.mcp_preview.setPixmap(thumbnail(proposal, scale, "xadrez"))
                self.mcp_preview.setToolTip("Prévia da proposta mais recente")
                self.mcp_preview.show()

    def configure_live_api(self):
        if self.live_api is None:
            port = spin(1024, 65535, 8840)
            if not self.form("Iniciar API da janela", (("Porta em 127.0.0.1", port),
                                                        ("Arquivos", label(str(self.workspace), "Code")),
                                                        ("Acesso", label("Edição e leitura do projeto aberto")))):
                return
            from .live_api import LiveApi
            self.live_api = self.guard(LiveApi, self, port.value())
            if self.live_api is None:
                return
        url = f"http://127.0.0.1:{self.live_api.server.server_port}/rpc"
        token = self.live_api.token
        prompt = QMessageBox(self)
        prompt.setWindowTitle("API da janela ativa")
        prompt.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        prompt.setText(url + "\n\nToken Bearer\n" + token)
        copy_button = prompt.addButton("Copiar endereço e token", QMessageBox.ButtonRole.ActionRole)
        close_button = prompt.addButton("Encerrar API", QMessageBox.ButtonRole.DestructiveRole)
        prompt.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
        prompt.exec()
        if prompt.clickedButton() is copy_button:
            QApplication.clipboard().setText(url + "\n" + token)
        elif prompt.clickedButton() is close_button:
            self.close_live_api()

    def close_live_api(self):
        if self.live_api is not None:
            self.live_api.close()
            self.live_api.deleteLater()
            self.live_api = None

    def guard(self, function, *args):
        try:
            return function(*args)
        except (ValueError, TypeError, KeyError, RuntimeError, OSError, IndexError) as error:
            self.note(str(error))
            return None

    def edit(self, function, *args):
        revision = self.doc.revision
        result = self.guard(function, *args)
        if self.doc.revision != revision:
            self.dirty = True
            self.work.invalidate()
            self.update_all()
        return result

    @Slot(bool)
    def _canvas_edited(self, changed):
        if changed:
            self.dirty = True
            self.work.invalidate()
            self.update_all()

    def run_job(self, task, done, status):
        if self.job is not None:
            self.note("Aguarde a operação em andamento.")
            return False
        self.note(status)
        self.job_done = done
        self.job = Job(task, self)
        self.job.result.connect(self._job_result)
        self.job.failure.connect(self.note)
        self.job.finished.connect(self._job_finished)
        self.job.start()
        return True

    @Slot(object)
    def _job_result(self, value):
        if self.job_done is not None:
            self.guard(self.job_done, value)

    @Slot()
    def _job_finished(self):
        self.job.deleteLater()
        self.job = self.job_done = None

    def note(self, text):
        self.statusBar().showMessage(str(text), 11000)

    def update_status(self):
        doc = self.doc
        selected = int(self.canvas.selection.sum()) if self.canvas.selection is not None else 0
        self.status_summary.setText(f"{doc.width}×{doc.height} RGBA    Frame {doc.state.frame + 1}/{len(doc.state.frames)}"
                                    + (f"    Seleção {selected} px" if selected else ""))
        name = doc.state.name + ("  *" if self.dirty else "")
        self.setWindowTitle(name + " — Pixel Art Intelligence Studio")
        self.project_title.setText(name)
        self.project_size.setText(f"    {doc.width} × {doc.height} px")
        self.undo_button.setEnabled(bool(doc._undo))
        self.redo_button.setEnabled(bool(doc._redo))

    def update_hover(self, coordinate):
        self.status_cursor.setText(f"x {coordinate[0]:03d}   y {coordinate[1]:03d}" if coordinate else "x —   y —")

    def update_all(self):
        self.canvas.refresh()
        pixels = self.doc.composite()
        self.preview.refresh(pixels)
        self.palette.refresh(pixels, self.doc.state.palette)
        self.layers.refresh()
        self.timeline.refresh()
        if self.stack.currentIndex() == 5:
            self.work.refresh_animation()
        self.update_status()

    def set_doc(self, document, path=None, dirty=False):
        self.stop_play()
        self.doc, self.path, self.dirty = document, path, dirty
        self.service.document = document
        self.work.invalidate()
        self.work._clear_proposal()
        self.canvas.set_document(document)
        self.work.gen_width.setValue(document.width)
        self.work.gen_height.setValue(document.height)
        self.update_all()

    def choose_tool(self, kind):
        if not self.canvas.set_tool(kind):
            self.tool_buttons[self.canvas.tool].setChecked(True)
            return
        self.switch(0)
        self.tool_buttons[kind].setChecked(True)
        self.active_tool_label.setText(next(title for key, title, _ in TOOLS if key == kind))

    def set_color(self, color):
        self.palette.update_color(color)

    def toggle_grid(self, checked=None):
        new = not self.canvas.grid if checked is None else bool(checked)
        self.canvas.grid = new
        self.grid_button.setChecked(new)
        self.grid_action.setChecked(new)
        self.canvas.update()

    def toggle_coordinates(self, checked):
        self.canvas.coordinates = checked
        self.canvas.update()

    def toggle_diff(self, checked):
        mask = None
        if checked and self.work.original is not None and self.work.proposal is not None:
            if self.work.original.shape == self.work.proposal.shape == self.doc.shape:
                mask = np.any(self.work.original != self.work.proposal, axis=-1)
        self.canvas.proposal_diff = mask
        self.canvas.update()

    def _zoom_display(self, value):
        self.zoom_view.blockSignals(True)
        self.zoom_view.setValue(value)
        self.zoom_view.blockSignals(False)

    def change_background(self, name):
        self.canvas.background = name
        self.canvas.refresh()
        self.preview.refresh(self.doc.composite())

    def custom_background(self):
        from PySide6.QtWidgets import QColorDialog
        color = QColorDialog.getColor(parent=self, title="Fundo personalizado")
        if color.isValid():
            self.preview.background.addItem(color.name())
            self.preview.background.setCurrentText(color.name())
            self.work.compare_bg.addItem(color.name())

    def toggle_theme(self, checked):
        self._theme = "light" if checked else "dark"
        self.colors = LIGHT if checked else DARK
        self.canvas.colors = self.colors
        self.setStyleSheet(stylesheet(self.colors))
        self.canvas.update()

    def form(self, title, fields):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setMinimumWidth(358)
        layout = QFormLayout(dialog)
        for name, widget in fields:
            layout.addRow(name, widget)
        controls = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        controls.accepted.connect(dialog.accept)
        controls.rejected.connect(dialog.reject)
        layout.addRow(controls)
        return dialog.exec() == QDialog.DialogCode.Accepted

    def can_replace(self):
        if not self.dirty:
            return True
        result = QMessageBox.question(self, "Salvar alterações", "Salvar o projeto atual antes de continuar?",
                                      QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard |
                                      QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save)
        if result == QMessageBox.StandardButton.Save:
            return self.save()
        return result == QMessageBox.StandardButton.Discard

    def new(self):
        name = QLineEdit("Sem título")
        w, h = spin(1, 256, 32), spin(1, 256, 32)
        alpha = combo(("Gradual", "Binária"))
        if self.form("Novo sprite", (("Projeto", name), ("Largura", w), ("Altura", h), ("Transparência", alpha))) and self.can_replace():
            self.set_doc(Document(w.value(), h.value(), name.text().strip() or "Sem título",
                                  alpha_mode=("gradual", "binary")[alpha.currentIndex()]), dirty=True)
            self.switch(0)

    def project_folder(self):
        if self._project_folder is not None and self._project_folder.is_dir():
            return self._project_folder
        folder = self.workspace / "Projetos"
        try:
            folder.mkdir(exist_ok=True)
        except OSError:
            return self.workspace
        return folder

    def choose_project_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Escolher pasta de projetos", str(self.project_folder()))
        if folder:
            self._project_folder = Path(folder)
            if self.restore_settings:
                self.settings.setValue("projects/folder", folder)
            self.note("Pasta de projetos selecionada.")

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir projeto", str(self.project_folder()),
                                              "Projetos editáveis (*.pixelstudio)")
        if not path:
            return
        project = Path(path)
        if project.suffix.lower() != ".pixelstudio":
            self.note("Escolha um arquivo .pixelstudio ou use Arquivo → Importar imagem.")
            return
        doc = self.guard(imaging.load_project, project)
        if doc is not None and self.can_replace():
            self.set_doc(doc, project)
            self.switch(0)
            self.note(f"Projeto aberto · {len(doc.state.frames)} quadros.")

    def import_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importar imagem como sprite", str(self.workspace),
                                              "Imagens (*.png *.webp *.gif *.bmp *.jpg *.jpeg *.ico *.tif *.tiff *.tga)")
        if path:
            pixels = self.guard(imaging.load_pixels, path)
            if pixels is not None and self.can_replace():
                self.set_doc(Document(pixels.shape[1], pixels.shape[0], Path(path).stem, pixels))
                self.switch(0)

    def import_sheet(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importar spritesheet", "", "Imagens (*.png *.webp *.bmp)")
        if path:
            w, h = spin(1, 256, 32), spin(1, 256, 32)
            margin, spacing = spin(0, 256, 0), spin(0, 256, 0)
            count = spin(0, 128, 0)
            if self.form("Grade do spritesheet", (("Largura por frame", w), ("Altura por frame", h),
                                                 ("Margem", margin), ("Espaçamento", spacing), ("Frames (0 = todos)", count))):
                result = self.guard(imaging.import_sheet, path, w.value(), h.value(), margin.value(), spacing.value(), count.value() or None)
                if result is not None and self.can_replace():
                    self.set_doc(result, dirty=True)
                    self.switch(5)

    def import_animation(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Importar animação do estúdio, Forge ou PixelFX", "", "Manifestos (*.json)"
        )
        if path:
            self.run_job(lambda: animation_io.import_animation(path), self._show_imported_animation,
                         "Lendo quadros e metadados…")

    def _show_imported_animation(self, document):
        if self.can_replace():
            self.set_doc(document, dirty=True)
            self.switch(5)
            self.note(f"{len(document.state.frames)} quadros editáveis importados.")
            return True
        return False

    def show_reviewed_prompt_animation(self, result):
        document, review = result
        if self._show_imported_animation(document):
            self.work.show_pose_review(review)

    def open_demo(self):
        if self.can_replace():
            self.set_doc(self.demo())
            self.switch(0)

    def _save(self, path):
        try:
            imaging.save_project(self.doc, path)
        except (ValueError, TypeError, OSError) as error:
            self.note(str(error))
            return False
        self.path = Path(path)
        self.dirty = False
        self.update_status()
        self.note("Projeto salvo.")
        return True

    def save(self):
        return self._save(self.path) if self.path is not None else self.save_as()

    def save_as(self):
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", self.doc.state.name).strip(" .") or "Sem título"
        target = self.project_folder() / (name + ".pixelstudio")
        value, _ = QFileDialog.getSaveFileName(self, "Salvar projeto", str(target), "Projeto editável (*.pixelstudio)")
        return self._save(value if value.lower().endswith(".pixelstudio") else value + ".pixelstudio") if value else False

    def export(self):
        kinds = {"PNG (*.png)": "png", "Spritesheet PNG + JSON (*.png)": "sheet", "GIF animado (*.gif)": "gif",
                 "APNG (*.png)": "apng", "Ícone (*.ico)": "ico", "Matriz RGBA (*.json)": "json",
                 "Paleta JSON (*.json)": "palette", "Paleta GIMP (*.gpl)": "gpl", "Projeto editável (*.pixelstudio)": "pixelstudio"}
        path, choice = QFileDialog.getSaveFileName(self, "Exportar sprite", self.doc.state.name, ";;".join(kinds))
        if not path:
            return
        kind = kinds[choice]
        ext = choice.split("*.")[-1].rstrip(")")
        if not path.lower().endswith("." + ext):
            path += "." + ext
        scale, columns, group = 1, 8, False
        if kind in ("png", "ico"):
            opt = combo(("1", "2", "4", "8", "16", "32"))
            if not self.form("Escala de exportação", (("Ampliação inteira", opt),)):
                return
            scale = int(opt.currentText())
        if kind == "sheet":
            opt = spin(1, 128, 8)
            group_option = QCheckBox()
            if not self.form("Organização do spritesheet", (("Colunas", opt), ("Agrupar por ação/direção", group_option))):
                return
            columns, group = opt.value(), group_option.isChecked()
        result = self.guard(imaging.export, self.doc, path, kind, scale, columns, group)
        if result:
            if result["warnings"]:
                QMessageBox.information(self, "Formato de exportação", "\n".join(result["warnings"]))
            self.note("Exportado para " + str(path))

    def export_frames(self):
        dest = QFileDialog.getExistingDirectory(self, "Destino dos PNGs e do manifesto")
        if not dest:
            return
        entries = []
        try:
            for index, frame in enumerate(self.doc.state.frames):
                name = f"frame-{index:03d}.png"
                with imaging.atomic_file(Path(dest) / name) as temporary:
                    temporary.write_bytes(imaging.png_bytes(self.doc.composite(index)))
                entries.append({"file": name, "clip": frame.clip, "direction": frame.direction,
                                "duration": frame.duration, "anchors": frame.anchors})
            imaging.json_file(Path(dest) / "manifest.json", entries)
            self.note(f"{len(entries)} frames exportados.")
        except OSError as error:
            self.note(str(error))

    def clear_selection(self):
        self.canvas.selection = None
        self.canvas.update()
        self.update_status()

    def _selection(self):
        return self.canvas.selection if self.canvas.selection is not None else np.ones(self.doc.shape[:2], bool)

    def copy_pixels(self):
        if self.stack.currentIndex() == 0:
            pixels = self.doc.active.pixels.copy()
            self._clipboard = pixels, self._selection().copy()
            self.note("Seleção copiada.")

    def paste_pixels(self):
        if self.stack.currentIndex() != 0 or self._clipboard is None:
            return
        pixels, mask = self._clipboard
        if pixels.shape == self.doc.shape:
            self.edit(self.doc.replace, pixels, mask & self._selection(), "Colar pixels")
        else:
            self.note("O sprite de destino tem dimensões diferentes.")

    def transform(self, horizontal):
        result = self.edit(self.doc.transform, self._selection(), 0, 0, horizontal, not horizontal)
        if result and result["blocked"]:
            self.note("A transformação atingiria pixels protegidos.")

    def lock_dialog(self):
        scope = combo(("Seleção atual", "Sprite inteiro", *self.doc.current.regions.keys()))
        kind = combo(LOCKS)
        mode = combo(("Bloquear", "Desbloquear"))
        if self.form("Proteção de região", (("Área", scope), ("Restrição", kind), ("Operação", mode))):
            if scope.currentIndex() == 0:
                if self.canvas.selection is None:
                    self.note("Crie uma seleção ou escolha uma região nomeada.")
                    return
                region = self.canvas.selection
            elif scope.currentIndex() == 1:
                region = np.ones(self.doc.shape[:2], bool)
            else:
                region = self.doc.current.regions[scope.currentText()]
            self.edit(self.doc.set_lock, region, kind.currentText(), mode.currentIndex() == 0)
            self.note(f"{mode.currentText()}  ·  {int(region.sum())} px")

    def pick_region(self):
        regions = list(self.doc.current.regions)
        if not regions:
            self.note("Este frame não contém máscaras semânticas.")
            return
        name, ok = QInputDialog.getItem(self, "Selecionar região", "Máscara", regions, editable=False)
        if ok:
            self.canvas.selection = self.doc.current.regions[name].copy()
            self.canvas.update()
            self.update_status()

    def save_region(self):
        if self.canvas.selection is None:
            self.note("Selecione uma região no canvas.")
            return
        name, ok = QInputDialog.getText(self, "Máscara semântica", "Nome da região")
        if ok:
            self.edit(self.doc.set_region, name, self.canvas.selection)

    def create_checkpoint(self):
        name, ok = QInputDialog.getText(self, "Criar checkpoint", "Nome da versão")
        if ok and self.guard(self.doc.checkpoint, name):
            self.dirty = True
            self.update_status()
            self.note("Checkpoint criado.")

    def restore_checkpoint(self):
        names = list(self.doc.checkpoints)
        if not names:
            self.note("O projeto ainda não tem checkpoints.")
            return
        choice, ok = QInputDialog.getItem(self, "Restaurar checkpoint", "Versão", names, editable=False)
        if ok:
            self.edit(self.doc.restore, choice)
            self.clear_selection()

    def replace_color(self):
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QColorDialog
        initial = self.canvas.color
        opt = QColorDialog.ColorDialogOption.ShowAlphaChannel
        old = QColorDialog.getColor(QColor(*initial), self, "Cor que será substituída", opt)
        if old.isValid():
            new = QColorDialog.getColor(old, self, "Nova cor", opt)
            if new.isValid():
                self.edit(self.doc.replace_color, old.getRgb(), new.getRgb(), self.canvas.selection)

    def quantize(self):
        count, method = spin(1, 256, 12), combo(("perceptual", "median", "octree", "kmeans"))
        protect = QCheckBox("Preservar a cor ativa")
        if self.form("Quantização de paleta", (("Quantidade", count), ("Método", method), ("Reflexos", protect))):
            current = self.doc.active.pixels
            proposed = self.guard(palette.quantize, current, count.value(), method.currentText(),
                                  (self.canvas.color,) if protect.isChecked() else (), self.canvas.selection)
            if proposed is not None:
                self.work.set_comparison(current, proposed, "Quantizar paleta")

    def edit_palette(self):
        colors = self.doc.state.palette or [tuple(p["rgba"]) for p in palette.palette_info(self.doc.composite(), 64)]
        entry = QPlainTextEdit("\n".join("#" + "".join(f"{v:02X}" for v in color) for color in colors))
        entry.setPlaceholderText("#RRGGBBAA por linha")
        lock = QCheckBox()
        lock.setChecked(self.doc.state.palette_locked)
        if self.form("Paleta personalizada", (("Cores", entry), ("Restringir novas cores", lock))):
            try:
                values = [line.strip().lstrip("#") for line in entry.toPlainText().splitlines() if line.strip()]
                if any(len(code) not in (6, 8) for code in values):
                    raise ValueError("Use #RRGGBB ou #RRGGBBAA por linha")
                colors = [tuple(bytes.fromhex(code if len(code) == 8 else code + "ff")) for code in values]
                self.edit(self.doc.set_palette, colors, lock.isChecked())
            except ValueError as error:
                self.note(str(error))

    def add_layer(self):
        name, ok = QInputDialog.getText(self, "Criar camada", "Nome da camada", text="Camada")
        if ok:
            self.edit(self.doc.add_layer, name)

    def layer_options(self):
        layer = self.doc.active
        name, opacity = QLineEdit(layer.name), spin(0, 255, layer.opacity)
        locked = QCheckBox()
        locked.setChecked(layer.locked)
        mask = combo(("Manter", "Aplicar seleção como máscara", "Remover"))
        if self.form("Propriedades da camada", (("Nome", name), ("Opacidade", opacity), ("Bloqueio", locked), ("Máscara", mask))):
            settings = {"name": name.text(), "opacity": opacity.value(), "locked": locked.isChecked()}
            if mask.currentIndex() == 1:
                if self.canvas.selection is None:
                    self.note("Crie uma seleção primeiro.")
                    return
                settings["mask"] = self.canvas.selection.copy()
            elif mask.currentIndex() == 2:
                settings["mask"] = None
            self.edit(lambda: self.doc.layer_settings(**settings))

    def frame_options(self):
        frame = self.doc.current
        duration = spin(10, 60000, frame.duration, " ms")
        clip = combo(("Idle", "Caminhada", "Ataque", "Magia", "Efeito", "Morte"), frame.clip)
        clip.setEditable(True)
        clip.setCurrentText(frame.clip)
        direction = combo(("N", "NE", "L", "SE", "S", "SO", "O", "NO"), frame.direction)
        anchors = QPlainTextEdit(json.dumps(frame.anchors, ensure_ascii=False, indent=2))
        if self.form("Propriedades do frame", (("Duração", duration), ("Animação", clip), ("Direção", direction),
                                               ("Âncoras {nome: [x,y]}", anchors))):
            values = self.guard(json.loads, anchors.toPlainText())
            if isinstance(values, dict):
                self.edit(self.doc.frame_settings, duration.value(), clip.currentText(), direction.currentText(), values)
            else:
                self.note("Informe um objeto JSON de âncoras.")

    def generate_animation(self):
        clip = combo(motion.CLIPS, self.doc.current.clip)
        direction = combo(motion.DIRECTIONS, self.doc.current.direction)
        count, duration = spin(2, 24, 6), spin(10, 60000, 100, " ms")
        scope = QCheckBox()
        if self.form("Sequência procedural", (("Ação", clip), ("Direção", direction), ("Frames", count),
                                              ("Duração por frame", duration), ("Somente a seleção", scope))):
            mask = self.canvas.selection if scope.isChecked() else None
            if scope.isChecked() and mask is None:
                self.note("Selecione a região animada no editor.")
                return
            frames = self.edit(motion.append_sequence, self.doc, clip.currentText(), direction.currentText(),
                               count.value(), duration.value(), mask)
            if frames:
                self.note(f"{len(frames)} poses nativas inseridas na sequência.")

    def generate_rig(self):
        self.stop_play()
        action = combo(rig.SLOTS, self.doc.current.clip)
        count, duration = spin(4, 16, 6), spin(10, 60000, 100, " ms")
        if not self.form("Poses articuladas", (("Ação", action), ("Quadros", count), ("Duração por quadro", duration))):
            return
        name = action.currentText()
        if len(self.doc.current.layers) < len(rig.SLOTS[name]):
            self.note("Separe as partes móveis em camadas antes de gerar as poses.")
            return
        choices = {slot: combo([f"{i+1} · {layer.name}" for i, layer in enumerate(self.doc.current.layers)])
                   for slot in rig.SLOTS[name]}
        for fallback, (slot, widget) in enumerate(choices.items()):
            index = next((i for i, layer in enumerate(self.doc.current.layers)
                          if layer.name.casefold() == slot), fallback)
            widget.setCurrentIndex(index)
        hint = label("Defina âncoras com os nomes das partes nas propriedades do quadro para controlar os pivôs.")
        hint.setWordWrap(True)
        if self.form("Camadas móveis", (*choices.items(), ("", hint))):
            parts = {slot: widget.currentIndex() for slot, widget in choices.items()}
            result = self.edit(self.service.generate_rig_animation, name, parts, count.value(), duration.value())
            if result:
                self.note(f"{len(result['frames'])} poses articuladas e editáveis.")

    def generate_motion_with_artist(self):
        if self.artist is None:
            self.configure_artist()
            if self.artist is None:
                return
        self.stop_play()
        doc = self.doc
        if not all(32 <= side <= 256 for side in (doc.width, doc.height)):
            self.note("Para gerar poses com IA, use de 32 a 256 pixels por eixo.")
            return
        pixels = doc.composite()
        if not pixels[..., 3].any():
            self.note("Escolha um quadro com o personagem aprovado.")
            return
        action, count = combo(ACTIONS), combo(("4", "6", "8", "10", "12", "16"), "6")
        direction = QLineEdit()
        direction.setMaxLength(1200)
        direction.setPlaceholderText("Ex.: passos curtos e capa firme")
        hint = label("Envia o quadro ativo e a descrição ao Retro Diffusion. A geração usa créditos.")
        hint.setWordWrap(True)
        if not self.form("Gerar poses com IA", (("", hint), ("Ação", action), ("Quadros", count), ("Movimento", direction))):
            return
        provider, name, total = self.artist, action.currentText(), int(count.currentText())
        revision, start = doc.revision, doc.state.frame
        current_colors = doc.state.palette[:256] or [row["rgba"] for row in palette.palette_info(pixels, 16)]
        fixed = tuple(dict.fromkeys((*color[:3], 255) for color in current_colors))
        instruction = ("Preserve rosto, roupa, cores, proporções e orientação do personagem de referência. "
                       + direction.text().strip())

        def calculate():
            return [(art_direction.prepare(frame, doc.width, doc.height, len(fixed), fixed), duration)
                    for frame, duration in provider.animate(pixels, name, total, instruction)]

        def show(frames):
            if self._pose_source_changed(doc, revision, start):
                return
            choice = combo([f"Quadro {i+1} · {ms} ms" for i, (_, ms) in enumerate(frames)])
            before, after, enlarged = label(), label(), label()
            before.setPixmap(thumbnail(pixels, 1))

            def preview(index):
                frame = frames[index][0]
                after.setPixmap(thumbnail(frame, 1))
                scale = next(n for n in (8, 4, 2, 1) if max(frame.shape[:2])*n <= 256)
                enlarged.setPixmap(thumbnail(frame, scale))

            choice.currentIndexChanged.connect(preview)
            preview(0)
            if self.form("Revisar e inserir poses", (("Base 1:1", before), ("Pose", choice),
                         ("Quadro 1:1", after), ("Ampliação", enlarged))):
                if not self._pose_source_changed(doc, revision, start):
                    indices = self.edit(art_direction.append_poses, doc, frames, name)
                    if indices:
                        self.note(f"{len(indices)} poses inseridas. Use Espaço para reproduzir.")

        self.run_job(calculate, show, "Aguardando as poses do gerador…")

    def _pose_source_changed(self, document, revision, frame):
        changed = self.doc is not document or (self.doc.revision, self.doc.state.frame) != (revision, frame)
        if changed:
            self.note("O quadro de referência mudou. Escolha o quadro e gere novamente.")
        return changed

    def normalize_animation(self):
        align = combo(("Manter posições", "Só contatos marcados (vertical)", "Todos os quadros (horizontal e vertical)"))
        align.setCurrentIndex(1 if "apoio" in self.doc.current.anchors else 0)
        colors = spin(0, 256, 0)
        if self.form("Ajustar consistência do clipe", (
                ("Alinhar ao quadro atual", align), ("Cores do quadro ativo (0 = manter)", colors))):
            self.stop_play()
            info = self.edit(self.service.normalize_animation, align.currentIndex() != 0, colors.value() or None,
                             align.currentIndex() == 1)
            if info is not None:
                moved = sum(bool(change["dx"] or change["dy"]) for change in info["shifts"])
                self.note(f"{moved} quadros movidos · {info['recolored']} pixels recoloridos.")

    def add_animation_effect(self):
        effect = combo(effects.KINDS)
        radius = spin(2, 64, 6, " px")
        clip = QCheckBox("Animar em toda a ação e direção atuais")
        automatic = QCheckBox("Usar âncora do quadro ou centro")
        automatic.setChecked(True)
        x = spin(0, self.doc.width - 1, self.doc.width // 2)
        y = spin(0, self.doc.height - 1, self.doc.height // 2)
        for field in (x, y):
            field.setEnabled(False)
            automatic.toggled.connect(field.setDisabled)
        if self.form("Adicionar camada de efeito", (("Efeito", effect), ("Raio", radius), ("Clipe", clip),
                                                    ("Posição automática", automatic), ("X", x), ("Y", y))):
            self.stop_play()
            position = None if automatic.isChecked() else [x.value(), y.value()]
            info = self.edit(self.service.add_animation_effect, effect.currentText(),
                             radius.value(), position, clip.isChecked())
            if info is not None:
                self.note(f"Efeito em camada separada · {len(info['frames'])} quadro(s).")

    def select_frame(self, index):
        self.doc.select(index)
        self.canvas.selection = self.canvas.proposal_diff = None
        self.work.invalidate()
        self.update_all()

    def change_frame(self, step):
        self.select_frame((self.doc.state.frame + step) % len(self.doc.state.frames))

    def toggle_onion(self, checked):
        self.canvas.onion = checked
        self.canvas.refresh()

    def set_playback_scope(self, scope):
        if scope == self.playback_scope:
            return
        self.playback_scope = scope
        self.playback_scope_changed.emit(scope)
        if self.playing:
            self.start_play()

    def toggle_play(self):
        if self.playing:
            self.stop_play()
        else:
            self.start_play()

    def start_play(self):
        frame = self.doc.current
        self.play_group = None if self.playback_scope == "all" else (frame.clip, frame.direction)
        count = len(self.playback_indices())
        if count < 2:
            self.stop_play()
            self.note("São necessários pelo menos dois quadros para reproduzir a seleção.")
            return
        self.playing = True
        self.play_timer.start(frame.duration)
        self.playback_changed.emit(True)
        target = f"os {count} quadros" if self.play_group is None else " · ".join(self.play_group)
        self.note("Reproduzindo " + target)

    def stop_play(self):
        if self.playing:
            self.playing = False
            self.play_timer.stop()
            self.playback_changed.emit(False)
            self.note("Reprodução pausada.")

    def playback_indices(self):
        frames = self.doc.state.frames
        if self.play_group is None:
            return range(len(frames))
        return [i for i, frame in enumerate(frames) if (frame.clip, frame.direction) == self.play_group]

    def play_next(self):
        if not self.playing:
            return
        indices = self.playback_indices()
        if len(indices) < 2:
            self.stop_play()
            return
        index = self.doc.state.frame
        target = indices[(indices.index(index) + 1) % len(indices)] if index in indices else indices[0]
        self.select_frame(target)
        self.play_timer.start(self.doc.current.duration)

    def configure_vision(self):
        previous = self.service.vision
        endpoint = QLineEdit(previous.endpoint if isinstance(previous, CompatibleVision) else "")
        endpoint.setPlaceholderText("http://127.0.0.1:11434/v1/chat/completions")
        model = QLineEdit(previous.model if isinstance(previous, CompatibleVision) else "")
        if self.form("Adaptador multimodal", (("Endpoint completo", endpoint), ("Modelo", model),
                                              ("Variável de chave", label("PIXELSTUDIO_API_KEY", "Code")))):
            instance = self.guard(CompatibleVision, endpoint.text().strip(), model.text().strip())
            if instance is not None:
                self.service.vision = instance
                self.ai_state.setText("Modelo: " + instance.model)
                self.note("Adaptador configurado. Revisões usam o endpoint informado.")

    def configure_artist(self):
        token = QLineEdit()
        token.setEchoMode(QLineEdit.EchoMode.Password)
        token.setPlaceholderText("Chave da API do Retro Diffusion")
        style = combo(("RD Core", "RD Pro"), "RD Pro" if self.artist and self.artist.style == "rd_pro__default" else "RD Core")
        hint = label("A chave fica nesta sessão. A configuração sozinha não envia imagens nem usa créditos.")
        hint.setWordWrap(True)
        if self.form("Gerador especializado", (("", hint), ("Modelo", style), ("Chave", token))):
            key = token.text().strip() or (self.artist.token if self.artist else os.getenv("PIXELSTUDIO_RD_API_KEY", ""))
            instance = self.guard(RetroDiffusion, key, ("rd_core__default", "rd_pro__default")[style.currentIndex()])
            if instance is not None:
                self.artist = instance
                self.note("Gerador preparado para esta sessão.")

    def ask_vision(self):
        vision = self.service.vision
        if vision is None:
            self.configure_vision()
            vision = self.service.vision
            if vision is None:
                return
        prompt = self.ai_instruction.toPlainText().strip()
        if not prompt:
            self.note("Escreva uma instrução para o modelo.")
            return
        if self.ai_scope.isChecked() and self.canvas.selection is None:
            self.note("Selecione a região primeiro.")
            return
        region = self._selection().copy() if self.ai_scope.isChecked() else None
        frame, layer, revision, doc = self.doc.state.frame, self.doc.state.layer, self.doc.revision, self.doc
        active = doc.active.pixels.copy()
        visual = doc.composite()
        context = {"scope": None if region is None else Document._coordinates(region),
                   "locks": self.service.get_locked_regions(), "regions": list(doc.current.regions),
                   "palette": doc.state.palette}
        def review():
            return vision.review(prompt, visual, {**context, "analysis": analysis.analyze(visual)})
        def show(reviewed):
            self.ai_output.appendPlainText(prompt + "\n\n" + reviewed["summary"] + "\n" +
                                           "\n".join(map(str, reviewed.get("notes", []))) + "\n")
            if (doc is not self.doc or (frame, layer, revision) != (doc.state.frame, doc.state.layer, doc.revision)):
                self.note("O documento mudou enquanto o modelo analisava a imagem.")
                return
            proposal = art_direction.review_patch(doc, reviewed.get("patch", []), region)
            if proposal["changed"]:
                self.work.set_comparison(active, proposal["rgba"], "Proposta multimodal")
                self.note(f"{len(proposal['changed'])} pixels sugeridos · {len(proposal['blocked'])} bloqueados "
                          f"· {proposal['invalid']} inválidos.")
            else:
                self.note("Revisão recebida sem alterações aplicáveis.")
        self.run_job(review, show, "Aguardando revisão multimodal…")

    def refine_grid(self):
        path = os.getenv("PIXELSTUDIO_GRID_MODEL") or os.getenv("PIXELSTUDIO_ONNX_MODEL")
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Modelo de grade em resolução nativa", "",
                                                   "Modelos de grade (*.onnx *.json)")
        if not path:
            return
        doc, revision, frame, layer = self.doc, self.doc.revision, self.doc.state.frame, self.doc.state.layer
        active = doc.active.pixels.copy()
        region = None if self.canvas.selection is None else self.canvas.selection.copy()
        def show(data):
            if doc is not self.doc or (revision, frame, layer) != (doc.revision, doc.state.frame, doc.state.layer):
                self.note("O documento mudou durante a inferência.")
                return
            proposed, allowed, _ = doc.permitted(data, region)
            candidate = active.copy()
            candidate[allowed] = proposed[allowed]
            self.work.set_comparison(active, candidate, "Proposta de modelo nativo")
        self.run_job(lambda: load_grid_model(path).generate(active), show, "Executando modelo de grade…")

    def record_preference(self):
        choices = ("palette", "silhouette", "low_contrast", "too_detailed", "incompatible", "shading")
        names = ("Paleta aprovada", "Silhueta aprovada", "Falta contraste", "Excesso de detalhes", "Incompatível", "Sombreamento inadequado")
        item, ok = QInputDialog.getItem(self, "Preferência visual", "Avaliação", names, editable=False)
        if ok:
            text, saved = QInputDialog.getText(self, "Preferência visual", "Observação")
            if saved:
                self.guard(self.db.record_preference, self.preference_profile.text(), choices[names.index(item)], None, None,
                           {"document": self.doc.metadata()}, text)
                self.note("Preferência visual registrada.")

    def save_session(self):
        name, ok = QInputDialog.getText(self, "Salvar sessão", "Título", text=self.doc.state.name)
        if ok and name.strip():
            identifier = uuid4().hex
            path = "sessions/" + identifier + ".pixelstudio"
            (self.workspace / "sessions").mkdir(exist_ok=True)
            payload = {"instruction": self.ai_instruction.toPlainText(), "output": self.ai_output.toPlainText(),
                       "profile": self.preference_profile.text(), "request": self.work.prompt.text(),
                       "experiment_id": self.work.experiment_id, "selection": None if self.canvas.selection is None
                       else self.canvas.selection.tolist()}
            if self.guard(self.service.save_work_session, name, payload, identifier, path):
                self.note("Sessão salva com projeto, restrições e instruções.")

    def load_session(self):
        sessions = self.db.sessions()
        if not sessions:
            self.note("Nenhuma sessão salva.")
            return
        entries = [f"{s['title']}  ·  {s['id'][:8]}" for s in sessions]
        choice, ok = QInputDialog.getItem(self, "Retomar sessão", "Sessão", entries, editable=False)
        if ok and self.can_replace():
            data = self.guard(self.service.resume_work_session, sessions[entries.index(choice)]["id"])
            if data:
                state = data["state"]
                self.set_doc(self.service.document, dirty=False)
                self.ai_instruction.setPlainText(state.get("instruction", ""))
                self.ai_output.setPlainText(state.get("output", ""))
                self.preference_profile.setText(state.get("profile", "local"))
                self.work.prompt.setText(state.get("request", ""))
                selection = state.get("selection")
                if selection is not None:
                    self.canvas.selection = np.array(selection, bool)
                    self.canvas.update()
                    self.update_status()
                if state.get("experiment_id"):
                    previous = self.guard(self.db.experiment, state["experiment_id"])
                    if previous:
                        self.work.load_experiment(previous)
                self.note("Sessão retomada.")

    def closeEvent(self, event):
        if self.job is not None:
            self.note("Aguarde a operação em andamento antes de fechar.")
            event.ignore()
            return
        if not self.can_replace():
            event.ignore()
            return
        self.stop_play()
        self.experiment_timer.stop()
        self.close_live_api()
        if self.mcp_host is not None:
            self.mcp_host.close()
            self.mcp_host = None
        self.service.close()
        if self.restore_settings:
            self.settings.setValue("geometry", self.saveGeometry())
            self.settings.setValue("panels", self._prompt_docks if self._prompt_docks is not None else self.saveState())
            self.settings.setValue("theme", self._theme)
            self.settings.setValue("mcp/follow", self.mcp_follow.isChecked())
        event.accept()


def start(workspace=None):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationDisplayName("Pixel Art Intelligence Studio")
    app.setStyle("Fusion")
    window = Studio(workspace)
    from .mcp_host import WindowAlreadyOpen, WindowMcp
    try:
        window.mcp_host = WindowMcp(window)
    except WindowAlreadyOpen:
        window.close()
        return 0
    except (OSError, ValueError) as error:
        window.mcp_status.setText("Conexão MCP indisponível")
        window.mcp_status.setToolTip(str(error))
    window.show()
    return app.exec()
