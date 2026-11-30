"""Tema e ícones desenhados com primitivas de Qt."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

DARK = dict(window="#16161e", panel="#1b1b25", raised="#22222f", stage="#111119",
            line="#2e2e3e", muted="#a3a0b5", text="#eeedf6", accent="#b4a0ff", selected="#352b54",
            accent_button="#7356d9", strong="#ffffff", checker_a="#202130", checker_b="#252639")
LIGHT = dict(window="#efedf5", panel="#fbfaff", raised="#e7e2f2", stage="#e2dee9",
             line="#d3cadf", muted="#625b71", text="#201b2a", accent="#5838b4", selected="#ded2fa",
             accent_button="#6848d0", strong="#ffffff", checker_a="#dcd8e8", checker_b="#ebe7f2")

PATHS = {
    "pencil": [[(4,14),(3,17),(7,16),(17,6),(14,3),(4,14),(7,16)],[(12,5),(15,8)]],
    "eraser": [[(3,12),(11,4),(17,10),(10,17),(7,17),(3,13),(3,12)],[(7,8),(13,14)],[(10,17),(18,17)]],
    "dropper": [[(4,16),(7,16),(15,8),(12,5),(4,13),(4,16)],[(10,7),(13,10)],[(13,5),(15,3),(17,5),(15,7)]],
    "fill": [[(3,10),(9,4),(15,10),(9,16),(3,10)],[(3,10),(15,10)],[(7,3),(10,6)],[(16,12),(14,15),(16,17),(18,15),(16,12)]],
    "line": [[(4,16),(16,4)],[(3,16),(5,16)],[(15,4),(17,4)]],
    "rect": [[(4,7),(4,4),(7,4)],[(13,4),(16,4),(16,7)],[(4,13),(4,16),(7,16)],[(13,16),(16,16),(16,13)]],
    "lasso": [[(6,14),(3,12),(4,7),(8,4),(14,5),(17,9),(15,13),(11,15),(8,14),(6,14),(6,17),(9,18),(10,16)]],
    "move": [[(10,3),(10,17)],[(3,10),(17,10)],[(7,6),(10,3),(13,6)],[(7,14),(10,17),(13,14)],[(6,7),(3,10),(6,13)],[(14,7),(17,10),(14,13)]],
    "pan": [[(7,11),(7,5),(9,4),(10,5),(10,9),(10,3),(12,3),(13,4),(13,9),(13,5),(15,5),
             (16,6),(16,10),(17,8),(19,9),(18,14),(15,17),(9,17),(5,13),(4,10),(5,9),(7,11)]],
    "shade": [[(10,2),(16,7),(18,12),(14,17),(6,17),(2,12),(4,7),(10,2)],[(10,3),(10,17)]],
    "grid": [[(4,4),(16,4),(16,16),(4,16),(4,4)],[(8,4),(8,16)],[(12,4),(12,16)],[(4,8),(16,8)],[(4,12),(16,12)]],
    "undo": [[(8,4),(4,8),(8,12)],[(4,8),(12,8),(16,11),(15,15),(12,17),(8,17)]],
    "redo": [[(12,4),(16,8),(12,12)],[(16,8),(8,8),(4,11),(5,15),(8,17),(12,17)]],
    "new": [[(5,3),(12,3),(16,7),(16,17),(5,17),(5,3)],[(12,3),(12,7),(16,7)],[(8,12),(13,12)],[(10.5,9.5),(10.5,14.5)]],
    "open": [[(3,5),(8,5),(10,7),(17,7),(17,9)],[(3,5),(3,16),(15,16),(18,9),(6,9),(3,16)]],
    "save": [[(4,3),(14,3),(17,6),(17,17),(4,17),(4,3)],[(7,3),(7,8),(14,8),(14,3)],[(7,17),(7,12),(14,12),(14,17)]],
    "spark": [[(10,2),(12,8),(18,10),(12,12),(10,18),(8,12),(2,10),(8,8),(10,2)],[(16,2),(16,6)],[(14,4),(18,4)]],
    "play": [[(7,4),(16,10),(7,16),(7,4)]],
    "pause": [[(7,4),(7,16)],[(13,4),(13,16)]],
    "stop": [[(6,6),(14,6),(14,14),(6,14),(6,6)]],
    "plus": [[(5,10),(15,10)],[(10,5),(10,15)]],
    "minus": [[(5,10),(15,10)]],
    "eye": [[(2,10),(6,6),(10,5),(14,6),(18,10),(14,14),(10,15),(6,14),(2,10)],[(10,8),(12,10),(10,12),(8,10),(10,8)]],
    "lock": [[(5,9),(15,9),(15,17),(5,17),(5,9)],[(7,9),(7,5),(10,3),(13,5),(13,9)]],
}


def icon(kind, color="#a8a3bb"):
    pixmap = QPixmap(20, 20)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    if kind == "logo":
        for x, y, c in ((9, 2, "#e7deff"), (12, 5, "#b9a2ff"), (9, 5, "#c6b3ff"), (6, 5, "#ae97ff"),
                        (3, 8, "#8066dc"), (6, 8, "#a58cff"), (9, 8, "#d6c7ff"), (12, 8, "#ad94ff"),
                        (15, 8, "#7e65d6"), (6, 11, "#8066dc"), (9, 11, "#b49af8"),
                        (12, 11, "#906fe1"), (9, 14, "#8066dc")):
            painter.fillRect(x, y, 3, 3, QColor(c))
    else:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(color))
        pen.setWidthF(1.35)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        for path in PATHS[kind]:
            painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in path]))
    painter.end()
    return QIcon(pixmap)


def stylesheet(c):
    return f"""
    QWidget {{ background: {c['window']}; color: {c['text']}; font-family: 'Segoe UI'; font-size: 12px; }}
    QMenuBar {{ background: {c['window']}; padding: 2px; }}
    QMenuBar::item {{ padding: 2px 9px; }}
    QMenu, QToolTip {{ background: {c['panel']}; border: 1px solid {c['line']}; padding: 4px; }}
    QMenu::item {{ padding: 5px 26px 5px 10px; }}
    QMenu::item:selected {{ background: {c['selected']}; }}
    QMenu::item:disabled {{ color: {c['muted']}; }}
    #TopBar, #CanvasToolbar {{ background: {c['panel']}; border-bottom: 1px solid {c['line']}; }}
    #ProjectLine {{ background: {c['panel']}; border-bottom: 1px solid {c['line']}; }}
    #StudioTitle {{ font-size: 15px; font-weight: 700; background: transparent; }}
    #ProjectName {{ font-size: 14px; font-weight: 650; background: transparent; }}
    #PanelLabel {{ font-size: 13px; font-weight: 650; background: transparent; }}
    #PageTitle {{ font-size: 24px; font-weight: 620; background: transparent; }}
    #Muted {{ color: {c['muted']}; background: transparent; }}
    #Code {{ font-family: 'Consolas'; color: {c['muted']}; background: transparent; }}
    #Primary {{ background: {c['accent_button']}; color: {c['strong']}; border-color: {c['accent_button']}; font-weight: 650; }}
    #Primary:hover {{ background: #8569e9; }}
    #Primary:disabled {{ background: {c['raised']}; color: {c['muted']}; border-color: {c['line']}; }}
    QToolButton, QPushButton {{ border: 1px solid transparent; border-radius: 4px; padding: 4px 8px; background: transparent; }}
    QPushButton {{ background: {c['raised']}; border-color: {c['line']}; min-height: 17px; }}
    QToolButton:hover, QPushButton:hover {{ background: {c['raised']}; border-color: {c['line']}; }}
    QToolButton:checked, QPushButton:checked {{ background: {c['selected']}; color: {c['accent']}; }}
    QToolButton:disabled, QPushButton:disabled {{ color: {c['muted']}; }}
    QToolButton[mode="true"] {{ padding: 8px 8px; font-weight: 550; color: {c['muted']}; }}
    QToolButton[mode="true"]:checked {{ color: {c['accent']}; }}
    QToolButton[tool="true"] {{ text-align: left; padding: 5px 7px; }}
    QDockWidget {{ border: 1px solid {c['line']}; }}
    QDockWidget::title {{ background: {c['raised']}; text-align: left; padding: 5px 8px; font-weight: 650; }}
    QMainWindow::separator {{ background: {c['line']}; width: 1px; height: 1px; }}
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit, QTreeWidget, QListWidget {{
        border: 1px solid {c['line']}; border-radius: 4px; background: {c['stage']}; padding: 4px;
        selection-background-color: {c['selected']}; selection-color: {c['text']};
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {c['accent_button']}; }}
    QComboBox::drop-down {{ border: none; width: 17px; }}
    QListWidget::item, QTreeWidget::item {{ padding: 3px; border-radius: 3px; }}
    QListWidget::item:selected, QTreeWidget::item:selected {{ background: {c['selected']}; color: {c['accent']}; }}
    QHeaderView::section {{ background: {c['panel']}; color: {c['muted']}; border: none; padding: 4px; }}
    QTabWidget::pane {{ border: 0; }}
    QTabBar::tab {{ padding: 7px 9px; color: {c['muted']}; background: {c['panel']}; border-bottom: 1px solid {c['line']}; }}
    QTabBar::tab:selected {{ color: {c['accent']}; border-bottom: 2px solid {c['accent_button']}; }}
    QScrollArea {{ border: none; }}
    QScrollBar:vertical {{ background: {c['stage']}; width: 10px; margin: 0; }}
    QScrollBar:horizontal {{ background: {c['stage']}; height: 10px; margin: 0; }}
    QScrollBar::handle {{ background: {c['line']}; border-radius: 4px; min-height: 20px; min-width: 20px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ border: 0; height: 0; width: 0; }}
    QStatusBar {{ background: {c['panel']}; border-top: 1px solid {c['line']}; color: {c['muted']}; }}
    QSplitter::handle {{ background: {c['line']}; }}
    QProgressBar {{ border: 1px solid {c['line']}; background: {c['stage']}; text-align: center; }}
    QProgressBar::chunk {{ background: {c['accent_button']}; }}
    #PromptPageTitle {{ background: transparent; font-size: 28px; font-weight: 700; }}
    #PromptTabs QTabBar::tab {{ border: 0; padding: 7px 18px; border-radius: 7px;
                              font-weight: 600; background: {c['window']}; }}
    #PromptTabs QTabBar::tab:selected {{ color: {c['accent']}; background: {c['selected']}; }}
    #PromptCard {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 11px; }}
    #PromptField, #PromptCard QCheckBox {{ background: transparent; }}
    #PromptSection {{ background: transparent; font-size: 15px; font-weight: 650; }}
    #PromptOverview {{ background: {c['selected']}; color: {c['accent']}; border-radius: 6px;
                       padding: 9px 11px; font-weight: 650; }}
    #PromptPage QLineEdit, #PromptPage QComboBox, #PromptPage QSpinBox, #PromptPage QPlainTextEdit {{
        border-radius: 7px; padding: 6px; font-size: 13px;
    }}
    #PromptPage QPushButton {{ border-radius: 7px; padding: 6px 10px; }}
    #PromptPage QPushButton[promptChip="true"] {{ font-weight: 570; padding: 5px 6px; }}
    #PromptPage QPushButton[promptChip="true"]:disabled, #PromptPage QSpinBox:disabled {{
        color: {c['muted']}; background: {c['window']};
    }}
    #PromptPage QListWidget {{ border-radius: 8px; }}
    #PromptPage QListWidget::item {{ padding: 7px 6px; }}
    """
