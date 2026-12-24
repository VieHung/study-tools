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


def slim(toc):
    """Bỏ file gỡ lỗi, DevTools, ngôn ngữ không dùng của Chromium và mô hình bố cục của pymupdf (~110 MB)."""
    return [t for t in toc if not DROP.search(t[0].replace("\\", "/")) and not LOCALE.search(t[0].replace("\\", "/"))]


parts = []
targets = [(app, A["entry"], True)] + ([(A["cli"][0], A["cli"][1], False)] if A["cli"] else [])
for name, target, gui in targets:
    a = Analysis([script(name, target, gui)], pathex=[str(src), str(HERE)], datas=datas if gui else [],
                 hiddenimports=hidden if gui else STDLIB, excludes=excludes if gui else excludes + ["PySide6"],
                 noarchive=False)
    exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=name, console=not gui, icon=icon, upx=False)
    parts += [exe, slim(a.binaries), slim(a.datas)]
COLLECT(*parts, name=app, upx=False)
