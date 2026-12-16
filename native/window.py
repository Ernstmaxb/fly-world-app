"""Fly World native Qt workstation. Simulation and training stay in Python."""
from __future__ import annotations

import math
import shutil
import time
from collections import deque
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QAction, QColor, QFont, QKeySequence
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel,
    QMainWindow, QMessageBox, QProgressBar, QPushButton, QSpinBox, QSplitter,
    QTabWidget, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
    QHeaderView, QAbstractItemView, QDialog, QStackedWidget)

from .model import (ACTIONS, LEVELS, LIMIT, NODE_IDS, Arena, Episode, Learner, load_state,
                    run_episode, save_state, summarize)
from .panels import BrainGraph
from .brain_map import BrainMap
from .flight_info import FlightInfo
from .viewport import ArenaViewport


def label(text="", name=None):
    item = QLabel(text)
    if name:
        item.setObjectName(name)
    return item


def plot(height=None):
    widget = pg.PlotWidget(background="#0d141e")
    widget.setMenuEnabled(False)
    widget.hideButtons()
    widget.setMouseEnabled(x=False, y=False)
    for axis in ("left", "bottom"):
        widget.getAxis(axis).setPen(pg.mkPen("#35465b"))
        widget.getAxis(axis).setTextPen(pg.mkPen("#849ab3"))
        widget.getAxis(axis).setStyle(tickFont=QFont("Menlo", 9))
    if height:
        widget.setFixedHeight(height)
    return widget


