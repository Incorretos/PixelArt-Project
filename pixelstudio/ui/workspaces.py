"""Páginas de análise, biblioteca, geração, comparação, animação e laboratório."""
from pathlib import Path
import json

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar, QSplitter, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .canvas import thumbnail
from .widgets import button, combo, horizontal, label, page, playback_scope_picker, spin
from .. import analysis, art_direction, experiments, generation, grid, imaging, research


def text_output():
    view = QPlainTextEdit()
    view.setReadOnly(True)
    return view


def image_panel(layout, title):
    layout.addWidget(label(title, "PanelLabel"))
    view = label()
    view.setAlignment(Qt.AlignmentFlag.AlignCenter)
    view.setMinimumHeight(115)
    view.setStyleSheet("border: 1px solid #353449; background: #242435; border-radius: 4px;")
    layout.addWidget(view)
    return view


def image_pair(pixels, native, enlarged, background="xadrez"):
    native.setPixmap(thumbnail(pixels, 1, background))
    scale = next((scale for scale in (8, 4, 2, 1) if max(pixels.shape[:2]) * scale <= 272), 1)
    enlarged.setPixmap(thumbnail(pixels, scale, background))
    enlarged.setMinimumHeight(min(280, max(115, pixels.shape[0] * scale + 10)))


