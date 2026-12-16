"""Exercise Fly World's own Qt widgets against an isolated disposable state file."""
import sys
import tempfile
import time
from pathlib import Path

from fly_world import prepare_qt

prepare_qt()
from PySide6.QtCore import Qt
from PySide6.QtGui import QSurfaceFormat
from PySide6.QtWidgets import QApplication
import pyqtgraph as pg
from native.window import FlyWindow
from native.theme import STYLE
from native.model import ACTIONS, LEVELS, evaluate


def wait_for(predicate, seconds=15):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(.01)
    raise TimeoutError("Timed out while checking the simulation window")


def capture(window, name):
    if len(sys.argv) > 1:
        image = window.grab()
        assert image.scaledToWidth(window.width(), Qt.TransformationMode.SmoothTransformation).save(
            str(Path(sys.argv[1]) / (name + ".png")))


if __name__ == "__main__":
    fmt = QSurfaceFormat()
    fmt.setVersion(2, 1)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    pg.setConfigOptions(antialias=True, background="#0d141e", foreground="#91a4bc", imageAxisOrder="col-major")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "test.json"
        win = FlyWindow(path)
        win.resize(1320, 850)
        win.playing = False
        win.show()
        wait_for(lambda: win.viewport.frame_number > 3)
        assert win.viewport.isValid(), "OpenGL context failed to start"
        print("Window", win.size(), "screen", app.primaryScreen().availableGeometry(), "view", win.viewport.size(), flush=True)
        capture(win, "fw-start")
        atlas = win.brain_map.data
        assert atlas.total == 130054535 and (atlas.output_count > 0).all()
        assert not win.brain_map.image.isNull()
        assert len(win.episode.action_values) == len(ACTIONS) == 6
        assert len(win.episode.food) == 3 and win.viewport.pose[2] == win.episode.h
        win.neuron_box.setValue(23)
        win.train_button.click()
        wait_for(lambda: not win.busy)
        assert win.agent.episodes == 200
        win.test_button.click()
        wait_for(lambda: not win.busy)
        assert win.agent.episodes == 200 and "%" in win.test_result.text()
        assert win.benchmark_snapshot[1] == evaluate(win.arena, win.agent)
        assert win.benchmark_snapshot[1]["crossings"] > 0
        print(win.test_result.text(), win.test_note.text(), flush=True)
        win.mode_box.setCurrentIndex(1)
        start = win.episode.h
        win.step_button.click()
        assert win.episode.steps == 1
        win.play_button.click()
        # Observe an actual learned route from a low start. Check its
        # animation between levels, then stop directly above an obstacle.
        wait_for(lambda: start < win.viewport.pose[2] < start+1)
        assert win.viewport.pose[4] > 0
        wait_for(lambda: win.episode.overflights or win.episode.done)
        win.play_button.click()
        e = win.episode
        assert e.overflights and start < e.h < LEVELS
        assert e.h >= win.arena.blocks[e.x, e.z]
        assert tuple(win.viewport.pose[:3]) == (e.x-6, 6-e.z, e.h)
        assert win.viewport.pose[4] == 0
        assert win.agent.episodes == 200 and len(win.activity_history) == 120
        app.processEvents()
        capture(win, "fw-trained")
        for camera in ("Overhead", "Follow"):
            win.camera_box.setCurrentText(camera)
            frame = win.viewport.frame_number
            wait_for(lambda: win.viewport.frame_number > frame+1)
            app.processEvents()
            capture(win, "fw-" + camera.lower())
        win.play_button.click()
        wait_for(lambda: win.viewport.pose[4] < 0)
        wait_for(lambda: e.done)
        win.play_button.click()
        assert e.success and e.descents and e.position == e.food
        print("Observed flight", e.climbs, "climbs,", e.descents, "descents,",
              e.overflights, "moves over obstacles", flush=True)
        win.camera_box.setCurrentText("Orbit")
        win.wind_box.setCurrentIndex(2)
        win.direction_box.setCurrentIndex(3)
        assert win.arena.wind == 2 and win.arena.wind_direction == 3
        assert win.benchmark_snapshot is None
        win.play_button.click()
        wait_for(lambda: win.episode.gust)
        win.play_button.click()
        assert win.episode.actual_action == 3
        assert win.episode.action != win.episode.actual_action
        app.processEvents()
        capture(win, "fw-wind")
        win.enlarge_brain()
        app.processEvents()
        assert win.large_map.index == 22
        win.large_map.selected.emit(6)
        assert win.neuron_box.value() == 7
        app.processEvents()
        capture(win.brain_dialog, "fw-atlas")
        win.brain_dialog.close()
        win.brain_view.setCurrentIndex(1)
        win.resize(1020, 720)
        app.processEvents()
        capture(win, "fw-small")
        win.test_button.click()
        assert not win.direction_box.isEnabled() and not win.wind_box.isEnabled()
        wait_for(lambda: not win.busy)
        assert win.benchmark_snapshot[1] == evaluate(win.arena, win.agent)
        win.brain_view.setCurrentIndex(0)
        win.wind_box.setCurrentIndex(1)
        win.direction_box.setCurrentIndex(1)
        assert win.benchmark_snapshot is None
        win.wind_box.setCurrentIndex(0)
        assert not win.direction_box.isEnabled()
        win.wind_box.setCurrentIndex(2)
        win.direction_box.setCurrentIndex(3)
        win.close()
        reopened = FlyWindow(path)
        assert reopened.wind_box.currentIndex() == 2 and reopened.direction_box.currentIndex() == 3
        assert reopened.agent.episodes == 200
        assert reopened.agent.q == win.agent.q
        reopened.close()
        print("Native desktop check passed", flush=True)
