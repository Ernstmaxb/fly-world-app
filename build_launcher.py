"""Rebuild the Finder launcher next to this project's directory on macOS."""
import plistlib
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory

from fly_world import ROOT, prepare_qt


def build_icon(destination):
    prepare_qt()
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(str(ROOT / "native" / "fly.svg"))
    if not renderer.isValid():
        raise ValueError("Invalid application icon")
    with TemporaryDirectory() as folder:
        icons = Path(folder) / "FlyWorld.iconset"
        icons.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale, suffix in ((1, ""), (2, "@2x")):
                pixels = size * scale
                icon = QImage(pixels, pixels, QImage.Format.Format_ARGB32_Premultiplied)
                icon.fill(0)
                with QPainter(icon) as painter:
                    renderer.render(painter)
                if not icon.save(str(icons / f"icon_{size}x{size}{suffix}.png")):
                    raise OSError("Could not write icon")
        subprocess.run(["/usr/bin/iconutil", "-c", "icns", str(icons),
                        "-o", str(destination)], check=True)


def build():
    contents = ROOT.parent / "Fly World.app" / "Contents"
    resources = contents / "Resources"
    executable = contents / "MacOS" / "FlyWorld"
    executable.parent.mkdir(exist_ok=True, parents=True)
    resources.mkdir(exist_ok=True, parents=True)
    build_icon(resources / "FlyWorld.icns")
    (contents / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleName": "Fly World",
        "CFBundleDisplayName": "Fly World",
        "CFBundleIdentifier": "local.max.flyworld",
        "CFBundleVersion": "1",
        "CFBundleShortVersionString": "1.0",
        "CFBundlePackageType": "APPL",
        "CFBundleIconFile": "FlyWorld.icns",
        "CFBundleExecutable": executable.name,
        "NSHighResolutionCapable": True,
        "LSMultipleInstancesProhibited": True,
    }))
    # Use this folder's real name, so a renamed or cloned copy still starts.
    project = f'project="${{0:A:h:h:h:h}}"/{shlex.quote(ROOT.name)}\n'
    executable.write_text('#!/bin/zsh -f\n' + project + '''\
if [[ ! -x "$project/.venv/bin/python" || ! -f "$project/fly_world.py" ]]; then
    /usr/bin/osascript -e 'display alert "Fly World could not start" message "Keep Fly World.app beside its project folder. If you renamed that folder, run build_launcher.py again. See README.md there to restore the Python environment."'
    exit 1
fi
cd "$project" || exit 1
mkdir -p local
exec "$project/.venv/bin/python" "$project/fly_world.py" "$@" >>local/launcher.log 2>&1
''')
    executable.chmod(0o755)
    print(contents.parent)


if __name__ == "__main__":
    build()
