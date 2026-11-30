"""Controles reutilizados nos painéis do estúdio."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter
from PySide6.QtWidgets import (
    QColorDialog, QComboBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPushButton, QScrollArea, QSpinBox, QTabWidget,
    QToolButton, QVBoxLayout, QWidget,
)
import numpy as np

from .canvas import qimage, thumbnail
from .theme import icon
from ..imaging import BACKGROUNDS, preview
from ..palette import palette_info


def label(text="", kind=""):
    view = QLabel(text)
    view.setTextFormat(Qt.TextFormat.PlainText)
    if kind:
        view.setObjectName(kind)
    return view


def button(text, callback, primary=False, glyph=None):
    widget = QPushButton(text)
    if glyph:
        widget.setIcon(icon(glyph))
    if primary:
        widget.setObjectName("Primary")
    widget.clicked.connect(callback)
    return widget


def tool_button(glyph, name, callback, checkable=False):
    widget = QToolButton()
    widget.setAccessibleName(name)
    widget.setToolTip(name)
    widget.setIcon(icon(glyph))
    widget.setIconSize(QSize(19, 19))
    widget.setCheckable(checkable)
    widget.clicked.connect(callback)
    return widget


def horizontal(*widgets):
    layout = QHBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(5)
    for widget in widgets:
        layout.addWidget(widget)
    return layout


def combo(values, selected=None):
    view = QComboBox()
    view.addItems(list(values))
    if selected is not None:
        view.setCurrentText(selected)
    return view


def playback_scope_picker(studio):
    view = QComboBox()
    view.addItem("Clipe atual", "clip")
    view.addItem("Todos os quadros", "all")
    view.setCurrentIndex(view.findData(studio.playback_scope))
    view.setAccessibleName("Quadros a reproduzir")
    view.setToolTip("Reproduzir o clipe atual ou a linha do tempo inteira.")
    view.currentIndexChanged.connect(lambda: studio.set_playback_scope(view.currentData()))
    studio.playback_scope_changed.connect(lambda scope: view.setCurrentIndex(view.findData(scope)))
    return view


def spin(minimum, maximum, value, suffix=""):
    view = QSpinBox()
    view.setRange(minimum, maximum)
    view.setValue(value)
    view.setSuffix(suffix)
    return view


def page(title=None):
    pane = QWidget()
    layout = QVBoxLayout(pane)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(10)
    if title:
        layout.addWidget(label(title, "PageTitle"))
    return pane, layout


class ExactPreview(QWidget):
    def __init__(self, scale):
        super().__init__()
        self.scale = scale
        self.image = None

    def refresh(self, image):
        self.image = image
        self.setFixedSize(image.size() * self.scale)
        self.update()

    def paintEvent(self, _event):
        if self.image is not None:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            painter.drawImage(self.rect(), self.image)


class Preview(QWidget):
    background_changed = Signal(str)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 9, 10, 8)
        layout.setSpacing(8)
        top = horizontal(label("Fundo", "Muted"))
        top.addStretch()
        self.background = combo(BACKGROUNDS, "xadrez")
        self.background.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.background.currentTextChanged.connect(self.background_changed)
        top.addWidget(self.background)
        layout.addLayout(top)
        self.images = {}
        low = self._previews((1, 2, 4), 131)
        layout.addWidget(low)
        self.more = self._previews((8, 16, 32), 98)
        self.more.setVisible(False)
        self.more_button = QToolButton()
        self.more_button.setText("Ampliações")
        self.more_button.setCheckable(True)
        self.more_button.toggled.connect(self.more.setVisible)
        layout.addWidget(self.more_button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.more)
        self.pixels = None
        self.more_button.toggled.connect(lambda visible: self.refresh(self.pixels) if visible and self.pixels is not None else None)

    def _previews(self, scales, height):
        group = QWidget()
        row = QHBoxLayout(group)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for scale in scales:
            panel = QWidget()
            block = QVBoxLayout(panel)
            block.setContentsMargins(0, 0, 0, 0)
            block.setSpacing(4)
            tag = label("1:1  Nativo" if scale == 1 else f"{scale}×", "Muted")
            tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
            scroll = QScrollArea()
            scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
            scroll.setFixedHeight(height)
            scroll.setMinimumWidth(48)
            scroll.setStyleSheet("QScrollArea { background: #242435; border: 1px solid #353449; border-radius: 3px; }")
            view = ExactPreview(scale)
            scroll.setWidget(view)
            block.addWidget(tag)
            block.addWidget(scroll)
            row.addWidget(panel, 2 if scale == 4 else 1)
            self.images[scale] = (scroll, view)
        return group

    def refresh(self, pixels):
        self.pixels = pixels
        image = qimage(np.array(preview(pixels, 1, self.background.currentText())))
        scales = (1, 2, 4, 8, 16, 32) if self.more_button.isChecked() else (1, 2, 4)
        for scale in scales:
            scroll, view = self.images[scale]
            first = view.image is None or view.image.size() != image.size()
            view.refresh(image)
            if first:
                for bar in (scroll.horizontalScrollBar(), scroll.verticalScrollBar()):
                    bar.setValue(bar.maximum() // 2)


class PalettePanel(QWidget):
    color_changed = Signal(object)

    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.color = studio.canvas.color
        self._shown = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 9, 10, 8)
        outer.setSpacing(7)
        self.swatches = QGridLayout()
        self.swatches.setContentsMargins(0, 0, 0, 0)
        self.swatches.setSpacing(4)
        outer.addLayout(self.swatches)
        self.edit = button("Cor ativa", self.choose_color)
        self.rgba = label("", "Code")
        row = horizontal(self.edit, self.rgba)
        row.addStretch()
        outer.addLayout(row)
        self.update_color(self.color)

    def update_color(self, color):
        self.color = tuple(int(v) for v in color)
        self.rgba.setText("#" + "".join(f"{v:02X}" for v in self.color))
        self.edit.setStyleSheet("border-left: 7px solid " + QColor(*self.color).name() + ";")
        self.color_changed.emit(self.color)

    def choose_color(self):
        value = QColorDialog.getColor(QColor(*self.color), self, "Cor RGBA",
                                      QColorDialog.ColorDialogOption.ShowAlphaChannel)
        if value.isValid():
            self.update_color(value.getRgb())

    def refresh(self, pixels, colors):
        shown = tuple(dict.fromkeys(tuple(c) for c in (colors or [row["rgba"] for row in palette_info(pixels, 23)])))
        if not shown:
            shown = ((27, 24, 45, 255), (57, 46, 89, 255), (89, 90, 159, 255),
                     (114, 203, 217, 255), (213, 252, 241, 255), (252, 184, 92, 255))
        shown = shown[:31] + ((0, 0, 0, 0),)
        if shown == self._shown:
            return
        self._shown = shown
        while self.swatches.count():
            self.swatches.takeAt(0).widget().deleteLater()
        for i, color in enumerate(shown):
            b = QToolButton()
            b.setFixedSize(25, 23)
            if color[-1]:
                b.setStyleSheet(f"background: {QColor(*color).name()}; border: 1px solid #56526a; border-radius: 3px;")
            else:
                b.setText("∕")
            name = "#" + "".join(f"{v:02X}" for v in color)
            b.setToolTip(name)
            b.setAccessibleName(name)
            b.clicked.connect(lambda checked=False, value=color: self.update_color(value))
            self.swatches.addWidget(b, i // 8, i % 8)
        self.swatches.setColumnStretch(8, 1)


class LayerPanel(QWidget):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 8, 9, 8)
        layout.setSpacing(5)
        self.list = QListWidget()
        self.list.setMinimumHeight(72)
        self.list.currentRowChanged.connect(self._select)
        self.list.itemChanged.connect(self._visibility)
        layout.addWidget(self.list, 1)
        actions = horizontal(
            tool_button("plus", "Adicionar camada", studio.add_layer),
            tool_button("minus", "Excluir camada", lambda: studio.edit(studio.doc.remove_layer)),
            button("↑", lambda: studio.edit(studio.doc.reorder_layer, 1)),
            button("↓", lambda: studio.edit(studio.doc.reorder_layer, -1)),
            button("Opções", studio.layer_options))
        actions.addStretch()
        layout.addLayout(actions)

    def refresh(self):
        view = self.list
        view.blockSignals(True)
        view.clear()
        doc = self.studio.doc
        for i, layer in reversed(list(enumerate(doc.current.layers))):
            item = QListWidgetItem(layer.name + (" [máscara]" if layer.mask is not None else ""))
            item.setData(Qt.ItemDataRole.UserRole, i)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if layer.visible else Qt.CheckState.Unchecked)
            if layer.locked:
                item.setIcon(icon("lock"))
            view.addItem(item)
        view.setCurrentRow(len(doc.current.layers) - 1 - doc.state.layer)
        view.blockSignals(False)

    def _select(self, index):
        if index >= 0:
            self.studio.doc.select(layer=self.list.item(index).data(Qt.ItemDataRole.UserRole))
            self.studio.update_status()

    def _visibility(self, item):
        doc = self.studio.doc
        target = item.data(Qt.ItemDataRole.UserRole)
        visible = item.checkState() == Qt.CheckState.Checked
        self.studio.edit(self._set_visible, doc, target, visible)

    @staticmethod
    def _set_visible(document, layer, visible):
        with document.change("Visibilidade da camada"):
            before = document.state.layer
            document.select(layer=layer)
            document.layer_settings(visible=visible)
            document.select(layer=before)


class Timeline(QWidget):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self._stamp = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 6)
        layout.setSpacing(4)
        self.tabs = QTabWidget()
        self.frames = QListWidget()
        self.frames.setFlow(QListWidget.Flow.LeftToRight)
        self.frames.setWrapping(False)
        self.frames.setViewMode(QListWidget.ViewMode.IconMode)
        self.frames.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.frames.setMovement(QListWidget.Movement.Static)
        self.frames.setIconSize(QSize(34, 34))
        self.frames.setSpacing(4)
        self.frames.setHorizontalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.frames.currentRowChanged.connect(self._select)
        self.history = QListWidget()
        self.tabs.addTab(self.frames, "Frames")
        self.tabs.addTab(self.history, "Histórico")
        self.play_button = tool_button("play", "Reproduzir (Espaço)", studio.toggle_play)
        studio.playback_changed.connect(self.show_playback_state)
        self.playback_scope = playback_scope_picker(studio)
        self.controls = horizontal(self.play_button, self.playback_scope,
                                   tool_button("plus", "Novo frame", lambda: studio.edit(studio.doc.add_frame, False)),
                                   button("Duplicar", lambda: studio.edit(studio.doc.add_frame, True)),
                                   tool_button("minus", "Excluir frame", lambda: studio.edit(studio.doc.remove_frame)),
                                   button("Propriedades", studio.frame_options))
        self.controls.addStretch()
        self.onion = button("Onion skin", studio.toggle_onion)
        self.onion.setCheckable(True)
        self.controls.addWidget(self.onion)
        layout.addLayout(self.controls)
        layout.addWidget(self.tabs, 1)

    def show_playback_state(self, playing):
        name = "Pausar (Espaço)" if playing else "Reproduzir (Espaço)"
        self.play_button.setIcon(icon("pause" if playing else "play"))
        self.play_button.setToolTip(name)
        self.play_button.setAccessibleName(name)

    def _select(self, index):
        if index >= 0:
            self.studio.select_frame(index)

    def refresh(self):
        self.frames.blockSignals(True)
        doc = self.studio.doc
        stamp = doc, doc.revision
        if self._stamp != stamp:
            self._stamp = stamp
            self.frames.clear()
            for i, frame in enumerate(doc.state.frames):
                pixels = doc.composite(i)
                pix = thumbnail(pixels, 1 if max(pixels.shape[:2]) > 17 else 2)
                item = QListWidgetItem(QIcon(pix), f"{i+1:02d}   {frame.duration} ms")
                item.setToolTip(f"{frame.clip} · {frame.direction}")
                item.setSizeHint(QSize(95, 66))
                self.frames.addItem(item)
            self.history.clear()
            self.history.addItems(list(reversed(doc.history)) or ["Nenhuma edição nesta sessão"])
        self.frames.setCurrentRow(doc.state.frame)
        self.frames.blockSignals(False)
