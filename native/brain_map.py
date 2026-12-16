"""A 2D anatomical projection of the FlyWire synapse data and live model signals."""
from functools import lru_cache
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .model import NODE_IDS

BACKGROUND = "#0b131e"
REGION_HINTS = ("", "vision", "vision", "smell", "learning and memory", "navigation", "")


def raster(rgb):
    rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w, _ = rgb.shape
    return QImage(rgb.data, w, h, rgb.strides[0], QImage.Format.Format_RGB888).copy()


class SynapseAtlas:
    def __init__(self):
        with np.load(Path(__file__).with_name("atlas.npz"), allow_pickle=False) as data:
            if list(map(str, data["ids"])) != NODE_IDS:
                raise ValueError("FlyWire atlas and circuit IDs differ. Rebuild the atlas.")
            self.names = data["names"].tolist()
            self.counts = data["counts"]
            density = data["density"].astype(np.float32)
            sites = data["sites"]
        self.height, self.width = density.shape[1:]
        self.total = int(density.sum(dtype=np.float64))
        self.output_count = self.counts.sum(axis=1)
        self.primary = self.counts.argmax(axis=1)
        # Each region has its own density range. Preserve details at thin edges.
        scaled = np.sqrt(density / np.array([1400, 1100, 1200, 400, 490, 570, 950],
                                          dtype=np.float32)[:, None, None])
        self.regions = scaled.argmax(axis=0)
        self.regions[density.sum(axis=0) < 12] = -1
        palette = np.array([[75, 110, 150], [82, 145, 172], [81, 103, 163],
                            [151, 156, 205], [140, 123, 191], [148, 181, 214],
                            [88, 132, 154]], dtype=np.float32)
        # The background uses real region masks. The apparent relief comes
        # from local gradients of projected density, not a 3D surface mesh.
        magnitude = scaled.max(axis=0)
        shade = np.clip(.92 + 1.8*(np.roll(magnitude, 3, axis=0)-magnitude), .6, 1.35)
        self.background = np.clip([11, 19, 30] + palette[self.regions] *
                                  (shade*magnitude)[:, :, None], 0, 255).astype(np.uint8)
        # Compact sparse indexing keeps the 48 live overlays cheap to update.
        # Overlapping output fields use their local site-weighted mean.
        unit, row, col = np.nonzero(sites)
        self.unit = unit
        self.weights = sites[unit, row, col].astype(np.float32)
        loc, self.inverse = np.unique(row*sites.shape[2]+col, return_inverse=True)
        self.totals = np.bincount(self.inverse, weights=self.weights)
        self.where = np.unravel_index(loc, sites.shape[1:])
        self.coord = [(2*row[unit == i], 2*col[unit == i]) for i in range(len(NODE_IDS))]
        self.hits = sites

    def draw(self, values, index):
        y, x = self.where
        means = np.bincount(self.inverse, weights=self.weights*values[self.unit])/self.totals
        alpha = (np.minimum(1, np.sqrt(self.totals / 24)) *
                 np.minimum(.95, np.sqrt(np.abs(means))*1.45))[:, None]
        color = np.where((means < 0)[:, None], [57, 245, 230], [215, 151, 255])
        rgb = self.background.copy()
        for dy in (0, 1):
            for dx in (0, 1):
                row, col = y*2+dy, x*2+dx
                rgb[row, col] = rgb[row, col]*(1-alpha)+color*alpha
        # Gold is reserved for the selected cell's measured output locations.
        row, col = self.coord[index]
        for dy in (0, 1):
            for dx in (0, 1):
                rgb[row+dy, col+dx] = [255, 218, 139]
        return raster(rgb)


atlas = lru_cache(maxsize=1)(SynapseAtlas)


class BrainMap(QWidget):
    selected = Signal(int)
    expand = Signal()

    def __init__(self):
        super().__init__()
        self.data = atlas()
        self.index = 0
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("FlyWire brain map. Click a signal to select a cell. Arrow keys move between cells.")
        self.setMinimumHeight(132)
        self.image = QImage()
        self.region = ""
        self.target = QRectF()

    def set_activity(self, values, index):
        if not self.image.isNull() and self.index == index and np.array_equal(values, self.values):
            return
        self.index = index
        self.values = values.copy()
        self.image = self.data.draw(values, index)
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor(BACKGROUND))
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            view = self.rect()
            scale = min((view.width()-4)/self.data.width, (view.height()-28)/self.data.height)
            w, h = self.data.width*scale, self.data.height*scale
            self.target = QRectF((view.width()-w)/2, (view.height()-h)/2+11, w, h)
            p.drawImage(self.target, self.image)
            font = self.font()
            font.setPixelSize(13 if w > 500 else 11)
            font.setBold(True)
            p.setFont(font)
            for x, y, label in ((.18, .41, "Optic lobe"), (.52, .24, "Central brain"), (.87, .42, "Optic lobe")):
                px, py = self.target.left()+w*x, self.target.top()+h*y
                p.setPen(QPen(QColor(144, 177, 205, 200), 1))
                p.drawLine(QPointF(px, 21), QPointF(px, py))
                p.setPen(QColor("#c1d9ee"))
                p.drawEllipse(QPointF(px, py), 2., 2.)
                p.drawText(QRectF(px-50, 2, 100, 19), Qt.AlignmentFlag.AlignCenter, label)
            if self.region:
                p.setPen(QColor("#d7e8f4"))
                rect = QRectF(5, view.height()-24, p.fontMetrics().horizontalAdvance(self.region)+16, 20)
                p.fillRect(rect, QColor(9, 17, 26, 232))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.region)

    def coordinates(self, pos):
        if not self.target.contains(pos):
            return None
        x = int((pos.x()-self.target.x()) * self.data.width/self.target.width())
        y = int((pos.y()-self.target.y()) * self.data.height/self.target.height())
        if 0 <= x < self.data.width and 0 <= y < self.data.height:
            return x, y
        return None

    def nearby(self, x, y):
        radius = max(2, round(4*self.data.width/self.target.width()))
        x, y = x//2, y//2
        scores = self.data.hits[:, max(y-radius, 0):y+radius+1, max(x-radius, 0):x+radius+1].sum(axis=(1, 2))
        return int(scores.argmax()) if scores.any() else None

    def mouseMoveEvent(self, event):
        pt = self.coordinates(event.position())
        self.region = ""
        target = None
        if pt is not None:
            x, y = pt
            region = self.data.regions[y, x]
            target = self.nearby(x, y)
            if region >= 0:
                self.region = self.data.names[region]
                if REGION_HINTS[region] and self.width() >= 500:
                    self.region += "  ·  " + REGION_HINTS[region]
                if target is not None:
                    self.region += f"  ·  Cell {target+1}"
        self.setCursor(Qt.CursorShape.PointingHandCursor if target is not None else Qt.CursorShape.ArrowCursor)
        self.update()

    def leaveEvent(self, event):
        self.region = ""
        self.update()

    def mousePressEvent(self, event):
        pt = self.coordinates(event.position())
        if pt is not None:
            index = self.nearby(*pt)
            if index is not None:
                self.selected.emit(index)

    def mouseDoubleClickEvent(self, event):
        self.expand.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.selected.emit((self.index+(1 if event.key() == Qt.Key.Key_Right else -1)) % len(NODE_IDS))
        else:
            super().keyPressEvent(event)
