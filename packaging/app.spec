# Dùng qua packaging/build.py (biến môi trường APP chọn app). Kết quả: dist/<app>/ gồm app GUI và lệnh CLI đi kèm.
import os
import re
import sys
from pathlib import Path

HERE = Path(SPECPATH)
sys.path.insert(0, str(HERE))
from apps import APPS

app = os.environ["APP"]
A = APPS[app]
root = HERE.parent / app
src = root / "src"
work = Path(os.environ["APP_WORK"])
icon = str(work / f"{app}.ico")

datas = [(str(src / A["module"] / "assets"), f"{A['module']}/assets")]
for f in (src / A["module"]).glob("*.md"):
    datas.append((str(f), A["module"]))
for e in A["extra"]:
    # skill đi trong claude/.claude/skills để Claude Code tự nhận khi app gọi với --add-dir <bundle>/claude
    datas.append((str(root / e), "claude/.claude/skills" if e == "skills" else e))

hidden = ["PySide6.QtSvg", "PySide6.QtPrintSupport", "selftest"]
# onnxruntime, numpy…: pymupdf chỉ cần cho tính năng phân tích bố cục mà app không dùng
excludes = ["tkinter", "PIL", "numpy", "IPython", "pytest", "onnxruntime", "networkx", "yaml", "pymupdf4llm",
            "pymupdf.layout", "google.protobuf", "flatbuffers"]


def script(name, target, gui):
    mod, fn = target.split(":")
    f = work / f"{name}_main.py"
    lines = ["import sys"]
    if gui:
        lines += ['if "--self-test" in sys.argv:', "    import selftest", f'    selftest.install("{app}")']
    lines += [f"from {mod} import {fn}", f"sys.exit({fn}())"]
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(f)


# `cpj run-python` chạy gen.py / checker.py khi máy không có Python → kèm các module chuẩn hay dùng
STDLIB = ["argparse", "array", "bisect", "cmath", "collections", "copy", "dataclasses", "datetime", "decimal", "enum",
          "fractions", "functools", "heapq", "io", "itertools", "json", "math", "operator", "os", "pathlib", "queue",
          "random", "re", "runpy", "secrets", "statistics", "string", "struct", "textwrap", "time", "typing"]

DROP = re.compile(r"(\.debug\.(pak|bin)|pymupdf/layout/.*|qtwebengine_devtools_resources\.pak|/translations/(?!qtwebengine_locales/).*)$")
LOCALE = re.compile(r"qtwebengine_locales/(?!(vi|en-US)\.pak$)")


# AppImage: không gói các thư viện phải khớp với driver đồ hoạ / desktop của máy (gói bản cũ là hỏng trên distro mới):
# danh sách chuẩn của AppImage (pkg2appimage/excludelist) + bộ GLib/GTK/Wayland (plugin GTK của Qt dùng GTK của máy,
# máy không có thì Qt tự bỏ qua).
HOST_LIBS = re.compile(r"""^lib(
    stdc\+\+|gcc_s|GL|EGL|GLX|GLdispatch|OpenGL|drm|glapi|gbm|xcb|X11|X11-xcb|xcb-dri[23]|asound|jack|pipewire-0\.3|
    fontconfig|freetype|harfbuzz|fribidi|com_err|expat|gpg-error|ICE|SM|usb-1\.0|uuid|z|gmp|
    wayland-(client|server|cursor|egl)|
    (glib|gobject|gio|gmodule|gthread)-2\.0|mount|blkid|selinux|pcre2-8|
    gtk-3|gdk-3|gdk_pixbuf-2\.0|pango.*|cairo.*|pixman-1|atk.*|atspi|epoxy|thai|datrie|graphite2
    )\.so""", re.X)


def slim(toc):
    """Bỏ file gỡ lỗi, DevTools, ngôn ngữ không dùng của Chromium và mô hình bố cục của pymupdf (~110 MB)."""
    toc = [t for t in toc if not DROP.search(t[0].replace("\\", "/")) and not LOCALE.search(t[0].replace("\\", "/"))]
    return [t for t in toc if not (sys.platform == "linux" and HOST_LIBS.match(Path(t[0]).name))]


parts = []
targets = [(app, A["entry"], True)] + ([(A["cli"][0], A["cli"][1], False)] if A["cli"] else [])
for name, target, gui in targets:
    a = Analysis([script(name, target, gui)], pathex=[str(src), str(HERE)], datas=datas if gui else [],
                 hiddenimports=hidden if gui else STDLIB, excludes=excludes if gui else excludes + ["PySide6"],
                 noarchive=False)
    exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=name, console=not gui, icon=icon, upx=False)
    parts += [exe, slim(a.binaries), slim(a.datas)]
COLLECT(*parts, name=app, upx=False)
