# Thành phần bên thứ ba

Các bản phát hành có kèm những thành phần sau, mỗi thành phần theo giấy phép riêng của nó:

| Thành phần | Dùng ở | Giấy phép |
|---|---|---|
| [Python](https://www.python.org) | cả ba | PSF |
| [Qt](https://www.qt.io) / [PySide6](https://doc.qt.io/qtforpython-6/) | cả ba | LGPL-3.0 (liên kết động; thư viện nằm trong `_internal/PySide6`, thay được) |
| Qt WebEngine (Chromium) | cả ba | LGPL-3.0, BSD và các giấy phép của [Chromium](https://doc.qt.io/qt-6/qtwebengine-licensing.html) |
| [PyMuPDF / MuPDF](https://github.com/pymupdf/PyMuPDF) | Paper Reader | AGPL-3.0 |
| [KaTeX](https://katex.org), [marked](https://marked.js.org) | cả ba | MIT |
| [DOMPurify](https://github.com/cure53/DOMPurify) | cả ba | Apache-2.0 / MPL-2.0 |
| [httpx](https://www.python-httpx.org) | Paper Reader, CP Judge | BSD-3-Clause |
| [Beautiful Soup](https://www.crummy.com/software/BeautifulSoup/), [markdownify](https://github.com/matthewwithanm/python-markdownify) | CP Judge | MIT |
| [pydantic](https://docs.pydantic.dev), [tomli-w](https://github.com/hukkin/tomli-w) | Quiz Judge, CP Judge | MIT |

Bản đóng gói được tạo bằng PyInstaller (GPL-2.0 kèm ngoại lệ cho bootloader), AppImage (MIT) và Inno Setup.
