"""Canvas Qt com zoom inteiro e ferramentas em coordenadas de pixel."""
import numpy as np

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QPolygon
from PySide6.QtWidgets import QWidget

from ..document import line_points
from ..imaging import preview


def qimage(array):
    array = np.ascontiguousarray(array)
    h, w = array.shape[:2]
    return QImage(array.data, w, h, array.strides[0], QImage.Format.Format_RGBA8888).copy()


def thumbnail(pixels, scale=1, background="transparente"):
    image = qimage(np.array(preview(pixels, scale, background)))
    return QPixmap.fromImage(image)


class Canvas(QWidget):
    edited = Signal(bool)
    hovered = Signal(object)
    zoom_changed = Signal(int)
    sampled = Signal(object)
    selection_changed = Signal()
    failed = Signal(str)

    def __init__(self, document, colors):
        super().__init__()
        self.doc, self.colors = document, colors
        self.zoom, self.offset = 12, QPoint()
        self.grid, self.coordinates, self.onion = True, False, False
        self.background = "xadrez"
        self.selection, self.overlay, self.proposal_diff = None, None, None
        self.mcp_pixels = None
        self.mcp_timer = QTimer(self)
        self.mcp_timer.setSingleShot(True)
        self.mcp_timer.timeout.connect(self.clear_mcp_pixels)
        self.tool, self.color, self.symmetry = "pencil", (114, 203, 217, 255), "none"
        self._image = self._ghost = self._background = None
        self._start = self._last = self._cursor = self._pan = None
        self._trail = []
        self.setMinimumSize(260, 230)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def set_document(self, document, reset=True):
        self.doc = document
        if reset:
            self.selection = self.overlay = self.proposal_diff = None
            self.clear_mcp_pixels()
            self._pan = None
            self._show_tool_cursor()
            self.offset = QPoint()
            self.zoom = max(1, min(24, 384 // max(document.width, document.height)))
            self.zoom_changed.emit(self.zoom)
        self.refresh()

    def set_tool(self, tool):
        if self._start is not None or self._pan is not None:
            return False
        self.tool = tool
        self._show_tool_cursor()
        self.update()
        return True

    def _show_tool_cursor(self):
        cursor = Qt.CursorShape.OpenHandCursor if self.tool == "pan" else Qt.CursorShape.CrossCursor
        self.setCursor(cursor)

    def refresh(self):
        data = self.doc.composite()
        self._image = qimage(data)
        self._ghost = qimage(self.doc.composite(self.doc.state.frame - 1)) if self.onion and self.doc.state.frame else None
        self._background = None if self.background in ("xadrez", "transparente") else qimage(np.array(
            preview(np.zeros_like(data), 1, self.background)))
        self.update()

    def set_zoom(self, zoom):
        self.zoom = min(48, max(1, zoom))
        self.zoom_changed.emit(self.zoom)
        self.update()

    def fit(self):
        self.offset = QPoint()
        self.set_zoom(max(1, min(48, (self.width() - 65) // self.doc.width, (self.height() - 56) // self.doc.height)))

    def board(self):
        w, h = self.doc.width * self.zoom, self.doc.height * self.zoom
        return QRect((self.width() - w) // 2 + self.offset.x(),
                     (self.height() - h) // 2 + self.offset.y(), w, h)

    def position(self, point, clamp=False):
        board = self.board()
        x = (point.x() - board.x()) // self.zoom
        y = (point.y() - board.y()) // self.zoom
        if clamp:
            return (max(0, min(self.doc.width - 1, x)), max(0, min(self.doc.height - 1, y)))
        return (x, y) if 0 <= x < self.doc.width and 0 <= y < self.doc.height else None

    def pixel_rect(self, board, x, y):
        return QRect(board.x() + x * self.zoom, board.y() + y * self.zoom, self.zoom, self.zoom)

    def flash_mcp_pixels(self, changed):
        self.mcp_pixels = np.argwhere(changed) if changed is not None and changed.any() else None
        if self.mcp_pixels is not None:
            self.mcp_timer.start(650)
        self.update()

    def clear_mcp_pixels(self):
        self.mcp_pixels = None
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        c, z = self.colors, self.zoom
        painter.fillRect(self.rect(), QColor(c["stage"]))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        board = self.board()
        if self._background is not None:
            painter.drawImage(board, self._background)
        else:
            painter.fillRect(board, QColor(c["checker_a"] if self.background == "xadrez" else c["stage"]))
            if self.background == "xadrez":
                for y in range(0, self.doc.height, 4):
                    for x in range(0, self.doc.width, 4):
                        if (x // 4 + y // 4) % 2:
                            cell = self.pixel_rect(board, x, y)
                            cell.setSize(QSize(z * min(4, self.doc.width - x), z * min(4, self.doc.height - y)))
                            painter.fillRect(cell, QColor(c["checker_b"]))
        if self._ghost is not None:
            painter.setOpacity(.28)
            painter.drawImage(board, self._ghost)
            painter.setOpacity(1.)
        if self._image is not None:
            painter.drawImage(board, self._image)
        painter.setPen(QColor(c["line"]))
        painter.drawRect(board.adjusted(-1, -1, 0, 0))
        if self.grid and z >= 6:
            tint = QColor(c["muted"])
            tint.setAlpha(33)
            painter.setPen(tint)
            for x in range(1, self.doc.width):
                painter.drawLine(board.x() + x * z, board.y(), board.x() + x * z, board.y() + board.height())
            for y in range(1, self.doc.height):
                painter.drawLine(board.x(), board.y() + y * z, board.x() + board.width(), board.y() + y * z)
        painter.setPen(QColor(c["muted"]))
        if z >= 7:
            step = 1 if self.coordinates and z >= 20 else (4 if self.coordinates else 8)
            for x in range(0, self.doc.width, step):
                painter.drawText(board.x() + x * z + 1, board.y() - 7, str(x))
            for y in range(0, self.doc.height, step):
                painter.drawText(board.x() - 25, board.y() + y * z + min(z, 12), str(y))
        for mask, tint in ((self.overlay, QColor(91, 203, 228, 105)),
                           (self.proposal_diff, QColor(248, 151, 89, 140)),
                           (self.selection, QColor(176, 150, 255, 65))):
            if mask is not None:
                for y, x in np.argwhere(mask):
                    painter.fillRect(self.pixel_rect(board, int(x), int(y)), tint)
        if self.mcp_pixels is not None:
            painter.setPen(QPen(QColor("#8debe1"), 1))
            if len(self.mcp_pixels) <= 196:
                for y, x in self.mcp_pixels:
                    painter.drawRect(self.pixel_rect(board, int(x), int(y)).adjusted(0, 0, -1, -1))
            else:
                y0, x0 = self.mcp_pixels.min(axis=0)
                y1, x1 = self.mcp_pixels.max(axis=0)
                area = self.pixel_rect(board, int(x0), int(y0)).united(self.pixel_rect(board, int(x1), int(y1)))
                painter.drawRect(area.adjusted(0, 0, -1, -1))
        if self._start is not None and self._cursor is not None and self.tool in ("line", "rect", "lasso", "move"):
            a, b = self._start, self._cursor
            painter.setPen(QPen(QColor(c["accent"]), 1, Qt.PenStyle.DashLine))
            if self.tool == "rect":
                left, right = sorted((a[0], b[0]))
                top, bottom = sorted((a[1], b[1]))
                pos = self.pixel_rect(board, left, top)
                pos.setSize(QSize((right - left + 1) * z, (bottom - top + 1) * z))
                painter.drawRect(pos.adjusted(0, 0, -1, -1))
            elif self.tool == "lasso":
                points = [self.pixel_rect(board, x, y).center() for x, y in self._trail]
                painter.drawPolyline(QPolygon(points))
            else:
                painter.drawLine(self.pixel_rect(board, *a).center(), self.pixel_rect(board, *b).center())
        if self._cursor is not None and self.tool != "pan" and z >= 4:
            painter.setPen(QColor(c["accent"]))
            painter.drawRect(self.pixel_rect(board, *self._cursor).adjusted(0, 0, -1, -1))

    def _stroke(self, a, b):
        if self.tool == "shade":
            pixels = self.doc.active.pixels.copy()
            for x, y in line_points(*a, *b):
                if pixels[y, x, 3]:
                    pixels[y, x, :3] = np.clip(pixels[y, x, :3].astype(int) - 18, 0, 255)
            result = self.doc.replace(pixels, self.selection, "Escurecer")
        else:
            color = (0, 0, 0, 0) if self.tool == "eraser" else self.color
            result = self.doc.line(*a, *b, color, self.selection, self.symmetry)
        if result["changed"]:
            self.refresh()

    def _handle_error(self, error):
        if self.doc._before is not None and self.tool in ("pencil", "eraser", "shade"):
            self.doc.rollback()
        self._start = self._last = None
        self.refresh()
        self.failed.emit(str(error))

    def mousePressEvent(self, event):
        self.setFocus()
        point = event.position().toPoint()
        button = event.button()
        if button == Qt.MouseButton.MiddleButton or (self.tool == "pan" and button == Qt.MouseButton.LeftButton):
            if self._start is None and self._pan is None:
                self._pan = button, point
                self._cursor = None
                self.hovered.emit(None)
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self.update()
            return
        if self._pan is not None or self.tool == "pan":
            return
        position = self.position(point)
        if position is None or event.button() not in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            return
        x, y = position
        try:
            if event.button() == Qt.MouseButton.RightButton or self.tool == "dropper":
                self.sampled.emit(tuple(self.doc.composite()[y, x].tolist()))
            elif self.tool == "fill":
                result = self.doc.fill(x, y, self.color, self.selection, self.symmetry)
                self.refresh()
                self.edited.emit(bool(result["changed"]))
            else:
                self._start = self._last = position
                self._trail = [position]
                if self.tool in ("pencil", "eraser", "shade"):
                    self.doc.begin({"pencil": "Lápis", "eraser": "Borracha", "shade": "Sombra"}[self.tool])
                    self._stroke(position, position)
        except (ValueError, TypeError) as error:
            self._handle_error(error)

    def mouseMoveEvent(self, event):
        point = event.position().toPoint()
        if self._pan is not None:
            button, previous = self._pan
            self.offset += point - previous
            self._pan = button, point
            self.update()
            return
        self._cursor = self.position(point, self._start is not None)
        self.hovered.emit(self._cursor)
        if self._start is not None and self._cursor is not None and self._cursor != self._last:
            try:
                if self.tool in ("pencil", "eraser", "shade"):
                    self._stroke(self._last, self._cursor)
                elif self.tool == "lasso":
                    self._trail.append(self._cursor)
                self._last = self._cursor
            except (ValueError, TypeError) as error:
                self._handle_error(error)
        self.update()

    def mouseReleaseEvent(self, event):
        if self._pan is not None:
            button, previous = self._pan
            if event.button() != button:
                return
            self.offset += event.position().toPoint() - previous
            self._pan = None
            self._show_tool_cursor()
            self.update()
            return
        if event.button() != Qt.MouseButton.LeftButton or self._start is None:
            return
        a, b = self._start, self.position(event.position().toPoint(), True)
        self._start = None
        try:
            if self.tool in ("pencil", "eraser", "shade"):
                if b != self._last:
                    self._stroke(self._last, b)
                self.edited.emit(self.doc.commit())
            elif self.tool == "line":
                result = self.doc.line(*a, *b, self.color, self.selection, self.symmetry)
                self.edited.emit(bool(result["changed"]))
            elif self.tool in ("rect", "lasso"):
                if self.tool == "rect":
                    x, y = min(a[0], b[0]), min(a[1], b[1])
                    self.selection = self.doc.box_mask(x, y, abs(a[0] - b[0]) + 1, abs(a[1] - b[1]) + 1)
                else:
                    from PIL import Image, ImageDraw
                    mask = Image.new("1", (self.doc.width, self.doc.height))
                    points = self._trail + [b]
                    if len(set(points)) > 2:
                        ImageDraw.Draw(mask).polygon(points, fill=1)
                    else:
                        ImageDraw.Draw(mask).line(points, fill=1)
                    self.selection = np.array(mask)
                self.selection_changed.emit()
            elif self.tool == "move" and self.selection is not None:
                result = self.doc.transform(self.selection, b[0] - a[0], b[1] - a[1])
                if result["changed"]:
                    ys, xs = np.where(self.selection)
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    ok = (xs + dx >= 0) & (xs + dx < self.doc.width) & (ys + dy >= 0) & (ys + dy < self.doc.height)
                    self.selection[:] = False
                    self.selection[ys[ok] + dy, xs[ok] + dx] = True
                self.edited.emit(bool(result["changed"]))
        except (ValueError, TypeError) as error:
            self._handle_error(error)
        self.refresh()

    def leaveEvent(self, _event):
        self._cursor = None
        self.hovered.emit(None)
        self.update()

    def wheelEvent(self, event):
        old = self.zoom
        new = min(48, max(1, old + (1 if event.angleDelta().y() > 0 else -1) * max(1, old // 8)))
        p = event.position().toPoint()
        board = self.board()
        rx, ry = (p.x() - board.x()) / old, (p.y() - board.y()) / old
        self.set_zoom(new)
        updated = self.board()
        self.offset += QPoint(round(p.x() - updated.x() - rx * new), round(p.y() - updated.y() - ry * new))
        self.update()
        event.accept()
