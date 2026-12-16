"""Plain-language summary of the last move and the fly's next goal."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from .model import ACTIONS, LIMIT
from .panels import OccupancyMap


DIRECTIONS = tuple(name.capitalize() for name, *_ in ACTIONS)
FLY, FOOD, WIND = "#c3a9e5", "#69d6b3", "#85edff"


def describe_move(e):
    """Keep the fly's intention separate from the observed outcome."""
    if not e.steps:
        return "Looking for food", "#e1ecf5"
    bumped = e.trail[-1] == e.trail[-2]
    if e.success:
        return "Food found!", FOOD
    if e.done:
        return "Out of moves", "#ffbe80"
    if bumped:
        return f"{DIRECTIONS[e.actual_action]} was blocked", "#ffbe80"
    if e.gust:
        direction = DIRECTIONS[e.actual_action].lower()
        return f"Wind pushed {direction}", WIND
    if e.action < 4:
        return f"Flying {DIRECTIONS[e.action].lower()}", "#e1ecf5"
    return ("Climbing" if e.action == 4 else "Descending"), "#e1ecf5"


class MoveScores(QWidget):
    """Six action values on one signed scale, measured from the zero line."""

    def __init__(self):
        super().__init__()
        self.setMinimumWidth(222)
        self.setAccessibleName("Move scores")
        self.scores = (0.,) * len(ACTIONS)
        self.chosen = None

    def show_episode(self, e):
        self.scores = e.action_values
        self.chosen = e.action if e.steps else None
        detail = "   ".join(f"{d} {s:+.3f}" for d, s in zip(DIRECTIONS, self.scores))
        self.setToolTip(
            "The fly estimates how much reward each move could earn.\n"
            "During practice it sometimes tries a lower score to explore.\n"
            "The purple bar marks its choice before any wind.\n\n" + detail)
        self.setAccessibleDescription(detail)
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillRect(self.rect(), QColor("#0d141e"))
            width, height = self.width(), self.height()
            font = self.font()
            font.setPixelSize(12)
            font.setBold(True)
            p.setFont(font)
            p.setPen(QColor("#dce8f6"))
            p.drawText(10, 17, "Move scores")
            font.setBold(False)
            p.setFont(font)
            if self.chosen is not None:
                p.setPen(QColor(FLY))
                p.drawText(QRectF(0, 3, width-10, 18), Qt.AlignmentFlag.AlignRight |
                           Qt.AlignmentFlag.AlignVCenter, "● Chosen move")

            # Keep zero visible even if every score is positive or negative.
            low, high = min(0., min(self.scores)), max(0., max(self.scores))
            scale = (height-68) / max(high-low, .001)
            zero = 26 + high*scale
            p.setPen(QPen(QColor("#42566b"), 1))
            p.drawLine(8, round(zero), width-8, round(zero))
            slot = (width-12)/len(self.scores)
            bar = min(25., slot*.47)
            for i, (name, value) in enumerate(zip(DIRECTIONS, self.scores)):
                x = 6 + slot*i
                chosen = i == self.chosen
                top = zero - value*scale
                p.fillRect(QRectF(x+(slot-bar)/2, min(zero, top), bar,
                                   max(1.5, abs(top-zero))), QColor(FLY if chosen else "#5399a8"))
                p.setPen(QColor(FLY if chosen else "#bbcde0"))
                p.drawText(QRectF(x, height-39, slot, 17), Qt.AlignmentFlag.AlignCenter, name)
            p.setPen(QColor("#92a9c2"))
            p.drawText(QRectF(2, height-21, width-4, 17), Qt.AlignmentFlag.AlignCenter,
                       "Higher scores predict more reward")


class FlightInfo(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("section")
        self.setFixedHeight(122)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 5, 6, 5)
        layout.setSpacing(12)
        self.map = OccupancyMap()
        self.map.setMinimumSize(94, 94)
        self.map.setFixedWidth(110)
        layout.addWidget(self.map)

        self.legend = QLabel(
            '<span style="color:#889eba">■</span> Blocked<br>'
            '<span style="color:#39888c">■</span> Below fly<br>'
            '<span style="color:#7fced3">━</span> Flight path')
        self.legend.setStyleSheet("color:#b4c7da; font-size:12px;")
        self.legend.setToolTip(self.map.toolTip())
        self.legend.hide()
        layout.addWidget(self.legend)
        info = QVBoxLayout()
        info.setContentsMargins(0, 3, 0, 3)
        info.setSpacing(2)
        self.stats, self.move, self.levels, self.goal = (QLabel() for _ in range(4))
        for label in (self.stats, self.move, self.levels, self.goal):
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            info.addWidget(label)
        self.stats.setStyleSheet("color:#a1b6cd; font-size:12px;")
        self.goal.setStyleSheet("color:#bbcadc; font-size:12px;")
        self.levels.setToolTip("The fly must reach the food's level to eat it. Level 1 is nearest the floor.")
        layout.addLayout(info, 6)
        self.scores = MoveScores()
        layout.addWidget(self.scores, 5)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.legend.setVisible(self.width() >= 745)

    def show_episode(self, episode, trial_number):
        e = episode
        self.map.episode = e
        self.map.update()
        self.scores.show_episode(e)
        self.stats.setText(f"Flight {trial_number}  ·  Move {e.steps}/{LIMIT}  ·  "
                           f"{e.hits} {'bump' if e.hits == 1 else 'bumps'}")
        title, color = describe_move(e)
        self.move.setText(f'<span style="color:{color};font-size:18px;font-weight:600">{title}</span>')
        self.levels.setText(f'<span style="color:{FLY}">● Fly on level {e.h+1}</span>'
                            f' &nbsp; <span style="color:{FOOD}">● Food on level {e.food[2]+1}</span>')
        gap = e.food[2]-e.h
        level = "same height" if not gap else (
            f"{abs(gap)} {'level' if abs(gap) == 1 else 'levels'} {'up' if gap > 0 else 'down'}")
        distance = "1 block" if e.distance == 1 else f"{e.distance:.1f} blocks"
        detail = f"{distance} away  ·  {level}"
        if e.success:
            detail = f"Reached the food in {e.steps} moves"
        elif e.done:
            detail = f"Food was {distance} away"
        if e.gust:
            outcome = f"{distance} to food" if not e.done and e.trail[-1] != e.trail[-2] else (
                f"Wind pushed {DIRECTIONS[e.actual_action].lower()}")
            detail = f"Chose {DIRECTIONS[e.action].lower()}  ·  {outcome}"
        self.goal.setText(detail)
        self.stats.setToolTip(f"Climbs {e.climbs}   Descents {e.descents}   Wind pushes {e.gusts}\n"
                              f"Moves above obstacles {e.overflights}\n"
                              f"Last reward {e.reward:+.2f}   Flight total {e.total_reward:+.2f}")
        self.goal.setToolTip("Distance is measured in a straight line. The fly may need to go around obstacles.")