class FlyWindow(QMainWindow):
    def __init__(self, state_path: Path):
        super().__init__()
        self.setWindowTitle("Fly World | Flight & brain map")
        self.setMinimumSize(1020, 700)
        self.resize(1440, 940)
        self.state_path = state_path
        self.playing = True
        self.busy = False
        self.mode = "Learn"
        self.arena, self.agent = Arena(), Learner()
        self.load_warning = None
        if state_path.exists():
            try:
                self.arena, self.agent = load_state(state_path)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                self.load_warning = str(exc)
        self.observation_count = 0
        self.dirty = False
        self.closing = False
        self.benchmark_snapshot = None
        self.last_chart_episode = None
        self.steps_clock = 0.
        self.hold = 0.
        self.sim_time = 0.
        self.activity_history = deque(maxlen=120)
        self.job = None
        self.cancelled = False
        self.fps_frames = 0
        self.fps_clock = time.perf_counter()
        self.last_frame = time.perf_counter()
        self.last_ui = 0.
        self.build_ui()
        self.viewport.set_arena(self.arena)
        self.begin()
        self.update_ui()
        self.statusBar().showMessage("Space to pause  ·  N to step  ·  Double-click the arena to reset the camera")
        self.statusBar().addPermanentWidget(label("LOCAL SIMULATION   /   FLYWIRE v783", "muted"))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)
        if self.load_warning:
            self.statusBar().showMessage("Could not read the previous experiment. The original will be backed up before saving.")

    def button(self, text, callback, name=None):
        button = QPushButton(text)
        if name:
            button.setObjectName(name)
        button.clicked.connect(callback)
        return button

    def build_ui(self):
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.setCentralWidget(central)
        header = QWidget()
        header.setObjectName("header")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(18, 8, 18, 8)
        header_layout.addWidget(label("FLY WORLD", "brand"))
        header_layout.addSpacing(15)
        header_layout.addWidget(label("3D FLIGHT LAB", "sub"))
        header_layout.addStretch()
        header_layout.addWidget(label("Wind"))
        self.wind_box = QComboBox()
        self.wind_box.setAccessibleName("Wind strength")
        self.wind_box.addItems(["Off", "Breeze", "Strong"])
        self.wind_box.setCurrentIndex(self.arena.wind)
        self.wind_box.setToolTip("A gust can replace the fly's next move. Higher flight levels get more gusts.")
        self.direction_box = QComboBox()
        self.direction_box.setAccessibleName("Wind blows toward")
        self.direction_box.addItems(["To north", "To east", "To south", "To west"])
        self.direction_box.setCurrentIndex(self.arena.wind_direction)
        self.direction_box.setEnabled(bool(self.arena.wind))
        self.direction_box.setToolTip("The direction the wind pushes the fly in the arena.")
        for control in (self.wind_box, self.direction_box):
            control.currentIndexChanged.connect(self.change_wind)
            header_layout.addWidget(control)
        header_layout.addSpacing(15)
        self.state_badge = label("LEARNING", "badge")
        header_layout.addWidget(self.state_badge)
        outer.addWidget(header)

        tools = QHBoxLayout()
        tools.setContentsMargins(15, 9, 15, 9)
        tools.setSpacing(7)
        self.play_button = self.button("Pause", self.toggle, "primary")
        self.step_button = self.button("Step", self.single_step)
        self.mode_box = QComboBox()
        self.mode_box.addItems(["Learn", "Watch only"])
        self.mode_box.setAccessibleName("Learning mode")
        self.mode_box.setToolTip("In Watch only, the fly uses its current skills without changing them.")
        self.mode_box.currentIndexChanged.connect(self.change_mode)
        self.speed_box = QComboBox()
        self.speed_box.setAccessibleName("Playback speed")
        self.speed_box.addItems(["0.5×", "1×", "2×", "4×"])
        self.speed_box.setCurrentIndex(1)
        self.train_button = self.button("Practice 200 flights", self.train)
        self.train_button.setToolTip("Fast-forward 200 practice flights and save what the fly learns.")
        self.test_button = self.button("Test 40 flights", self.benchmark)
        self.test_button.setToolTip("Compare this fly with a beginner on the same 40 starts, without changing its skills.")
        self.cancel_button = self.button("Cancel", self.cancel_job)
        self.cancel_button.hide()
        self.progress = QProgressBar()
        self.progress.setFixedWidth(86)
        self.progress.hide()
        for w in [self.play_button, self.step_button, self.mode_box, self.speed_box,
                  self.train_button, self.test_button, self.cancel_button, self.progress]:
            tools.addWidget(w)
        tools.addStretch()
        self.camera_box = QComboBox()
        self.camera_box.setAccessibleName("Camera view")
        self.camera_box.addItems(["Orbit", "Overhead", "Follow"])
        tools.addWidget(label("CAMERA", "sub"))
        tools.addWidget(self.camera_box)
        outer.addLayout(tools)

        vertical = QSplitter(Qt.Orientation.Vertical)
        horizontal = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(10, 0, 4, 0)
        left_layout.setSpacing(5)
        view_tools = QHBoxLayout()
        view_tools.addWidget(label("Flight arena", "sectionTitle"))
        view_tools.addStretch()
        self.box_check = QCheckBox("Tracking boxes")
        self.ray_check = QCheckBox("Sensors")
        self.trail_check = QCheckBox("Flight path")
        for check in [self.box_check, self.ray_check, self.trail_check]:
            check.setChecked(True)
            view_tools.addWidget(check)
        left_layout.addLayout(view_tools)
        self.viewport = ArenaViewport()
        left_layout.addWidget(self.viewport, 4)
        self.camera_box.currentTextChanged.connect(self.viewport.set_camera)
        self.box_check.toggled.connect(lambda v: setattr(self.viewport, "overlays", v))
        self.ray_check.toggled.connect(lambda v: setattr(self.viewport, "sensor_rays", v))
        self.trail_check.toggled.connect(lambda v: setattr(self.viewport, "show_trail", v))
        self.flight_info = FlightInfo()
        left_layout.addWidget(self.flight_info)
        horizontal.addWidget(left)
        horizontal.addWidget(self.brain_panel())
        horizontal.setSizes([960, 418])
        horizontal.setCollapsible(0, False)
        horizontal.setCollapsible(1, False)
        vertical.addWidget(horizontal)
        vertical.addWidget(self.bottom_panel())
        vertical.setSizes([620, 215])
        vertical.setCollapsible(0, False)
        vertical.setCollapsible(1, False)
        outer.addWidget(vertical, 1)
        self.build_menu()

    def brain_panel(self):
        panel = QFrame()
        panel.setObjectName("section")
        panel.setMinimumWidth(330)
        box = QVBoxLayout(panel)
        box.setContentsMargins(12, 8, 12, 8)
        box.setSpacing(5)
        head = QHBoxLayout()
        self.brain_view = QComboBox()
        self.brain_view.setAccessibleName("Brain view")
        self.brain_view.addItems(["Fly brain map", "Cell connections"])
        head.addWidget(self.brain_view)
        head.addStretch()
        head.addWidget(self.button("Explore map", self.enlarge_brain))
        box.addLayout(head)
        self.brain_stack = QStackedWidget()
        self.brain_map = BrainMap()
        self.brain_graph = BrainGraph()
        self.brain_stack.addWidget(self.brain_map)
        self.brain_stack.addWidget(self.brain_graph)
        self.brain_view.currentIndexChanged.connect(self.brain_stack.setCurrentIndex)
        box.addWidget(self.brain_stack, 4)
        self.map_caption = label("", "muted")
        self.map_caption.setWordWrap(True)
        box.addWidget(self.map_caption)
        self.brain_view.currentIndexChanged.connect(self.set_map_caption)
        self.brain_view.currentIndexChanged.connect(lambda _: self.update_ui())
        self.set_map_caption(0)
        selector = QHBoxLayout()
        selector.addWidget(label("Brain cell"))
        self.neuron_box = QSpinBox()
        self.neuron_box.setAccessibleName("Selected brain cell")
        self.neuron_box.setRange(1, len(NODE_IDS))
        self.neuron_box.setFixedWidth(66)
        self.neuron_box.valueChanged.connect(self.select_neuron)
        for view in (self.brain_graph, self.brain_map):
            view.selected.connect(lambda i: self.neuron_box.setValue(i+1))
        self.brain_map.expand.connect(self.enlarge_brain)
        self.brain_dialog = None
        selector.addWidget(self.neuron_box)
        selector.addStretch()
        self.neuron_value = label("", "positive")
        selector.addWidget(self.neuron_value)
        box.addLayout(selector)
        self.neuron_role = label()
        self.neuron_role.setWordWrap(True)
        box.addWidget(self.neuron_role)
        self.neuron_plot = plot(57)
        self.neuron_plot.hideAxis("bottom")
        self.neuron_plot.setYRange(-1, 1, padding=.02)
        self.neuron_plot.getAxis("left").setTicks([[(-1, "−1"), (0, "0"), (1, "+1")]])
        self.neuron_plot.addLine(y=0, pen=pg.mkPen("#4c6077"))
        self.neuron_curve = self.neuron_plot.plot(pen=pg.mkPen("#ffda8b", width=1.5))
        self.neuron_plot.setToolTip("The selected cell's simulated signal over time. The newest reading is on the right.")
        box.addWidget(self.neuron_plot)
        box.addWidget(label("All 48 cells  ·  Last 120 moves", "sectionTitle"))
        self.heat_plot = plot(61)
        self.heat_plot.hideAxis("bottom")
        self.heat_plot.setYRange(0, 48, padding=0)
        self.heat_plot.setXRange(0, 120, padding=0)
        self.heat_plot.getAxis("left").setTicks([[(.5, "1"), (23.5, "24"), (47.5, "48")]])
        self.heat_image = pg.ImageItem()
        lut = pg.ColorMap([0, .5, 1], [(71, 214, 203), (18, 27, 40), (199, 157, 244)]).getLookupTable()
        self.heat_image.setLookupTable(lut)
        self.heat_plot.addItem(self.heat_image)
        self.heat_plot.setToolTip("Each row is a brain cell. Each column is one move. Newer moves appear on the right.")
        self.heat_plot.scene().sigMouseClicked.connect(self.pick_history)
        box.addWidget(self.heat_plot)
        key = label('<span style="color:#67dacf">● Negative</span> &nbsp; 0 Quiet &nbsp; <span style="color:#cfa9ff">● Positive</span>')
        key.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(key)
        return panel

    def pick_history(self, event):
        point = self.heat_plot.getViewBox().mapSceneToView(event.scenePos())
        if 0 <= point.x() < 120 and 0 <= point.y() < len(NODE_IDS):
            self.neuron_box.setValue(int(point.y())+1)

    def set_map_caption(self, index):
        self.map_caption.setText(
            "Gold shows where this cell sends signals in a real fly brain. Teal and violet show simulated activity."
            if index == 0 else
            "Each dot is a cell. Lines show how the 48 cells connect. Use the map for their locations.")

    def enlarge_brain(self):
        if self.brain_dialog is None:
            self.brain_dialog = QDialog(self)
            self.brain_dialog.setWindowTitle("Explore the fly brain  ·  FlyWire v783")
            self.brain_dialog.resize(915, 600)
            layout = QVBoxLayout(self.brain_dialog)
            guide = label("Move over a region to read its name. Click a signal or press ← and → to choose a cell.")
            guide.setWordWrap(True)
            layout.addWidget(guide)
            self.large_map = BrainMap()
            self.large_map.selected.connect(lambda n: self.neuron_box.setValue(n+1))
            layout.addWidget(self.large_map, 1)
            self.large_detail = label()
            self.large_detail.setWordWrap(True)
            layout.addWidget(self.large_detail)
            explanation = label("The image combines 130 million FlyWire records in a flat view. Gold highlights where this cell sends signals. Teal and violet show the model’s negative and positive signals in cells with overlapping output sites.", "muted")
            explanation.setWordWrap(True)
            layout.addWidget(explanation)
        self.brain_dialog.show()
        self.brain_dialog.raise_()
        self.large_map.setFocus()
        self.update_ui()

    def bottom_panel(self):
        self.tabs = QTabWidget()
        self.tabs.setMinimumHeight(174)
        learning = QWidget()
        layout = QHBoxLayout(learning)
        layout.setContentsMargins(14, 6, 14, 6)
        metrics = QVBoxLayout()
        metrics.setSpacing(2)
        self.metrics = {}
        for name, title in [("trials", "Practice flights"), ("success", "Recent success")]:
            metrics.addWidget(label(title, "sectionTitle"))
            self.metrics[name] = label("0", "number")
            metrics.addWidget(self.metrics[name])
        self.metrics_note = label("", "muted")
        metrics.addWidget(self.metrics_note)
        self.metrics["success"].setToolTip("Share of the last 20 practice flights that reached food.")
        layout.addLayout(metrics, 1)
        self.learning_plot = plot()
        self.learning_plot.setMinimumHeight(108)
        self.learning_plot.setTitle("Food found (%) over practice flights", color="#9fb0c4", size="10pt")
        self.empty_chart = pg.TextItem("Finish a flight to see your progress", anchor=(.5, .5), color="#94adc4")
        self.learning_plot.addItem(self.empty_chart, ignoreBounds=True)
        self.empty_chart.setPos(10, 50)
        self.learning_plot.setYRange(0, 100, padding=.05)
        self.learning_plot.showGrid(y=True, alpha=.15)
        self.learning_plot.getAxis("left").setTicks([[(0, "0%"), (50, "50%"), (100, "100%")]])
        self.learning_plot.setToolTip("Each dot shows how often the fly found food in a group of up to 20 practice flights.")
        self.learning_curve = self.learning_plot.plot(pen=pg.mkPen("#66bdc8", width=2), symbol="o", symbolSize=4, symbolBrush="#8bced8")
        layout.addWidget(self.learning_plot, 3)
        test = QVBoxLayout()
        test.setSpacing(3)
        test.addWidget(label("40-flight comparison", "sectionTitle"))
        self.test_result = label("How much has the fly learned?", "mono")
        test.addWidget(self.test_result)
        self.test_note = label("Use Test 40 flights to compare your fly with a beginner in the same conditions.", "muted")
        self.test_note.setWordWrap(True)
        test.addWidget(self.test_note)
        controls = QHBoxLayout()
        self.reset_button = self.button("Reset learning", lambda: self.reset(False), "danger")
        self.new_button = self.button("New arena", lambda: self.reset(True))
        controls.addWidget(self.reset_button)
        controls.addWidget(self.new_button)
        test.addLayout(controls)
        layout.addLayout(test, 2)
        self.tabs.addTab(learning, "Learning progress")
        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels(["Flight", "Mode", "Result", "Moves", "Climbs", "Descents", "Flew over", "Bumps", "Gusts", "Reward"])
        self.table.horizontalHeaderItem(6).setToolTip("Did this flight pass over at least one obstacle?")
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.tabs.addTab(self.table, "Flight history")
        model = QTextBrowser()
        model.setHtml("""<h3>Try a flight</h3>
        <p>Pick <b>Follow</b> for a close view. Pause and click <b>Step</b> to see a single decision.
        <b>Learn</b> lets the fly try new moves and remember the results. <b>Watch only</b> shows
        what it already knows. <b>Practice 200 flights</b> runs a fast training session.</p>
        <p>Read the purple bar to see what the fly chose. The fly prefers moves it expects will
        earn more reward. In practice it sometimes tries another move to learn what happens.</p>
        <h3>Wind can change a move</h3>
        <p>The direction is where the air goes. If the fly chooses to climb and a gust blows east,
        it may move east instead. A column can stop the push. The fly learns from where it ends up.
        Wind has a greater effect higher in the arena. From the lowest to highest level, the chance
        of a push rises from 8% to 17% in a breeze and from 16% to 34% in strong wind.
        A push in the chosen direction does not count as a diversion.</p>
        <h3>Flying through the arena</h3>
        <p>The fly moves through four altitude levels, from L1 near the floor to L4 near the ceiling.
        It can climb over low obstacles and steer around taller columns. To collect food it must reach
        the target’s horizontal position and altitude. A flight ends after a find or 90 moves.</p>
        <p><b>Reading the map.</b> Grey cells are blocked at the current altitude. Teal cells mark obstacles
        below the fly. A hollow green target is on another level. The purple dot marks the fly.
        The dashed lines show how far the fly can go before it meets a surface. An orange X marks a column too tall to fly over.</p>
        <p><b>Flight decisions.</b> The bars show scores for north, east, south, west, up and down.
        Violet marks the selected action. Blocked directions include the floor, ceiling, walls and obstacles.
        The flight history records how often wind changed the plan and whether the fly passed over an obstacle.</p>
        <h3>Brain activity and learning</h3>
        <p><b>Real brain map.</b> This is a flat projection of 130,054,535 synapse records from FlyWire v783.
        A synapse is a place where one cell communicates with another. The optic lobes at the sides help process vision.
        Hover for region names. Regions can overlap in this view. Click an active area to select the cell with the
        most nearby output sites. Gold marks its sites, not the shape of the whole cell.</p>
        <p><b>Simulated activity.</b> Teal means a negative signal and violet means a positive signal.
        The simulation assigns eight cells to each possible direction. A positive signal adds a little
        to that move’s score. A negative signal subtracts a little. These direction assignments are
        part of the game. They are not biological labels. The line shows the selected cell over time.
        In the chart underneath, each row is one cell and each column is a move. Newer moves are on the right.</p>
        <p>The 48 neuron IDs and 307 weighted connections come from a selected FlyWire v783 circuit.
        Simulated inputs include food direction and height, distance, six contact sensors and the previous reward.
        Use Cell connections to see the wiring. The original cell ID appears in Explore map.</p>
        <p><b>Q-learning with experience replay.</b> The action values learn from reaching food, making progress,
        and colliding. Each trial’s decisions are replayed in reverse so later rewards can influence earlier moves.
        A small signal from the fixed recurrent circuit also affects the choice. Exploration falls with practice.</p>
        <p><b>Benchmark.</b> A beginner and your fly each try the same 40 starting positions, food sites and wind settings with learning turned off.
        The overflight count includes each successful flight that crossed at least one obstacle, once per flight.
        Watch only also leaves learning unchanged. This experiment measures performance in the current layout.</p>
        <p><b>Saving.</b> Learning stays on this computer in local/flight.json by default.
        A new arena or reset clears the current learning after confirmation.</p>""")
        self.tabs.addTab(model, "How it works")
        return self.tabs

    def build_menu(self):
        experiment = self.menuBar().addMenu("Experiment")
        for text, shortcut, callback in [("Pause / Resume", "Space", self.toggle),
                ("Single step", "N", self.single_step), ("Practice 200 flights", "Ctrl+T", self.train),
                ("Test 40 flights", "Ctrl+B", self.benchmark), ("Save learning", "Ctrl+S", self.save)]:
            action = QAction(text, self)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(callback)
            experiment.addAction(action)
        help_menu = self.menuBar().addMenu("Help")
        model = QAction("How it works", self)
        model.triggered.connect(lambda: self.tabs.setCurrentIndex(2))
        help_menu.addAction(model)

    def begin(self):
        learning = self.mode == "Learn"
        if learning:
            self.live_trial = self.agent.episodes + 1
            seed = 100 + self.agent.episodes
        else:
            self.observation_count += 1
            self.live_trial = self.observation_count
            seed = f"observe:{self.observation_count}"
        self.episode = Episode(self.arena, self.agent, seed=seed, learning=learning)
        self.pose = np.array([self.episode.x-6., 6.-self.episode.z, self.episode.h, 0., 0.])
        self.from_pose = self.pose.copy()
        self.target_pose = self.pose.copy()
        self.steps_clock = self.hold = 0.

    def remember_decision(self, episode):
        self.activity_history.append(episode.brain.activity.copy())
        if episode.learning:
            self.dirty = True
            if self.benchmark_snapshot is not None:
                # The last measurement stays visible and is labelled with its
                # practice count as soon as another Q-value changes.
                self.show_benchmark(*self.benchmark_snapshot, current=False)
                self.benchmark_snapshot = None

    def advance(self):
        if self.episode.done:
            self.begin()
            return
        self.from_pose = self.pose.copy()
        self.episode.step()
        angle = [0, -90, 180, 90][self.episode.actual_action] if self.episode.actual_action < 4 else self.from_pose[3]
        while angle-self.from_pose[3] > 180:
            angle -= 360
        while angle-self.from_pose[3] < -180:
            angle += 360
        self.target_pose = np.array([self.episode.x-6., 6.-self.episode.z, self.episode.h, angle, 0.])
        self.remember_decision(self.episode)
        if self.episode.done:
            self.hold = 1.
            self.record_trial(self.episode)
            if self.episode.learning:
                self.save()

    def tick(self):
        now = time.perf_counter()
        dt = min(.08, now-self.last_frame)
        self.last_frame = now
        self.fps_frames += 1
        if now-self.fps_clock >= 1:
            self.viewport.fps = self.fps_frames/(now-self.fps_clock)
            self.fps_frames = 0
            self.fps_clock = now
        if self.playing and not self.busy and not self.isMinimized():
            delta = dt*[.5, 1, 2, 4][self.speed_box.currentIndex()]
            self.sim_time += delta
            self.steps_clock += delta
            if self.episode.done:
                self.hold -= delta
                if self.hold <= 0:
                    self.begin()
            elif self.steps_clock >= .26:
                self.pose = self.target_pose.copy()
                self.advance()
                self.steps_clock = 0
            t = min(1., self.steps_clock/.26)
            smooth = t*t*(3-2*t)
            self.pose = self.from_pose+(self.target_pose-self.from_pose)*smooth
            self.pose[4] = 26 * (self.target_pose[2]-self.from_pose[2]) * math.sin(math.pi*t)
        self.viewport.update_episode(self.episode, self.pose, self.sim_time)
        if now-self.last_ui >= .12:
            self.update_ui()
            self.last_ui = now

    def toggle(self):
        if not self.busy:
            self.playing = not self.playing
            if not self.playing:
                # Finish the current visual move so the paused view, sensors
                # and decision history all refer to the same grid position.
                self.pose = self.target_pose.copy()
                self.from_pose = self.pose.copy()
                self.viewport.update_episode(self.episode, self.pose, self.sim_time)
            self.update_ui()

    def single_step(self):
        if not self.busy:
            self.playing = False
            self.advance()
            self.pose = self.target_pose.copy()
            self.steps_clock = .26
            self.update_ui()

    def change_wind(self):
        if self.busy:
            return
        self.arena.wind = self.wind_box.currentIndex()
        self.arena.wind_direction = self.direction_box.currentIndex()
        self.direction_box.setEnabled(bool(self.arena.wind))
        self.episode.observe()
        if not self.episode.steps:
            self.episode.action_values = self.agent.scores(self.episode.key, self.episode.brain)
        self.benchmark_snapshot = None
        self.test_result.setText("Wind changed")
        self.test_note.setText("Run a new test to see how the fly handles these conditions.")
        self.test_note.setToolTip("")
        self.dirty = True
        if self.save():
            message = "Wind is off. Your fly keeps its learning."
            if self.arena.wind:
                direction = ACTIONS[self.arena.wind_direction][0].lower()
                message = f"Wind blows {direction}. Gusts are stronger higher up. Your fly keeps its learning."
            self.statusBar().showMessage(message, 6000)
        self.update_ui()

    def change_mode(self, index):
        if not self.busy:
            self.mode = "Learn" if index == 0 else "Observe"
            self.begin()
            self.update_ui()

    def select_neuron(self, value):
        self.brain_graph.index = value-1
        self.update_ui()

    def update_ui(self):
        e = self.episode
        self.state_badge.setText("PRACTISING" if self.busy and self.job == "train" else "TESTING" if self.busy else "PAUSED" if not self.playing else "LEARNING" if self.mode == "Learn" else "WATCHING")
        self.play_button.setText("Pause" if self.playing else "Run")
        self.step_button.setEnabled(not self.busy and not self.playing)
        self.flight_info.show_episode(e, self.live_trial)
        i = self.neuron_box.value()-1
        self.brain_graph.values = e.brain.activity
        if self.brain_view.currentIndex() == 0:
            self.brain_map.set_activity(e.brain.activity, i)
        else:
            self.brain_graph.update()
        data = self.brain_map.data
        area = data.names[data.primary[i]]
        val = e.brain.activity[i]
        self.neuron_value.setText(f"Signal {val:+.2f}")
        color = "#67dacf" if val < 0 else "#cfa9ff"
        if self.neuron_value.styleSheet() != "color: " + color:
            self.neuron_value.setStyleSheet("color: " + color)
        direction = ACTIONS[i//8][0].lower()
        effect = "favours" if val > .04 else "discourages" if val < -.04 else "has little effect on"
        self.neuron_role.setText(f"This signal {effect} moving {direction} in the game.")
        detail = f"Cell {i+1}   ·   FlyWire ID {NODE_IDS[i]}   ·   {data.output_count[i]:,} mapped outputs   ·   Largest group in {area.lower()}"
        self.neuron_box.setToolTip(detail)
        if self.brain_dialog is not None and self.brain_dialog.isVisible():
            self.large_map.set_activity(e.brain.activity, i)
            self.large_detail.setText(detail + f"   ·   Simulated signal {val:+.2f}")
        history = np.asarray(self.activity_history)
        if len(history):
            self.neuron_curve.setData(np.arange(len(history)), history[:, i])
            padded = np.zeros((120, 48))
            padded[-len(history):] = history
            self.heat_image.setImage(padded, autoLevels=False, levels=(-1, 1))
        else:
            self.neuron_curve.clear()
            self.heat_image.clear()
        tail = self.agent.history[-20:]
        wins = sum(r["success"] for r in tail)
        self.metrics["trials"].setText(f"{self.agent.episodes:,}")
        self.metrics["success"].setText(f"{wins/len(tail):.0%}" if tail else "—")
        hits = sum(r["hits"] for r in tail)/len(tail) if tail else 0
        exploration = self.agent.epsilon if e.learning else 0
        self.metrics_note.setText(f"{hits:.1f} bumps per flight" if tail else "No flights yet")
        self.metrics_note.setToolTip(f"Based on up to 20 recent practice flights.\nChance of trying a random move now: {exploration:.0%}.")
        if self.last_chart_episode == self.agent.episodes:
            return
        self.last_chart_episode = self.agent.episodes
        points = []
        offset = self.agent.episodes-len(self.agent.history)
        for start in range((-offset) % 20, len(self.agent.history), 20):
            block = self.agent.history[start:start+20]
            points.append((offset+start+len(block), sum(r["success"] for r in block)*100/len(block)))
        self.empty_chart.setVisible(not points)
        low = max(0, offset)
        self.learning_plot.setXRange(low, max(low+20, self.agent.episodes), padding=.04)
        self.learning_curve.setData([p[0] for p in points], [p[1] for p in points])

    def record_trial(self, e):
        values = (self.live_trial, "LEARN" if e.learning else "OBSERVE",
                  "FOOD" if e.success else "TIMEOUT", e.steps, e.climbs, e.descents,
                  "YES" if e.overflights else "NO", e.hits, e.gusts, f"{e.total_reward:+.2f}")
        if self.table.rowCount() >= 60:
            self.table.removeRow(59)
        self.table.insertRow(0)
        for col, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if col == 2:
                item.setForeground(QColor("#77d5b9" if value == "FOOD" else "#d2aa84"))
            self.table.setItem(0, col, item)

    def save(self):
        try:
            if self.load_warning is not None and self.state_path.exists():
                backup = self.state_path.with_name(f"{self.state_path.name}.{time.time_ns()}.bak")
                shutil.copyfile(self.state_path, backup)
                self.load_warning = None
            save_state(self.state_path, self.arena, self.agent)
        except (OSError, ValueError) as exc:
            self.statusBar().showMessage(f"Could not save learning: {exc}")
            return False
        self.dirty = False
        self.statusBar().showMessage(f"Saved locally · {self.agent.episodes} practice flights · {self.state_path.name}", 6000)
        return True

    def set_busy(self, busy):
        self.busy = busy
        for w in [self.play_button, self.mode_box, self.speed_box, self.train_button,
                  self.test_button, self.reset_button, self.new_button, self.wind_box]:
            w.setEnabled(not busy)
        self.direction_box.setEnabled(not busy and bool(self.arena.wind))
        self.cancel_button.setVisible(busy)
        self.progress.setVisible(busy)
        self.update_ui()

    def train(self):
        if self.busy:
            return
        self.job = "train"
        self.job_count = 0
        self.was_playing = self.playing
        self.cancelled = False
        self.progress.setRange(0, 200)
        self.progress.setValue(0)
        self.set_busy(True)
        QTimer.singleShot(0, self.job_tick)

    def benchmark(self):
        if self.busy:
            return
        self.job = "benchmark"
        self.job_count = 0
        self.was_playing = self.playing
        self.cancelled = False
        self.control = Learner()
        self.frozen_agent = Learner.restore(self.agent.serialize())
        self.test_results = [[], []]
        self.progress.setRange(0, 80)
        self.progress.setValue(0)
        self.set_busy(True)
        QTimer.singleShot(0, self.job_tick)

    def job_tick(self):
        if self.closing or self.job is None:
            return
        try:
            if self.cancelled:
                self.finish_job(cancelled=True)
                return
            for _ in range(5):
                if self.job == "train":
                    self.live_trial = self.agent.episodes + 1
                    self.episode = Episode(self.arena, self.agent, seed=100 + self.agent.episodes)
                    while not self.episode.done:
                        self.episode.step()
                        self.remember_decision(self.episode)
                    self.record_trial(self.episode)
                else:
                    group, i = divmod(self.job_count, 40)
                    agent = self.control if group == 0 else self.frozen_agent
                    e = run_episode(self.arena, agent, seed=f"evaluation:{i}", learning=False, goal_index=i % 4)
                    self.test_results[group].append(e)
                self.job_count += 1
                if self.job_count >= (200 if self.job == "train" else 80):
                    break
            self.progress.setValue(self.job_count)
            if self.job == "train":
                yaw = [0, -90, 180, 90][self.episode.actual_action] if self.episode.actual_action < 4 else self.pose[3]
                self.pose = np.array([self.episode.x-6., 6.-self.episode.z, self.episode.h, yaw, 0.])
            if self.job_count >= (200 if self.job == "train" else 80):
                self.finish_job()
            else:
                QTimer.singleShot(1, self.job_tick)
        except Exception as exc:
            self.finish_job(cancelled=True)
            QMessageBox.warning(self, "Experiment interrupted", str(exc))

    def show_benchmark(self, baseline, result, trial, current):
        label = "Your fly" if current else f"Flight {trial}"
        self.test_result.setText(f"Beginner     {baseline['rate']:5.1%} food found\n{label:<13}{result['rate']:5.1%} food found")
        collisions = round(result["hits"] * result["count"])
        hit_label = "collision" if collisions == 1 else "collisions"
        self.test_note.setText(f"{result['wins']}/{result['count']} finds · {result['crossings']} over obstacles\n"
                               f"{result['steps']:.1f} moves/flight · {collisions} total {hit_label}")
        self.test_note.setToolTip("Flights over obstacles count successful trials that crossed at least one obstacle.")

    def finish_job(self, cancelled=False):
        job = self.job
        saved = True
        if job == "train":
            if self.job_count:
                saved = self.save()
                self.begin()
        elif not cancelled:
            baseline, current = [summarize(result) for result in self.test_results]
            self.benchmark_snapshot = baseline, current, self.agent.episodes
            self.show_benchmark(*self.benchmark_snapshot, current=True)
        self.job = None
        self.playing = self.was_playing
        self.last_frame = time.perf_counter()
        self.set_busy(False)
        if saved:
            message = "Practice" if job == "train" else "Flight test"
            message += " cancelled." if cancelled else " complete."
            if job == "train" and self.job_count:
                message += f" Saved {self.job_count} practice flights."
            self.statusBar().showMessage(message, 10000)

    def cancel_job(self):
        self.cancelled = True

    def reset(self, new_arena=False):
        if self.busy:
            return
        was_playing, self.playing = self.playing, False
        answer = QMessageBox.question(self, "Start a fresh experiment?", "Change the obstacle layout and clear this experiment’s learned values?" if new_arena else "Clear learned values and practice history for the current arena?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        self.playing = was_playing
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.arena = Arena((self.arena.seed+1) % 10**9 if new_arena else self.arena.seed,
                           self.arena.wind, self.arena.wind_direction)
        self.agent = Learner()
        self.observation_count = 0
        self.benchmark_snapshot = None
        self.last_chart_episode = None
        self.dirty = True
        self.activity_history.clear()
        self.table.setRowCount(0)
        self.viewport.set_arena(self.arena)
        self.test_result.setText("How much has the fly learned?")
        self.test_note.setText("Use Test 40 flights to compare your fly with a beginner in the same conditions.")
        self.begin()
        self.save()
        self.update_ui()

    def closeEvent(self, event):
        self.timer.stop()
        self.closing = True
        self.cancelled = True
        if self.dirty and not self.save():
            answer = QMessageBox.warning(
                self, "Learning could not be saved",
                "Your latest progress is still in memory. Close without saving?",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Discard:
                self.closing = False
                if self.busy:
                    self.finish_job(cancelled=True)
                self.timer.start()
                event.ignore()
                return
        event.accept()
