#!/usr/bin/env python3
"""Launch Fly World's native Python/Qt desktop window."""
import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
ROOT = Path(__file__).resolve().parent


def prepare_qt():
    """Let Qt find its plugins when macOS hides the files inside .venv.

    Qt skips hidden files. On some Macs the files in .venv are marked hidden
    again moments after the mark is removed, so give Qt visible links instead.
    """
    if sys.platform != "darwin" or Path(sys.prefix).resolve() != ROOT / ".venv":
        return
    from PySide6.QtCore import QCoreApplication, QLibraryInfo
    plugins = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)).resolve()
    if not plugins.is_relative_to(ROOT / ".venv"):
        return
    links = ROOT / "local" / "qt-plugins"
    wanted = {links / plugin.relative_to(plugins): plugin for plugin in plugins.rglob("*.dylib")}
    if links.is_dir():
        for link in links.rglob("*.dylib"):
            if link.is_symlink() and link not in wanted:
                link.unlink(missing_ok=True)
    for link, plugin in wanted.items():
        if link.is_symlink() and link.readlink() == plugin:
            continue
        link.parent.mkdir(parents=True, exist_ok=True)
        link.unlink(missing_ok=True)
        link.symlink_to(plugin)
    QCoreApplication.setLibraryPaths([str(links)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-path", type=Path, default=ROOT / "local" / "flight.json")
    parser.add_argument("--paused", action="store_true", help="Open with the simulation paused")
    args = parser.parse_args()
    prepare_qt()
    from PySide6.QtGui import QIcon, QSurfaceFormat
    from PySide6.QtWidgets import QApplication
    import pyqtgraph as pg
    from native.theme import STYLE
    from native.window import FlyWindow

    fmt = QSurfaceFormat()
    fmt.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
    fmt.setVersion(2, 1)
    fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.NoProfile)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Fly World")
    app.setOrganizationName("Fly World Local")
    app.setWindowIcon(QIcon(str(ROOT / "native" / "fly.svg")))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    pg.setConfigOptions(antialias=True, background="#0d141e", foreground="#91a4bc", imageAxisOrder="col-major")
    window = FlyWindow(args.state_path)
    screen = app.primaryScreen().availableGeometry()
    window.resize(min(1440, screen.width()-40), min(940, screen.height()-60))
    if args.paused:
        window.playing = False
        window.update_ui()
    window.show()
    window.raise_()
    window.activateWindow()
    sys.exit(app.exec())


if __name__ == "__main__":
    python = ROOT / ".venv" / "bin" / "python"
    if python.exists() and Path(sys.prefix).resolve() != ROOT / ".venv":
        os.execv(str(python), [str(python), str(ROOT / "fly_world.py"), *sys.argv[1:]])
    main()