class Workspaces:
    def __init__(self, studio):
        self.studio = studio
        self.proposal = self.original = None
        self.proposal_regions = {}
        self.grid_path = None
        self.art_candidates = []
        self.last_report = None
        self.experiment_id = None
        self.experiment_active = False
        self.selected_candidate = None
        self.library_rows = []
        self.library_filters = {}
        self.analysis_page = self._analysis()
        self.library_page = self._library()
        self.generation_page = self._generation()
        self.comparison_page = self._comparison()
        self.animation_page = self._animation()
        self.lab_page = self._lab()

    @property
    def doc(self):
        return self.studio.doc

    def _analysis(self):
        view, layout = page("Análise visual")
        self.analysis_metrics = label("Selecione Analisar para medir o frame atual.", "Muted")
        self.analysis_metrics.setWordWrap(True)
        self.connectivity = combo(("8 direções", "4 direções"))
        self.cluster_mode = combo(("Cor exata", "Perceptual", "Brilho", "Saturação", "Silhueta"))
        self.overlay = combo(("Sem mapa", "Silhueta", "Contorno", "Esqueleto", "Sombras", "Reflexos", "Pixels isolados",
                              "Contorno espesso", "Banding", "Transições abruptas", "Sensibilidade"))
        row = horizontal(button("Analisar", self.run_analysis, True), self.connectivity, self.cluster_mode, self.overlay,
                         button("Exportar JSON", self.export_analysis))
        row.addStretch()
        layout.addLayout(row)
        layout.addWidget(self.analysis_metrics)
        self.analysis_tree = QTreeWidget()
        self.analysis_tree.setHeaderLabels(("Agrupamento", "Pixels", "Limites", "RGBA"))
        self.analysis_tree.itemSelectionChanged.connect(self.cluster_selected)
        self.analysis_tree.setMinimumHeight(132)
        self.analysis_details = text_output()
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.analysis_tree)
        split.addWidget(self.analysis_details)
        split.setSizes([190, 310])
        layout.addWidget(split, 1)
        cluster_row = horizontal(button("Destacar no editor", self.show_overlay),
                                 button("Selecionar no editor", self.cluster_to_selection))
        cluster_row.addStretch()
        layout.addLayout(cluster_row)
        self.overlay.currentIndexChanged.connect(self.set_overlay)
        return view

    def run_analysis(self):
        pixels = self.doc.composite()
        n = 8 if self.connectivity.currentIndex() == 0 else 4
        criterion = ("color", "perceptual", "brightness", "saturation", "visible")[self.cluster_mode.currentIndex()]
        doc, revision, frame = self.doc, self.doc.revision, self.doc.state.frame

        regions = {name: mask.copy() for name, mask in doc.current.regions.items()}
        def collect():
            report = analysis.analyze(pixels, n, include_maps=True)
            sensitivity = research.sensitivity(pixels, regions)
            report["maps"]["sensitivity"] = (sensitivity.pop("map") >= .35).tolist()
            report["sensitivity"] = sensitivity
            return report, analysis.topology(pixels, n, criterion)

        def done(values):
            if self.doc is not doc or self.doc.revision != revision or self.doc.state.frame != frame:
                self.studio.note("O frame mudou durante a análise. Execute novamente.")
                return
            report, (self.cluster_labels, clusters) = values
            self.last_report = report
            m, e = report["measured"], report["estimated"]
            self.analysis_metrics.setText(
                f"{m['visible']} pixels visíveis    •    {len(m['palette'])} cores    •    {len(clusters)} agrupamentos    •    "
                f"Luz estimada {e['lighting']['direction']} ({e['lighting']['confidence']:.0%})")
            self.analysis_tree.clear()
            for cluster in sorted(clusters, key=lambda c: -c["size"])[:1000]:
                item = QTreeWidgetItem([str(cluster["id"]), str(cluster["size"]), str(cluster["bbox"]), str(cluster["rgba"])])
                item.setData(0, Qt.ItemDataRole.UserRole, cluster["id"])
                self.analysis_tree.addTopLevelItem(item)
            self.analysis_details.setPlainText(json.dumps({k: v for k, v in report.items() if k != "maps"},
                                                         ensure_ascii=False, indent=2))
            self.set_overlay()
            self.studio.note("Análise do frame concluída.")
        self.studio.run_job(collect, done, "Analisando frame…")

    def set_overlay(self):
        names = (None, "mask", "edge", "skeleton", "shadow", "highlight", "isolated",
                 "thick_outline", "banding_candidates", "abrupt_luminance", "sensitivity")
        key = names[self.overlay.currentIndex()]
        self.studio.canvas.overlay = np.array(self.last_report["maps"][key], bool) if key and self.last_report else None
        self.studio.canvas.update()

    def cluster_selected(self):
        items = self.analysis_tree.selectedItems()
        if items and self.last_report:
            identifier = items[0].data(0, Qt.ItemDataRole.UserRole)
            self.studio.canvas.overlay = self.cluster_labels == identifier
            self.studio.canvas.update()

    def show_overlay(self):
        if self.studio.canvas.overlay is None:
            self.studio.note("Selecione um agrupamento ou um mapa.")
        else:
            self.studio.switch(0)

    def cluster_to_selection(self):
        if self.studio.canvas.overlay is None:
            self.studio.note("Selecione um agrupamento ou um mapa.")
        else:
            self.studio.canvas.selection = self.studio.canvas.overlay.copy()
            self.studio.canvas.overlay = None
            self.studio.switch(0)
            self.studio.update_status()

    def export_analysis(self):
        if self.last_report is None:
            self.studio.note("Analise o frame antes de exportar.")
            return
        filename, _ = QFileDialog.getSaveFileName(self.studio, "Exportar análise", "analise.json", "JSON (*.json)")
        if filename:
            self.studio.guard(imaging.json_file, filename, self.last_report)

    def invalidate(self):
        self.last_report = None
        self.analysis_tree.clear()
        self.analysis_details.clear()
        self.studio.canvas.overlay = None

    def _library(self):
        view, layout = page("Biblioteca de referências")
        self.query = QLineEdit()
        self.query.setPlaceholderText("Buscar nome ou origem")
        self.query.returnPressed.connect(self.refresh_library)
        self.category = combo(("", *generation.CATEGORIES))
        self.category.setToolTip("Categoria")
        self.category.currentTextChanged.connect(self.refresh_library)
        self.similar = QCheckBox("Ordenar por similaridade")
        self.similar.toggled.connect(self.refresh_library)
        row = horizontal(self.query, self.category, button("Buscar", self.refresh_library), button("Importar", self.import_reference, True))
        layout.addLayout(row)
        secondary = horizontal(self.similar, button("Filtros", self.filter_library), button("Criar perfil", self.create_style),
                               button("Exportar dataset", self.export_dataset))
        secondary.addStretch()
        layout.addLayout(secondary)
        self.references = QListWidget()
        self.references.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.references.currentItemChanged.connect(self.show_reference)
        self.reference_details = text_output()
        panel, right = page()
        right.setContentsMargins(8, 0, 0, 0)
        self.reference_native = image_panel(right, "Referência 1:1")
        self.reference_zoom = image_panel(right, "Ampliação")
        right.addWidget(self.reference_details, 1)
        right.addLayout(horizontal(button("Comparar com o projeto", self.compare_reference),
                                   button("Ver em contexto", self.compare_in_context)))
        right.addWidget(button("Avaliar referência", self.rate_reference))
        split = QSplitter()
        split.addWidget(self.references)
        split.addWidget(panel)
        split.setSizes([270, 360])
        layout.addWidget(split, 1)
        return view

    def refresh_library(self, *_args):
        keep = self.references.currentItem()
        identifier = keep.data(Qt.ItemDataRole.UserRole) if keep else None
        self.library_rows = self.studio.db.find(self.doc.composite() if self.similar.isChecked() else None,
                                               category=self.category.currentText(), query=self.query.text(), limit=120,
                                               preference_profile=self.studio.preference_profile.text(),
                                               **self.library_filters)
        self.references.clear()
        for index, data in enumerate(self.library_rows):
            text = data["name"] + "  ·  " + data["category"]
            if "similarity" in data:
                text += f"  ·  {data['similarity']:.2f}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, data["id"])
            self.references.addItem(item)
            if data["id"] == identifier:
                self.references.setCurrentRow(index)
        if self.references.currentRow() < 0 and self.references.count():
            self.references.setCurrentRow(0)

    def filter_library(self):
        lights = ("", "superior esquerda", "superior", "superior direita", "direita", "inferior direita",
                  "inferior", "inferior esquerda", "esquerda", "indeterminada")
        light = combo(lights, self.library_filters.get("lighting", ""))
        material = combo(("", *generation.MATERIALS), self.library_filters.get("material", ""))
        maximum = spin(0, 256, self.library_filters.get("max_colors") or 0)
        dark = combo(("Qualquer", "Predominantemente escuro", "Pouco escuro"))
        if self.studio.form("Filtros da biblioteca", (("Luz estimada", light), ("Material estimado", material),
                                                     ("Máximo de cores (0 livre)", maximum), ("Contorno", dark))):
            self.library_filters = {"lighting": light.currentText(), "material": material.currentText(),
                                    "max_colors": maximum.value() or None,
                                    "dark_outline": (None, True, False)[dark.currentIndex()]}
            self.refresh_library()

    def import_reference(self):
        path, _ = QFileDialog.getOpenFileName(self.studio, "Importar referência autorizada", "", "Imagens (*.png *.webp *.gif *.bmp *.ico)")
        if not path:
            return
        name = QLineEdit(Path(path).stem)
        category = combo(generation.CATEGORIES, "espada")
        source = QLineEdit()
        license = QLineEdit()
        source.setPlaceholderText("Autoria ou endereço original")
        license.setPlaceholderText("Licença ou outra autorização de uso")
        if not self.studio.form("Proveniência da referência", (("Nome", name), ("Categoria", category), ("Origem", source),
                                                            ("Licença/autorização", license))):
            return
        args = (name.text(), category.currentText(), source.text(), license.text())
        self.studio.run_job(lambda: self.studio.db.import_reference(imaging.load_pixels(path), *args),
                            lambda item: (self.refresh_library(), self.studio.note(
                                "Referência duplicada." if item["duplicate"] else "Referência importada.")),
                            "Analisando referência…")

    def show_reference(self, item, _previous):
        if item is None:
            self.reference_native.clear()
            self.reference_zoom.clear()
            self.reference_details.clear()
            return
        data, pixels = self.studio.db.reference(item.data(Qt.ItemDataRole.UserRole))
        image_pair(pixels, self.reference_native, self.reference_zoom)
        self.reference_details.setPlainText(
            f"{data['name']}\n{data['source']}\n{data['license']}\n\n" +
            json.dumps(data["analysis"]["estimated"], indent=2, ensure_ascii=False))

    def _reference_ids(self):
        return [item.data(Qt.ItemDataRole.UserRole) for item in self.references.selectedItems()]

    def create_style(self):
        ids = self._reference_ids()
        if not ids:
            self.studio.note("Selecione referências na biblioteca.")
            return
        name, ok = QInputDialog.getText(self.studio, "Perfil visual", "Nome do perfil")
        if ok:
            result = self.studio.guard(self.studio.db.style, name, ids, self.category.currentText())
            if result:
                self.studio.note("Perfil visual salvo.")
                self.refresh_styles()

    def export_dataset(self):
        ids = self._reference_ids()
        if not ids:
            self.studio.note("Selecione as referências que você pode exportar.")
            return
        directory = QFileDialog.getExistingDirectory(self.studio, "Destino do dataset")
        if directory:
            self.studio.guard(self.studio.db.export_dataset, directory, ids)

    def compare_reference(self):
        item = self.references.currentItem()
        if item:
            data, pixels = self.studio.db.reference(item.data(Qt.ItemDataRole.UserRole))
            self.set_comparison(self.doc.composite(), pixels, data["name"], actionable=False)

    def compare_in_context(self):
        ids = self._reference_ids()[:2]
        if not ids:
            self.studio.note("Selecione pelo menos uma referência para testar o contexto.")
            return
        companions = [self.studio.db.reference(identifier)[1] for identifier in ids]
        pixels = self.doc.composite()
        current = np.array(imaging.context(pixels, companions, 1, "inventário"))
        scenery = np.array(imaging.context(pixels, companions, 1, "floresta"))
        self.set_comparison(current, scenery, "Cenário de floresta", actionable=False)
        self.original_title.setText("Inventário")

    def rate_reference(self):
        item = self.references.currentItem()
        if item is None:
            self.studio.note("Escolha uma referência na biblioteca.")
            return
        choice, ok = QInputDialog.getItem(self.studio, "Avaliação de referência", "Uso como referência no perfil",
                                          ["Preferir", "Evitar"], editable=False)
        if ok:
            identifier = item.data(Qt.ItemDataRole.UserRole)
            self.studio.db.record_preference(self.studio.preference_profile.text(),
                                             "approve" if choice == "Preferir" else "reject", identifier,
                                             context={"kind": "reference"})
            self.refresh_library()
            self.studio.note("Preferência de referência registrada.")

    def _generation(self):
        view, layout = page("Geração de sprites")
        self.prompt = QLineEdit("Espada de cristal turquesa")
        self.prompt.setPlaceholderText("Descreva o objeto, o material e a cor")
        self.prompt.returnPressed.connect(self.generate)
        self.gen_width = spin(1, 256, 32)
        self.gen_height = spin(1, 256, 32)
        self.gen_seed = spin(0, 2_147_483_647, 13)
        self.gen_colors = spin(2, 256, 12)
        self.gen_method = combo(("Procedural", "Assistida por referências", "Restrita à silhueta", "Modelo de grade"))
        self.styles = combo(("",))
        form = QFormLayout()
        form.addRow("Pedido", self.prompt)
        size = QWidget()
        size.setLayout(horizontal(self.gen_width, label("×", "Muted"), self.gen_height))
        form.addRow("Resolução nativa", size)
        form.addRow("Semente", self.gen_seed)
        form.addRow("Método", self.gen_method)
        form.addRow("Perfil visual", self.styles)
        form.addRow("Cores na reconstrução", self.gen_colors)
        layout.addLayout(form)
        row = horizontal(button("Gerar proposta", self.generate, True, "spark"),
                         button("Reconstruir imagem", self.reconstruct), button("Ver comparação", lambda: self.studio.switch(4)))
        row.addStretch()
        layout.addLayout(row)
        self.grid_manual = QCheckBox("Usar resolução manual para limpar a grade")
        self.grid_preview = button("Recalcular prévia", self.preview_grid)
        self.grid_preview.setEnabled(False)
        layout.addLayout(horizontal(button("Abrir imagem para limpar a grade…", self.choose_grid_image),
                                    self.grid_preview, self.grid_manual))
        layout.addLayout(horizontal(button("Gerar alternativas com IA…", self.generate_directed, True),
                                    button("Trazer alternativas PNG…", self.import_directed),
                                    button("Configurar gerador…", self.studio.configure_artist)))
        self.art_choice, self.art_compare = combo(()), combo(())
        self.art_review = button("Comparar", self.show_directed_candidate)
        self.art_review.setEnabled(False)
        form = QFormLayout()
        form.addRow("Alternativa", self.art_choice)
        form.addRow("Comparar com", self.art_compare)
        form.addRow(self.art_review)
        layout.addLayout(form)
        self.generation_note = label("", "Muted")
        layout.addWidget(self.generation_note)
        self.generation_native = image_panel(layout, "Prévia 1:1")
        self.generation_zoom = image_panel(layout, "Ampliação sem interpolação")
        layout.addStretch()
        return view

    def refresh_styles(self):
        current = self.styles.currentData()
        self.styles.clear()
        self.styles.addItem("Sem perfil", None)
        for item in self.studio.db.styles():
            self.styles.addItem(item["name"], item["id"])
        if current is not None:
            self.styles.setCurrentIndex(max(0, self.styles.findData(current)))

    def generate(self):
        method = self.gen_method.currentIndex()
        if method == 3:
            self.studio.refine_grid()
            return
        width, height = self.gen_width.value(), self.gen_height.value()
        prompt, seed, style_id = self.prompt.text(), self.gen_seed.value(), self.styles.currentData()
        previous = self.doc.composite()
        constraints = None
        if method == 2:
            if previous.shape[:2] != (height, width):
                self.studio.note("Use a resolução do sprite atual para preservar a silhueta.")
                return
            constraints = {"silhouette": previous[..., 3] > 0}
        service = self.studio.service
        profile = self.studio.preference_profile.text()
        self.studio.run_job(lambda: service.generate_variation(prompt, width, height, seed, constraints=constraints,
                                                               style_id=style_id, use_references=method == 1,
                                                               preference_profile=profile),
                            lambda data: self._show_generation(previous, data["rgba"], data["regions"],
                                                               "Proposta procedural", data.get("references", [])),
                            "Gerando pixels nativos…")

    def _show_generation(self, original, pixels, regions, title, refs=()):
        self.generation_note.setText(f"{pixels.shape[1]} × {pixels.shape[0]}  ·  {len(regions)} máscaras"
                                     + (f"  ·  {len(refs)} referências" if refs else ""))
        image_pair(pixels, self.generation_native, self.generation_zoom)
        self.set_comparison(original, pixels, title, regions, switch=False, new_document=True)

    def reconstruct(self):
        path, _ = QFileDialog.getOpenFileName(self.studio, "Imagem de origem", "", "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        w, h, n, seed = self.gen_width.value(), self.gen_height.value(), self.gen_colors.value(), self.gen_seed.value()
        def calculate():
            source = imaging.load_pixels(path, native=False)
            return generation.reconstruct(source, w, h, n, "baseline", seed), generation.reconstruct(source, w, h, n, "structure", seed)
        self.studio.run_job(calculate, lambda result: (self._show_generation(*result, {}, "Reconstrução estrutural"),
                                                       self.studio.switch(4)), "Reconstruindo estruturas…")

    def generate_directed(self):
        provider = self.studio.artist
        if provider is None:
            self.studio.configure_artist()
            provider = self.studio.artist
            if provider is None:
                return
        view, lighting, style = QLineEdit(), QLineEdit(), QLineEdit()
        view.setPlaceholderText("Ex.: três quartos, de lado")
        lighting.setPlaceholderText("Ex.: luz vindo de cima à esquerda")
        style.setPlaceholderText("Ex.: fantasia, contorno escuro e poucas cores")
        count = spin(1, 4, 3)
        reference = QCheckBox("Escolher uma imagem de referência")
        use_palette = QCheckBox("Usar a paleta do documento")
        detail = label("Usa créditos do Retro Diffusion. O pedido e a referência escolhida são enviados ao provedor.")
        detail.setWordWrap(True)
        if not self.studio.form("Direção artística", (("", detail), ("Perspectiva", view), ("Luz", lighting),
                                ("Estilo", style), ("Alternativas", count), ("Referência", reference),
                                ("Paleta", use_palette))):
            return
        brief = self.studio.guard(art_direction.Brief, self.prompt.text(), self.gen_width.value(),
                                  self.gen_height.value(), self.gen_colors.value(), view.text(),
                                  lighting.text(), style.text())
        if brief is None:
            return
        colors = self.doc.state.palette[:] if use_palette.isChecked() else []
        if use_palette.isChecked() and (not colors or len(colors) > brief.colors or any(c[3] != 255 for c in colors)):
            self.studio.note("Escolha uma paleta opaca que caiba no limite de cores.")
            return
        path = None
        if reference.isChecked():
            path, _ = QFileDialog.getOpenFileName(self.studio, "Referência de estilo", "", "Imagens (*.png *.webp *.jpg *.jpeg)")
            if not path:
                return
        total, seed = count.value(), self.gen_seed.value()

        def calculate():
            image = None
            if path:
                from PIL import Image
                source = imaging.load_pixels(path, native=False)
                reference_image = Image.fromarray(source)
                reference_image.thumbnail((512, 512), Image.Resampling.NEAREST)
                image = np.array(reference_image)
            return [art_direction.candidate(art_direction.prepare(source, brief.width, brief.height, brief.colors, colors))
                    for source in provider.generate(brief, total, seed, image, colors)]

        self.studio.run_job(calculate, lambda results: self._set_directed_candidates(results, brief.subject),
                            "Aguardando alternativas do gerador…")

    def import_directed(self):
        paths, _ = QFileDialog.getOpenFileNames(self.studio, "Alternativas de sprite", "", "PNG (*.png)")
        if not paths:
            return
        if len(paths) > 4:
            self.studio.note("Selecione até quatro alternativas.")
            return
        width, height, colors = self.gen_width.value(), self.gen_height.value(), self.gen_colors.value()

        def calculate():
            candidates = []
            for path in paths:
                pixels = art_direction.prepare(imaging.load_pixels(path, native=False), width, height, colors)
                candidates.append({**art_direction.candidate(pixels), "name": Path(path).stem})
            return candidates

        self.studio.run_job(calculate, lambda results: self._set_directed_candidates(results, Path(paths[0]).stem),
                            "Preparando alternativas na grade…")

    def _set_directed_candidates(self, candidates, name):
        self.art_candidates, self.art_name = candidates, name
        names = [candidate.get("name", f"Alternativa {i}") for i, candidate in enumerate(candidates, 1)]
        self.art_choice.clear()
        self.art_compare.clear()
        self.art_choice.addItems(names)
        self.art_compare.addItems(["Sprite atual", *names])
        self.art_review.setEnabled(True)
        self.show_directed_candidate()

    def show_directed_candidate(self):
        index, other = self.art_choice.currentIndex(), self.art_compare.currentIndex() - 1
        if index < 0:
            return
        candidate = self.art_candidates[index]
        base = self.doc.composite() if other < 0 else self.art_candidates[other]["rgba"]
        image_pair(candidate["rgba"], self.generation_native, self.generation_zoom)
        self.generation_note.setText(f"{candidate['colors']} cores · {candidate['coverage']:.0%} do canvas ocupado")
        self.set_comparison(base, candidate["rgba"], self.art_choice.currentText(), new_document=True,
                            document_name=candidate.get("name", self.art_name), suggested_palette=candidate["palette"])
        self.original_title.setText("Sprite atual" if other < 0 else self.art_compare.currentText())

    def choose_grid_image(self):
        path, _ = QFileDialog.getOpenFileName(self.studio, "Imagem para limpar a grade", "",
                                              "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)")
        if path:
            self.grid_path = Path(path)
            self.grid_preview.setEnabled(True)
            self.studio.switch(3)
            self.preview_grid()

    def preview_grid(self):
        path = self.grid_path
        width, height = (self.gen_width.value(), self.gen_height.value()) if self.grid_manual.isChecked() else (None, None)
        colors = self.gen_colors.value()

        def calculate():
            source = imaging.load_pixels(path, native=False)
            pixels, info = grid.recover(source, colors, width, height)
            mode = "structure" if info["method"] == "detectada" else "baseline"
            baseline = generation.reconstruct(source, pixels.shape[1], pixels.shape[0], colors, mode)
            return baseline, pixels, info

        def show(result):
            baseline, pixels, info = result
            h, w = pixels.shape[:2]
            self.gen_width.setValue(w)
            self.gen_height.setValue(h)
            titles = {"detectada": "Grade recuperada", "manual": "Ajuste manual", "incerta": "Grade incerta · prévia estrutural"}
            title = titles[info["method"]]
            base = "Reconstrução estrutural" if info["method"] == "detectada" else "Redução convencional"
            self.generation_note.setText(f"{title} · {w} × {h} · {len(info['palette'])} cores sugeridas")
            image_pair(pixels, self.generation_native, self.generation_zoom)
            self.set_comparison(baseline, pixels, title, new_document=True,
                                document_name=path.stem, suggested_palette=info["palette"])
            self.original_title.setText(base)

        if path is not None:
            self.studio.run_job(calculate, show, "Avaliando grade e paleta…")

    def _comparison(self):
        view, layout = page("Comparação de versões")
        self.compare_note = label("Abra uma referência, gere uma proposta ou escolha um checkpoint.", "Muted")
        self.compare_note.setWordWrap(True)
        layout.addWidget(self.compare_note)
        self.compare_bg = combo(imaging.BACKGROUNDS, "xadrez")
        self.compare_bg.currentTextChanged.connect(self.refresh_comparison)
        settings = horizontal(label("Fundo", "Muted"), self.compare_bg,
                              button("Abrir imagem", self.compare_file), button("Checkpoint", self.compare_checkpoint))
        settings.addStretch()
        layout.addLayout(settings)
        pair = QHBoxLayout()
        self.original_title = label("Base", "PanelLabel")
        self.proposal_title = label("Proposta", "PanelLabel")
        self.original_native, self.original_zoom, self.proposal_native, self.proposal_zoom = (None,) * 4
        for index, title in enumerate((self.original_title, self.proposal_title)):
            col = QVBoxLayout()
            col.addWidget(title)
            native = image_panel(col, "1:1")
            zoom = image_panel(col, "Ampliação")
            if index == 0:
                self.original_native, self.original_zoom = native, zoom
            else:
                self.proposal_native, self.proposal_zoom = native, zoom
            pair.addLayout(col, 1)
        layout.addLayout(pair)
        self.diff_button = button("Sobrepor diferenças no editor", self.show_diff)
        self.apply_button = button("Aplicar na camada", self.apply_proposal, True)
        self.new_button = button("Abrir como novo sprite", self.new_from_proposal)
        self.reject_button = button("Rejeitar", self.reject_proposal)
        bar = horizontal(self.diff_button, self.apply_button, self.new_button, self.reject_button)
        for widget in (self.diff_button, self.apply_button, self.new_button, self.reject_button):
            widget.setEnabled(False)
        bar.addStretch()
        layout.addLayout(bar)
        layout.addStretch()
        return view

    def set_comparison(self, original, pixels, title="Proposta", regions=None, switch=True, actionable=True,
                       new_document=False, document_name=None, suggested_palette=None):
        self.original, self.proposal = original.copy(), pixels.copy()
        self.proposal_regions = regions or {}
        self.proposal_name = title
        self.proposal_document_name = document_name
        self.proposal_palette = suggested_palette
        self.original_title.setText("Base")
        self.proposal_doc, self.proposal_revision = self.doc, self.doc.revision
        self.proposal_layer = self.doc.state.layer
        self.proposal_frame = self.doc.state.frame
        self.diff_button.setEnabled(original.shape == pixels.shape)
        self.apply_button.setEnabled(actionable and not new_document and self.doc.shape == pixels.shape)
        self.new_button.setEnabled(actionable and new_document)
        self.reject_button.setEnabled(actionable)
        self.refresh_comparison()
        if switch:
            self.studio.switch(4)

    def refresh_comparison(self, *_args):
        if self.proposal is None:
            return
        background = self.compare_bg.currentText()
        image_pair(self.original, self.original_native, self.original_zoom, background)
        image_pair(self.proposal, self.proposal_native, self.proposal_zoom, background)
        self.proposal_title.setText(self.proposal_name)
        if self.original.shape == self.proposal.shape:
            data = analysis.compare(self.original, self.proposal)
            self.compare_note.setText(f"{data['changed']} pixels alterados  ·  IoU de silhueta {data['silhouette_iou']:.2f}  ·  "
                                      f"Distância média OKLab {data['oklab_delta']:.3f}")
        else:
            self.compare_note.setText("As duas escalas nativas são independentes porque as dimensões diferem.")

    def show_diff(self):
        if self.proposal is not None and self.proposal.shape == self.original.shape == self.doc.shape:
            self.studio.canvas.proposal_diff = np.any(self.original != self.proposal, axis=-1)
            self.studio.canvas.update()
            self.studio.switch(0)

    def _clear_proposal(self):
        self.apply_button.setEnabled(False)
        self.new_button.setEnabled(False)
        self.reject_button.setEnabled(False)
        self.studio.canvas.proposal_diff = None

    def apply_proposal(self):
        if (self.doc is not self.proposal_doc or self.doc.revision != self.proposal_revision
                or self.doc.state.frame != self.proposal_frame or self.doc.state.layer != self.proposal_layer):
            self.studio.note("A base mudou. Reabra ou gere a proposta a partir do frame e da camada atuais.")
            return
        base = self.doc.active.pixels.copy()
        select = self.studio.canvas.selection
        result = self.studio.edit(self.doc.replace, self.proposal, select, self.proposal_name)
        if result is not None:
            self._record("approve", base)
            self._clear_proposal()
            self.studio.note(f"{len(result['changed'])} pixels aplicados. {len(result['blocked'])} protegidos.")
            self.studio.switch(0)

    def new_from_proposal(self):
        if self.studio.can_replace():
            from ..document import Document
            height, width = self.proposal.shape[:2]
            name = self.proposal_document_name or self.prompt.text() or self.proposal_name
            document = Document(width, height, name, self.proposal)
            if self.proposal_palette:
                document.state.palette = [tuple(color) for color in self.proposal_palette]
            document.current.regions = self.proposal_regions
            self._record("approve", self.original)
            self._clear_proposal()
            self.studio.set_doc(document, dirty=True)
            self.studio.switch(0)

    def _record(self, decision, base):
        reference = base if base.shape == self.proposal.shape else self.proposal
        metrics = experiments.objective(self.proposal, reference)
        self.studio.db.record_preference(self.studio.preference_profile.text(), decision, context={"metrics": metrics},
                                         note=self.proposal_name)

    def reject_proposal(self):
        self._record("reject", self.original)
        self._clear_proposal()
        self.studio.note("Rejeição registrada nas preferências.")

    def compare_file(self):
        path, _ = QFileDialog.getOpenFileName(self.studio, "Comparar imagem", "", "Imagens (*.png *.webp *.ico *.bmp)")
        if path:
            pixels = self.studio.guard(imaging.load_pixels, path)
            if pixels is not None:
                self.set_comparison(self.doc.composite(), pixels, Path(path).stem, actionable=False)

    def compare_checkpoint(self):
        items = list(self.doc.checkpoints)
        if not items:
            self.studio.note("Crie um checkpoint pelo menu Editar.")
            return
        choice, ok = QInputDialog.getItem(self.studio, "Comparar checkpoint", "Versão", items, editable=False)
        if ok:
            from ..document import Document
            checkpoint = Document(self.doc.width, self.doc.height)
            checkpoint.state = self.doc.checkpoints[choice]
            self.set_comparison(checkpoint.composite(), self.doc.composite(), "Frame atual", actionable=False)

    def _animation(self):
        view, layout = page("Animação")
        self.animation_playback_scope = playback_scope_picker(self.studio)
        controls = horizontal(button("Reproduzir / pausar", self.studio.toggle_play, True, "play"),
                              self.animation_playback_scope,
                              button("Adicionar frame", lambda: self.studio.edit(self.doc.add_frame, False)),
                              button("Propriedades do frame", self.studio.frame_options),
                              button("Importar spritesheet", self.studio.import_sheet),
                              button("Exportar", self.studio.export))
        controls.addStretch()
        layout.addLayout(controls)
        animation_tools = horizontal(button("Gerar sequência", self.studio.generate_animation),
                                     button("Importar animação (JSON + PNG)", self.studio.import_animation),
                                     button("Ajustar consistência", self.studio.normalize_animation),
                                     button("Adicionar efeito", self.studio.add_animation_effect))
        animation_tools.addStretch()
        layout.addLayout(animation_tools)
        layout.addLayout(horizontal(button("Gerar poses com IA…", self.studio.generate_motion_with_artist),
                                    button("Articular camadas…", self.studio.generate_rig)))
        self.animation_native = image_panel(layout, "Frame nativo 1:1")
        self.animation_zoom = image_panel(layout, "Ampliação")
        layout.addLayout(horizontal(button("Revisar escala e chão", self.review_animation_geometry),
                                    button("Verificar consistência da sequência", self.analyze_animation)))
        self.pose_review_summary = label()
        self.pose_review_summary.setWordWrap(True)
        self.pose_issues = QListWidget()
        self.pose_issues.setMinimumHeight(145)
        self.pose_issues.itemActivated.connect(self.open_pose_issue)
        self.pose_review_summary.hide()
        self.pose_issues.hide()
        self._pose_review_stamp = None
        layout.addWidget(self.pose_review_summary)
        layout.addWidget(self.pose_issues, 1)
        self.animation_details = text_output()
        layout.addWidget(self.animation_details, 1)
        return view

    def refresh_animation(self):
        image_pair(self.doc.composite(), self.animation_native, self.animation_zoom)
        if self._pose_review_stamp is not None and self._pose_review_stamp != (self.doc, self.doc.revision):
            self._pose_review_stamp = None
            self.pose_issues.hide()
            self.pose_review_summary.setText("Projeto alterado. Rode a revisão de escala e chão novamente.")

    def review_animation_geometry(self):
        self.studio.stop_play()
        result = self.studio.guard(self.studio.service.review_animation_geometry)
        if result is not None:
            self.show_pose_review(result)

    def show_pose_review(self, report):
        self._pose_review_stamp = (self.doc, self.doc.revision)
        self.animation_details.hide()
        self.pose_issues.clear()
        for row in report["frames"]:
            if not row["issues"]:
                continue
            issues = []
            for issue in row["issues"]:
                if issue["code"] == "ground_offset":
                    how = "apoio marcado" if row["foot_source"] == "marked" else "base estimada"
                    issues.append(f'{how} a {issue["dy"]:+d} px da linha de chão')
                elif issue["code"] == "support_shift":
                    issues.append(f'base mudou {issue["dx"]:+d} px na horizontal. Confira o apoio')
                elif issue["code"] == "silhouette_change":
                    issues.append(f'altura da silhueta {issue["height_delta_px"]:+d} px. Confira a escala')
                else:
                    issues.append("quadro sem pixels visíveis do personagem")
            location = f' · Folha {row["sheet"]}, célula {row["cell"]}' if "sheet" in row else ""
            item = QListWidgetItem(f'Quadro {row["frame"] + 1} · {row["clip"]}{location} · ' + " | ".join(issues))
            item.setData(Qt.ItemDataRole.UserRole, row["frame"])
            self.pose_issues.addItem(item)
        total = report["review_frames"]
        text = (f"Revise {total} de {len(report['frames'])} quadros. Abra um aviso para ir à pose. "
                "A silhueta varia com o gesto. Confirme visualmente a escala e o pé de apoio."
                if total else "Nenhum desvio sinalizado nas medições. Confira o contato e a escala na reprodução.")
        self.pose_review_summary.setText(text)
        self.pose_review_summary.show()
        self.pose_issues.setVisible(bool(total))

    def open_pose_issue(self, item):
        if self._pose_review_stamp == (self.doc, self.doc.revision):
            self.studio.stop_play()
            self.studio.select_frame(item.data(Qt.ItemDataRole.UserRole))

    def analyze_animation(self):
        result = self.studio.guard(self.studio.service.analyze_frame_consistency)
        if result is not None:
            self.pose_issues.hide()
            self.pose_review_summary.hide()
            self.animation_details.show()
            self.animation_details.setPlainText(json.dumps(result, ensure_ascii=False, indent=2))

    def _lab(self):
        view, layout = page("Laboratório experimental")
        self.algorithm = combo(())
        for title, algorithm in zip(("Busca local", "Simulated Annealing", "Genético", "Busca em feixe", "Pareto"),
                                    experiments.METHODS):
            self.algorithm.addItem(title, algorithm)
        self.algorithm.setCurrentIndex(experiments.METHODS.index("beam"))
        self.iterations = spin(1, 500, 30)
        self.seconds = spin(1, 600, 15, " s")
        self.intensity = spin(1, 6, 2)
        self.seed = spin(0, 2_147_483_647, 42)
        self.model_calls = spin(0, 12, 0)
        self.color_limit = spin(0, 256, 0)
        self.preserve = QCheckBox("Preservar silhueta")
        self.preserve.setChecked(True)
        self.use_selection = QCheckBox("Restringir à seleção no editor")
        options = QHBoxLayout()
        options.setSpacing(14)
        for fields in ((("Método", self.algorithm), ("Iterações", self.iterations), ("Tempo", self.seconds),
                        ("Intensidade", self.intensity)),
                       (("Semente", self.seed), ("Chamadas multimodais", self.model_calls),
                        ("Limite de cores (0 livre)", self.color_limit))):
            column = QFormLayout()
            column.setContentsMargins(0, 0, 0, 0)
            for title, value in fields:
                column.addRow(title, value)
            options.addLayout(column, 1)
        layout.addLayout(options)
        toggles = horizontal(self.preserve, self.use_selection)
        toggles.addStretch()
        layout.addLayout(toggles)
        self.exp_progress = QProgressBar()
        self.exp_progress.setRange(0, 100)
        self.exp_progress.setValue(0)
        layout.addWidget(self.exp_progress)
        controls = horizontal(button("Executar", self.run_experiment, True), button("Cancelar", self.cancel_experiment),
                              button("Histórico", self.previous_experiment), button("Exportar relatório", self.export_experiment))
        controls.addStretch()
        layout.addLayout(controls)
        split = QSplitter()
        self.candidates = QListWidget()
        self.candidates.currentItemChanged.connect(self.show_candidate)
        split.addWidget(self.candidates)
        self.candidate_info = text_output()
        split.addWidget(self.candidate_info)
        split.setSizes([250, 350])
        split.setMinimumHeight(155)
        layout.addWidget(split, 1)
        values = horizontal(button("Comparar candidato", self.compare_candidate), button("Registrar preferência", self.rate_pair),
                            button("Ramificar candidato", lambda: self.run_experiment(branch=True)))
        values.addStretch()
        layout.addLayout(values)
        return view

    def run_experiment(self, branch=False):
        if branch and (self.experiment_id is None or self.selected_candidate is None):
            self.studio.note("Selecione um candidato antes de ramificar.")
            return
        config = {"method": self.algorithm.currentData(), "iterations": self.iterations.value(), "seconds": self.seconds.value(),
                  "intensity": self.intensity.value(), "seed": self.seed.value(), "keep_silhouette": self.preserve.isChecked(),
                  "model_calls": self.model_calls.value(), "instruction": self.studio.ai_instruction.toPlainText()}
        if self.color_limit.value():
            config["color_limit"] = self.color_limit.value()
        if self.use_selection.isChecked():
            if self.studio.canvas.selection is None:
                self.studio.note("Faça uma seleção no editor ou desative a restrição.")
                return
            config["region"] = self.studio.canvas.selection.tolist()
        try:
            parsed = generation.interpret_prompt(self.prompt.text())
            config.update({"prompt": self.prompt.text(), "category": parsed["category"]})
        except ValueError:
            pass
        value = self.studio.guard(self.studio.service.start_generation_experiment, config, None, None,
                                  self.styles.currentData(), self.studio.preference_profile.text(),
                                  self.experiment_id if branch else None, self.selected_candidate if branch else None)
        if value:
            self.track_experiment(value["id"])
            self.studio.note("Experimento em andamento.")

    def track_experiment(self, identifier):
        self.experiment_id = identifier
        self.experiment_active = True
        self.experiment_origin = (self.doc, self.doc.revision, self.doc.state.frame, self.doc.state.layer)
        self.candidates.clear()
        self.exp_progress.setValue(0)

    def refresh_experiment(self):
        if not self.experiment_active or self.experiment_id is None:
            return
        item = self.studio.guard(self.studio.service.get_experiment_results, self.experiment_id)
        if not item:
            return
        status = item["status"]
        progress = item.get("progress", {})
        self.exp_progress.setValue(int(progress.get("step", 0) * 100 / max(1, progress.get("total", 1))))
        if status != "running":
            self.experiment_active = False
            self.load_experiment(item)
            self.studio.note({"completed": "Experimento concluído.", "cancelled": "Experimento cancelado.",
                              "failed": item["report"].get("error", "Experimento falhou.")}.get(status, status))

    def cancel_experiment(self):
        if self.experiment_active:
            self.studio.guard(self.studio.service.cancel_experiment, self.experiment_id)

    def previous_experiment(self):
        if self.experiment_active:
            self.studio.note("Conclua ou cancele a execução atual antes de abrir outra.")
            return
        rows = self.studio.db.experiments()
        if not rows:
            self.studio.note("Ainda não há experimentos.")
            return
        labels = [f"{item['id'][:10]}  ·  {item['status']}  ·  {item['updated']}" for item in rows]
        choice, accepted = QInputDialog.getItem(self.studio, "Histórico experimental", "Execução", labels, editable=False)
        if accepted:
            self.experiment_origin = None
            self.load_experiment(self.studio.db.experiment(rows[labels.index(choice)]["id"]))

    def load_experiment(self, item):
        self.experiment_id = item["id"]
        report = item["report"]
        self.candidates.clear()
        self.candidate_info.setPlainText(report.get("error", report.get("interpretation", "")))
        frontier = set(report.get("pareto", []))
        ordered = {value: i for i, value in enumerate(report.get("ranking", []))}
        trials = sorted(report.get("trials", []), key=lambda row: ordered.get(row["id"], 10_000))
        for row in trials:
            name = f"{row['id']}  ·  {row['score']:.4f}  ·  {row['decision']}"
            if row["id"] in frontier:
                name += "  ·  Pareto"
            candidate = QListWidgetItem(name)
            candidate.setData(Qt.ItemDataRole.UserRole, row["id"])
            self.candidates.addItem(candidate)
        if self.candidates.count():
            self.candidates.setCurrentRow(0)

    def show_candidate(self, item, _previous):
        self.selected_candidate = item.data(Qt.ItemDataRole.UserRole) if item else None
        if item:
            data, _ = self.studio.db.candidate(self.experiment_id, self.selected_candidate)
            self.candidate_info.setPlainText(json.dumps(data, ensure_ascii=False, indent=2))

    def compare_candidate(self):
        if not self.selected_candidate:
            return
        _, base = self.studio.db.candidate(self.experiment_id, "v000")
        _, pixels = self.studio.db.candidate(self.experiment_id, self.selected_candidate)
        matches = getattr(self, "experiment_origin", None) == (self.doc, self.doc.revision, self.doc.state.frame, self.doc.state.layer)
        self.set_comparison(base, pixels, "Candidato " + self.selected_candidate, actionable=matches)

    def rate_pair(self):
        if not self.selected_candidate or self.selected_candidate == "v000":
            self.studio.note("Selecione um candidato diferente da base.")
            return
        base, _ = self.studio.db.candidate(self.experiment_id, "v000")
        candidate, _ = self.studio.db.candidate(self.experiment_id, self.selected_candidate)
        decision, ok = QInputDialog.getItem(self.studio, "Preferência pareada", "Qual versão funciona melhor em 1:1?",
                                            ["Candidato", "Base"], editable=False)
        if ok:
            self.studio.db.record_preference(self.studio.preference_profile.text(), "left" if decision == "Candidato" else "right",
                                             self.experiment_id + "/" + self.selected_candidate, self.experiment_id + "/v000",
                                             {"left": candidate["metrics"], "right": base["metrics"]})
            self.studio.note("Preferência registrada.")

    def export_experiment(self):
        if self.experiment_id:
            path, _ = QFileDialog.getSaveFileName(self.studio, "Exportar relatório experimental", "experimento.json", "JSON (*.json)")
            if path:
                self.studio.guard(imaging.json_file, path, self.studio.db.experiment(self.experiment_id))
