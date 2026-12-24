"""Dựng bản phát hành của một app cho hệ điều hành đang chạy.

    python packaging/build.py quiz-judge            # Linux → out/Quiz-Judge-<ver>-x86_64.AppImage
                                                    # Windows → out/Quiz-Judge-<ver>-windows-x64-setup.exe
Cần: PyInstaller và các thư viện của app; Linux cần appimagetool (APPIMAGETOOL=…), Windows cần Inno Setup 6.
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import tomllib
from pathlib import Path

from apps import APPS

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "packaging"
OUT = ROOT / "out"
WIN = sys.platform == "win32"


def render_icons(svg: Path, work: Path, app: str) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QBuffer, Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    _app = QGuiApplication.instance() or QGuiApplication([])
    r = QSvgRenderer(str(svg))
    pngs = {}
    for s in (16, 24, 32, 48, 64, 128, 256):
        img = QImage(s, s, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        r.render(p)
        p.end()
        buf = QBuffer()
        buf.open(QBuffer.WriteOnly)
        img.save(buf, "PNG")
        pngs[s] = bytes(buf.data())
    (work / f"{app}.png").write_bytes(pngs[256])
    head, body = struct.pack("<HHH", 0, 1, len(pngs)), b""
    offset = 6 + 16 * len(pngs)
    for s, data in pngs.items():
        head += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    (work / f"{app}.ico").write_bytes(head + body)


def desktop_entry(app: str) -> str:
    a = APPS[app]
    lines = ["[Desktop Entry]", "Type=Application", "Version=1.0", f"Name={a['name']}", f"GenericName={a['generic']}",
             f"Comment={a['comment']}", f"Keywords={a['keywords']}", f"Exec={app} %U", f"Icon={app}", "Terminal=false",
             "StartupNotify=true", f"StartupWMClass={app}", f"Categories={a['categories']}"]
    if a["mime"]:
        lines.append(f"MimeType={a['mime']}")
    return "\n".join(lines) + "\n"


def app_run(app: str) -> str:
    cli = APPS[app]["cli"]
    # `X.AppImage qj …` chạy lệnh dòng lệnh đi kèm
    pick = f'if [ "${{1:-}}" = "{cli[0]}" ]; then shift; exec "$HERE/usr/lib/{app}/{cli[0]}" "$@"; fi\n' if cli else ""
    return f'#!/bin/sh\nHERE="$(dirname "$(readlink -f "$0")")"\n{pick}exec "$HERE/usr/lib/{app}/{app}" "$@"\n'


def appimage(app: str, version: str, dist: Path, work: Path) -> Path:
    d = work / "AppDir"
    shutil.rmtree(d, ignore_errors=True)
    (d / "usr" / "lib").mkdir(parents=True)
    shutil.move(dist / app, d / "usr" / "lib" / app)
    (d / f"{app}.desktop").write_text(desktop_entry(app), encoding="utf-8")
    shutil.copy(work / f"{app}.png", d / f"{app}.png")
    (d / ".DirIcon").symlink_to(f"{app}.png")
    (d / "AppRun").write_text(app_run(app), encoding="utf-8")
    (d / "AppRun").chmod(0o755)
    shutil.copy(ROOT / app / "LICENSE", d / "LICENSE") if (ROOT / app / "LICENSE").is_file() else None
    out = OUT / f"{APPS[app]['name'].replace(' ', '-')}-{version}-x86_64.AppImage"
    env = {**os.environ, "ARCH": "x86_64", "APPIMAGE_EXTRACT_AND_RUN": "1"}
    subprocess.run([os.environ.get("APPIMAGETOOL", "appimagetool"), "--no-appstream", str(d), str(out)], check=True,
                   env=env)
    return out


def installer(app: str, version: str, dist: Path, work: Path) -> Path:
    a = APPS[app]
    iscc = shutil.which("ISCC") or r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    base = f"{a['name'].replace(' ', '-')}-{version}-windows-x64-setup"
    subprocess.run([iscc, "/Qp", f"/DApp={app}", f"/DAppName={a['name']}", f"/DVersion={version}",
                    f"/DSrc={dist / app}", f"/DIcon={work / (app + '.ico')}", f"/DOut={OUT}", f"/DBase={base}",
                    str(HERE / "windows.iss")], check=True)
    return OUT / f"{base}.exe"


def main() -> None:
    app = sys.argv[1]
    version = tomllib.loads((ROOT / app / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    build = Path(os.environ.get("BUILD_DIR", ROOT / "build")) / app
    work, dist = build / "work", build / "dist"
    work.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True)
    render_icons(ROOT / app / "src" / APPS[app]["module"] / "assets" / "icon.svg", work, app)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--workpath",
                    str(work / "pyi"), "--distpath", str(dist), str(HERE / "app.spec")], check=True,
                   env={**os.environ, "APP": app, "APP_WORK": str(work)})
    out = (installer if WIN else appimage)(app, version, dist, work)
    print(f"{out}  {out.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
