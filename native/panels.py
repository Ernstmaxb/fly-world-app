"""Native diagnostic widgets: live neural graph and ground-truth occupancy map."""
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .model import ACTIONS, EDGES, NODE_IDS, SIZE


class BrainGraph(QWidget):
    selected = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(105)
        self.setAccessibleName("Live recurrent neural activity graph")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.values = np.zeros(48)
        self.index = 0
        self.positions = []
        for i in range(48):
            side = -1 if i < 24 else 1
            j, a = i % 24, (i % 24)*2.39996323
            r = math.sqrt((j+.5)/24)
            self.positions.append((.5+side*.19+math.cos(a)*r*.23, .5+math.sin(a)*r*.42))

    def point(self, i):
        x, y = self.positions[i]
        return QPointF(x*self.width(), y*self.height())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#0d141e"))
        for a, b, weight in EDGES:
            alpha = int(15+abs(self.values[int(a)])*65)
            p.setPen(QPen(QColor(84, 191, 195, alpha) if weight < 0 else QColor(167, 146, 205, alpha), .7))
            p.drawLine(self.point(int(a)), self.point(int(b)))
        for i, v in enumerate(self.values):
            tint = QColor("#70d5d5" if v < 0 else "#b8a5da")
            tint.setAlpha(int(70+abs(v)*185))
            p.setBrush(tint)
            p.setPen(Qt.PenStyle.NoPen)
            r = 2.4+abs(v)*2.4
            p.drawEllipse(self.point(i), r, r)
            if i == self.index:
                p.setPen(QPen(QColor("#e7edf5"), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(self.point(i), r+4, r+4)
        p.end()

    def mousePressEvent(self, event):
        distance = [(math.hypot(self.point(i).x()-event.position().x(), self.point(i).y()-event.position().y()), i) for i in range(48)]
        if min(distance)[0] < 20:
            self.index = min(distance)[1]
            self.selected.emit(self.index)
            self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.index = (self.index+(1 if event.key() == Qt.Key.Key_Right else -1)) % 48
            self.selected.emit(self.index)
            self.update()
        else:
            super().keyPressEvent(event)


class OccupancyMap(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(115, 115)
        self.setMaximumWidth(240)
        self.episode = None
        self.setAccessibleName("Obstacle map at the fly’s current altitude")
        self.setToolTip("Grey blocks reach this altitude. Teal blocks are below the fly. The solid path is on this level. A hollow target is at another altitude.")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#0d141e"))
        if self.episode is None:
            p.end()
            return
        e = self.episode
        size = min(self.width()-20, self.height()-20)
        step = size/SIZE
        left, top = (self.width()-size)/2, (self.height()-size)/2
        for z in range(SIZE):
            for x in range(SIZE):
                p.setPen(QPen(QColor("#24313e"), .5))
                shade = "#526074" if e.arena.blocked(x, z, e.h) else "#1c464a" if (x, z) in e.arena.blocks else "#111c28"
                p.setBrush(QColor(shade))
                p.drawRect(QRectF(left+x*step, top+z*step, step, step))
        def point(x, z):
            return QPointF(left+(x+.5)*step, top+(z+.5)*step)
        for a, b in zip(e.trail, e.trail[1:]):
            on_level = a[2] == b[2] == e.h
            p.setPen(QPen(QColor("#7fced3" if on_level else "#385863"), 1.5 if on_level else .7))
            p.drawLine(point(*a[:2]), point(*b[:2]))
        p.setPen(QPen(QColor("#69d6b3"), 1.1))
        p.setBrush(QColor("#69d6b3") if e.food[2] == e.h else Qt.BrushStyle.NoBrush)
        p.drawEllipse(point(*e.food[:2]), step*.39, step*.39)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#c3a9e5"))
        p.drawEllipse(point(e.x, e.z), step*.32, step*.32)
        p.end()
