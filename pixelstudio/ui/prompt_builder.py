"""Controles e prévia das folhas de um pedido de sprites."""
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QApplication, QAbstractSpinBox, QComboBox, QFileDialog, QFrame, QGridLayout, QLineEdit, QPlainTextEdit,
    QPushButton, QScrollArea, QSizePolicy, QSplitter, QVBoxLayout, QWidget,
)

from .widgets import button, horizontal, label, spin
from .. import animation_io, prompt_composer as composer
from ..document import MAX_FRAMES


def section(title, action=None):
    card = QFrame()
    card.setObjectName("PromptCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(15, 11, 15, 11)
    layout.setSpacing(7)
    row = horizontal(label(title, "PromptSection"))
    row.addStretch()
    if action is not None:
        row.addWidget(action)
    layout.addLayout(row)
    return card, layout


def toggle(title, callback):
    control = QPushButton(title)
    control.setCheckable(True)
    control.setProperty("promptChip", True)
    control.toggled.connect(callback)
    return control


def field(title, control):
    widget = QWidget()
    widget.setObjectName("PromptField")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(5)
    text = label(title, "Muted")
    text.setBuddy(control)
    control.setAccessibleName(title)
    layout.addWidget(text)
    layout.addWidget(control)
    return widget


class PromptBuilder(QWidget):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.template = None
        self.draft = None
        self._loading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self._controls())
        split.addWidget(self._output())
        split.setSizes([560, 440])
        layout.addWidget(split)
        self.reset()

    def reset(self):
        self.load_options({**composer.DEFAULTS, "subject": ""})

    def _controls(self):
        scroll = QScrollArea()
        controls = QWidget()
        layout = QVBoxLayout(controls)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(12)

        effects_link = button("Pouso e efeitos ↓", lambda: scroll.ensureWidgetVisible(self.effects_card))
        card, fields = section("Personagem e entrega", effects_link)
        self.subject = QLineEdit()
        self.subject.setMaxLength(240)
        self.subject.setPlaceholderText("Ex.: espadachim com elmo de leão-marinho")
        self.subject.textChanged.connect(self.refresh)
        fields.addWidget(field("O que você quer desenhar?", self.subject))
        self.width = spin(1, 256, 96, " px")
        self.height = spin(1, 256, 96, " px")
        self.colors = spin(2, 64, 24)
        self.sheets = spin(1, composer.MAX_SHEETS, 1)
        row = horizontal()
        row.setSpacing(9)
        for title, control in (("Largura", self.width), ("Altura", self.height),
                               ("Máx. de cores", self.colors), ("Folhas", self.sheets)):
            control.valueChanged.connect(self.refresh)
            control.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)
            row.addWidget(field(title, control), 1)
        fields.addLayout(row)
        self.template_text = label("", "Muted")
        self.template_text.setWordWrap(True)
        self.remove_template = button("Remover guia", lambda: self.set_template(None))
        fields.addLayout(horizontal(self.template_text, self.remove_template))
        layout.addWidget(card)

        card, fields = section("Movimentos e direções")
        self.batch_count = spin(2, composer.MAX_CELLS, 10)
        self.batch_count.setAccessibleName("Quadros por direção para as ações selecionadas")
        self.batch_count.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)
        self.apply_count_button = button("Aplicar às selecionadas", self.apply_common_count)
        self.apply_count_button.setToolTip("Define a mesma quantidade para todos os movimentos marcados. Pose única tem um quadro.")
        batch = horizontal(label("Quadros por direção", "Muted"), self.batch_count, self.apply_count_button)
        batch.addStretch()
        fields.addLayout(batch)
        grid = QGridLayout()
        grid.setSpacing(7)
        self.actions, self.counts = {}, {}
        for i, (key, (title, count, description)) in enumerate(composer.ACTIONS.items()):
            choose = toggle(title, self.refresh)
            choose.setToolTip(description)
            choose.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            count_box = spin(1 if key == "still" else 2, 1 if key == "still" else composer.MAX_CELLS, count)
            count_box.setAccessibleName(f"Quadros de {title}")
            count_box.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)
            count_box.setToolTip(f"Quadros por direção de {title}")
            count_box.valueChanged.connect(self.refresh)
            self.actions[key], self.counts[key] = choose, count_box
            tile = QWidget()
            tile.setObjectName("PromptField")
            pair = horizontal()
            pair.setSpacing(3)
            pair.addWidget(choose, 1)
            pair.addWidget(count_box)
            tile.setLayout(pair)
            grid.addWidget(tile, i // 3, i % 3)
        fields.addLayout(grid)
        directions = horizontal(label("Direções", "Muted"))
        directions.setSpacing(7)
        self.directions = {}
        for key, title in composer.DIRECTIONS.items():
            check = toggle(title.capitalize(), self.refresh)
            self.directions[key] = check
            directions.addWidget(check)
        directions.addStretch()
        fields.addLayout(directions)
        layout.addWidget(card)

        card, fields = section("Pouso e efeitos")
        self.effects_card = card
        self.effects = {}
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, (key, (title, compatible, description)) in enumerate(composer.EFFECTS.items()):
            check = toggle(title, self.refresh)
            check.setToolTip(description + " Ações: " + ", ".join(composer.ACTIONS[a][0] for a in compatible))
            self.effects[key] = check
            grid.addWidget(check, i // 2, i % 2)
        fields.addLayout(grid)
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Ex.: use a referência aprovada e preserve a mão que segura a espada")
        self.notes.setFixedHeight(68)
        self.notes.textChanged.connect(self.refresh)
        fields.addWidget(field("Instruções extras", self.notes))
        layout.addWidget(card)
        layout.addStretch()

        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(474)
        scroll.setWidget(controls)
        return scroll

    def _output(self):
        card, output = section("Prévia do prompt")
        card.setMinimumWidth(310)
        self.overview = label("", "PromptOverview")
        self.overview.setWordWrap(True)
        output.addWidget(self.overview)
        self.sheet = QComboBox()
        self.sheet.setAccessibleName("Escolher pedido completo ou folha")
        self.sheet.currentIndexChanged.connect(self.show_text)
        output.addWidget(self.sheet)
        self.preview = QPlainTextEdit()
        self.preview.setAccessibleName("Prompt configurado")
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("As opções do pedido aparecem aqui.")
        output.addWidget(self.preview, 1)
        self.status = label("", "Muted")
        self.status.setWordWrap(True)
        output.addWidget(self.status)
        self.copy_button = button("Copiar prompt", self.copy, primary=True)
        self.import_button = button("Importar folhas…", self.import_sheets)
        self.import_button.setToolTip("Selecione um PNG por folha. A ordem será a dos nomes dos arquivos.")
        actions = horizontal(button("Novo pedido", self.reset), self.import_button)
        actions.addStretch()
        actions.addWidget(self.copy_button)
        output.addLayout(actions)
        return card

    def load_options(self, options, template=None):
        self._loading = True
        try:
            self.template = template
            for control, name in ((self.width, "width"), (self.height, "height"), (self.colors, "colors")):
                control.setValue(options[name])
            self.sheets.setRange(1, composer.MAX_SHEETS)
            self.sheets.setValue(options["sheet_count"])
            self.subject.setText(options["subject"])
            self.notes.setPlainText(options["notes"])
            for key, control in self.actions.items():
                control.setChecked(key in options["actions"])
                self.counts[key].setValue(options["frames_per_action"].get(key, composer.ACTIONS[key][1]))
            for key, control in self.directions.items():
                control.setChecked(key in options["directions"])
            for key, control in self.effects.items():
                control.setChecked(key in options["effects"])
        finally:
            self._loading = False
        self.refresh()

    def set_template(self, template):
        self.template = template
        self.refresh()

    def apply_common_count(self):
        selected = [key for key, control in self.actions.items() if key != "still" and control.isChecked()]
        count = self.batch_count.value()
        directions = sum(control.isChecked() for control in self.directions.values())
        total = (count * len(selected) + self.actions["still"].isChecked()) * directions
        if total > MAX_FRAMES:
            self.status.setText(f"Esse ajuste daria {total} quadros. Use até {MAX_FRAMES} por projeto.")
            return
        for key in selected:
            with QSignalBlocker(self.counts[key]):
                self.counts[key].setValue(count)
        self.refresh()

    def refresh(self):
        if self._loading:
            return
        actions = [key for key, control in self.actions.items() if control.isChecked()]
        directions = [key for key, control in self.directions.items() if control.isChecked()]
        counts = {key: self.counts[key].value() for key in actions}
        total = sum(counts.values()) * len(directions)
        animated = any(key != "still" for key in actions)
        self.batch_count.setEnabled(animated)
        self.apply_count_button.setEnabled(animated)
        for key, control in self.counts.items():
            control.setEnabled(key in actions)
        for key, control in self.effects.items():
            control.setEnabled(bool(set(actions).intersection(composer.EFFECTS[key][1])))
        with QSignalBlocker(self.sheets):
            self.sheets.setRange(*composer.sheet_limits(total) if 0 < total <= MAX_FRAMES
                                 else (1, composer.MAX_SHEETS))
        self.template_text.setText("Guia do pedido · " + self.template.title if self.template else "")
        self.template_text.setVisible(self.template is not None)
        self.remove_template.setVisible(self.template is not None)
        options = {"subject": self.subject.text(), "notes": self.notes.toPlainText(), "actions": actions,
                   "width": self.width.value(), "height": self.height.value(), "colors": self.colors.value(),
                   "directions": directions, "frames_per_action": counts, "sheet_count": self.sheets.value(),
                   "effects": [key for key, check in self.effects.items() if check.isEnabled() and check.isChecked()]}
        selection = self.sheet.currentIndex()
        self.status.clear()
        try:
            self.draft = composer.compose(options, self.template)
        except ValueError as error:
            self.draft = None
            self.status.setText("Descreva o que quer desenhar para ver o prompt." if not options["subject"].strip()
                                else str(error))
        with QSignalBlocker(self.sheet):
            self.sheet.clear()
            if self.draft:
                self.sheet.addItem("Pedido completo")
                for page in self.draft["sheets"]:
                    self.sheet.addItem(f'Folha {page["number"]:02d} · {page["columns"]} × {page["rows"]}')
                self.sheet.setCurrentIndex(max(0, min(selection, self.sheet.count() - 1)))
        n = self.sheets.value()
        sheets = "1 folha" if n == 1 else f"{n} folhas"
        self.overview.setText(f'{total} quadros   ·   {sheets}   ·   '
                              f'{options["width"]}×{options["height"]} px')
        self.show_text()

    def show_text(self):
        index = self.sheet.currentIndex()
        if self.draft is None:
            text = ""
        elif index > 0:
            text = self.draft["sheets"][index - 1]["prompt"]
        else:
            text = self.draft["prompt"]
        self.preview.setPlainText(text)
        self.copy_button.setEnabled(bool(text))
        self.import_button.setEnabled(bool(text))
        self.sheet.setEnabled(bool(text))

    def copy(self):
        if self.draft:
            QApplication.clipboard().setText(self.preview.toPlainText())
            self.status.setText("Prompt copiado.")

    def import_sheets(self):
        if self.draft is None:
            return
        count = len(self.draft["sheets"])
        paths, _ = QFileDialog.getOpenFileNames(self, f"Selecionar {count} folha(s) PNG",
                                                str(self.studio.workspace), "Folhas PNG (*.png)")
        if not paths:
            return
        if len(paths) != count:
            self.status.setText(f"Selecione {count} arquivo(s), um para cada folha.")
            return
        files = sorted((Path(path).resolve() for path in paths), key=lambda path: path.name.casefold())
        options = self.draft["options"]
        self.studio.run_job(lambda: animation_io.prepare_prompt_sheets(files, options),
                            self.studio.show_reviewed_prompt_animation, "Convertendo e conferindo os quadros…")
