"""Seleção e prévia de prompts na janela do estúdio."""
from PySide6.QtCore import QSignalBlocker, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from .prompt_builder import PromptBuilder, section
from .widgets import button, combo, horizontal, label
from ..prompt_catalog import load_catalog, personal_directory, search_key


class PromptPage(QWidget):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.setObjectName("PromptPage")
        self.prompts = []
        self.issues = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 20, 26, 20)
        layout.setSpacing(8)
        header = horizontal(label("Estúdio de prompts", "PromptPageTitle"))
        header.addStretch()
        header.addWidget(button("MCP ao vivo", studio.open_mcp_panel))
        layout.addLayout(header)
        layout.addWidget(label("Crie um pedido em Configurar. Na Biblioteca, encontre guias opcionais e exemplos.", "Muted"))
        self.tabs = QTabWidget()
        self.tabs.setObjectName("PromptTabs")
        self.builder = PromptBuilder(studio)
        self.library = self._library()
        self.tabs.addTab(self.builder, "Configurar")
        self.tabs.addTab(self.library, "Biblioteca")
        layout.addWidget(self.tabs, 1)

    def _library(self):
        library = QWidget()
        layout = QVBoxLayout(library)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar por nome ou resumo")
        self.search.setAccessibleName("Buscar prompts")
        self.origin = combo(("Todos", "Do estúdio", "Pessoais"))
        self.origin.setAccessibleName("Origem do prompt")
        layout.addLayout(horizontal(self.search, self.origin, button("Atualizar", self.refresh)))

        self.list = QListWidget()
        self.list.setAccessibleName("Prompts disponíveis")
        self.list.setWordWrap(True)
        self.list.setMinimumWidth(165)
        detail, detail_layout = section("Prompt selecionado")
        self.title = label("", "PromptSection")
        self.summary = label("", "Muted")
        self.usage = label("", "Muted")
        for field in (self.title, self.summary, self.usage):
            field.setWordWrap(True)
            detail_layout.addWidget(field)
        self.preview = QPlainTextEdit()
        self.preview.setAccessibleName("Texto do prompt")
        self.preview.setReadOnly(True)
        detail_layout.addWidget(self.preview, 1)
        self.copy_button = button("Copiar prompt", self.copy, primary=True)
        self.configure_button = button("Adicionar guia ao pedido", self.use_template)
        actions = horizontal(self.configure_button)
        actions.addStretch()
        actions.addWidget(self.copy_button)
        detail_layout.addLayout(actions)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.list)
        split.addWidget(detail)
        split.setChildrenCollapsible(False)
        split.setStretchFactor(1, 1)
        split.setSizes([250, 500])
        layout.addWidget(split, 1)
        folder_button = button("Abrir pasta pessoal", self.open_folder, glyph="open")
        folder_button.setToolTip("Salve um .txt com nome, resumo, a linha PROMPT e o texto. Depois clique em Atualizar.")
        self.status = label("", "Muted")
        bottom = horizontal(folder_button)
        bottom.addStretch()
        bottom.addWidget(self.status)
        layout.addLayout(bottom)

        self.search.textChanged.connect(self.filter)
        self.origin.currentIndexChanged.connect(self.filter)
        self.list.currentItemChanged.connect(self.show_prompt)
        self.show_prompt(None)
        return library

    def refresh(self):
        self.prompts, self.issues = load_catalog(self.studio.workspace)
        self.status.setToolTip("\n".join(self.issues))
        self.filter()

    def filter(self):
        current = self.list.currentItem()
        selected = current.data(Qt.ItemDataRole.UserRole) if current else None
        terms = search_key(self.search.text()).split()
        origin = self.origin.currentIndex()
        row = 0
        with QSignalBlocker(self.list):
            self.list.clear()
            for prompt in self.prompts:
                if origin and prompt.personal != (origin == 2):
                    continue
                if not all(term in search_key(f"{prompt.title} {prompt.summary}") for term in terms):
                    continue
                title = "Exemplo · " + prompt.title if prompt.is_example else prompt.title
                item = QListWidgetItem(title, self.list)
                item.setData(Qt.ItemDataRole.UserRole, prompt)
                item.setToolTip(prompt.summary)
                if selected and (prompt.filename, prompt.personal) == (selected.filename, selected.personal):
                    row = self.list.count() - 1
            if self.list.count():
                self.list.setCurrentRow(row)
        count = self.list.count()
        status = "1 prompt" if count == 1 else f"{count} prompts"
        if self.issues:
            status += f" · {len(self.issues)} avisos"
        self.status.setText(status)
        self.show_prompt(self.list.currentItem())

    def show_prompt(self, item, _previous=None):
        prompt = item.data(Qt.ItemDataRole.UserRole) if item else None
        self.title.setText(prompt.title if prompt else "Nenhum prompt encontrado")
        self.summary.setText(prompt.summary if prompt else "Altere a busca ou escolha outra origem.")
        if prompt:
            self.usage.setText("Exemplo pronto para esse personagem. Copie o texto para experimentar o caso."
                               if prompt.is_example else
                               "Guia opcional. Adicione ao pedido para orientar a IA ou copie o texto para usar sozinho.")
        self.usage.setVisible(prompt is not None)
        self.preview.setPlainText(prompt.text if prompt else "")
        self.copy_button.setEnabled(prompt is not None)
        self.configure_button.setVisible(prompt is not None and not prompt.is_example)

    def copy(self):
        item = self.list.currentItem()
        if item is not None:
            QApplication.clipboard().setText(item.data(Qt.ItemDataRole.UserRole).text)
            self.studio.note("Prompt copiado.")

    def use_template(self):
        item = self.list.currentItem()
        prompt = item.data(Qt.ItemDataRole.UserRole) if item else None
        if prompt and not prompt.is_example:
            self.builder.set_template(prompt)
            self.tabs.setCurrentWidget(self.builder)
            if not self.builder.subject.text().strip():
                self.builder.subject.setFocus()

    def show_draft(self, recipe):
        template = next((p for p in self.prompts if not p.personal and p.filename == recipe["template"]), None)
        self.builder.load_options(recipe["options"], template)
        self.tabs.setCurrentWidget(self.builder)

    def open_folder(self):
        folder = self.studio.guard(personal_directory, self.studio.workspace, True)
        if folder is not None and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            self.studio.note(f"Não foi possível abrir a pasta. Caminho: {folder}")
