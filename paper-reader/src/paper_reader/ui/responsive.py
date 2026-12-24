"""Giao diện co giãn theo cửa sổ: hàng nút tự xuống dòng, toolbar dồn mục thừa vào “⋯”, cột phụ tự gập.

File này giống hệt nhau ở Paper Reader, Quiz Judge và CP Judge (mỗi app đóng gói độc lập).
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QLayout, QMenu, QToolBar, QToolButton, QWidget, QWidgetAction


class FlowLayout(QLayout):
    """Xếp widget theo hàng ngang, hết chỗ thì xuống dòng — chiều rộng tối thiểu chỉ bằng widget rộng nhất."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 6, align_right: bool = False):
        super().__init__(parent)
        self._items: list = []
        self._right = align_right
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, w: int) -> int:  # noqa: N802
        return self._arrange(QRect(0, 0, w, 0), dry=True)

    def setGeometry(self, rect: QRect):  # noqa: N802
        super().setGeometry(rect)
        self._arrange(rect, dry=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        hints = [i.sizeHint() for i in self._items if not i.isEmpty()]
        m = self.contentsMargins()
        w = sum(h.width() for h in hints) + self.spacing() * max(0, len(hints) - 1)
        return QSize(w + m.left() + m.right(), max((h.height() for h in hints), default=0) + m.top() + m.bottom())

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for i in self._items:
            if not i.isEmpty():
                size = size.expandedTo(i.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _arrange(self, rect: QRect, dry: bool) -> int:
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        rows: list[tuple[list, int, int]] = []   # (các mục, tổng rộng, cao)
        row, width, height = [], 0, 0
        for it in self._items:
            if it.isEmpty():
                continue
            h = it.sizeHint()
            w = min(h.width(), max(r.width(), it.minimumSize().width()))
            if row and width + self.spacing() + w > r.width():
                rows.append((row, width, height))
                row, width, height = [], 0, 0
            width += (self.spacing() if row else 0) + w
            height = max(height, h.height())
            row.append((it, w, h.height()))
        if row:
            rows.append((row, width, height))
        y = r.y()
        for items, total, rh in rows:
            x = r.x() + (max(0, r.width() - total) if self._right else 0)
            for it, w, h in items:
                if not dry:
                    it.setGeometry(QRect(QPoint(x, y + (rh - h) // 2), QSize(w, h)))
                x += w + self.spacing()
            y += rh + self.spacing()
        return (y - self.spacing() if rows else y) - rect.y() + m.bottom()


class ToolbarOverflow(QObject):
    """Cửa sổ hẹp: chuyển các mục ưu tiên thấp của toolbar vào nút “⋯” (rộng ra thì trả lại đúng chỗ).

    `items`: (action, ưu tiên, menu). Ưu tiên nhỏ bị dồn trước, cùng ưu tiên thì dồn cả nhóm; action không có trong `items` luôn hiện.
    `menu`: QMenu nếu nút là menu xổ; False nếu mục chỉ để xem (nhãn) — ẩn hẳn, không đưa vào “⋯”.
    Action bị dồn vẫn nằm trong cửa sổ nên phím tắt vẫn chạy.
    """

    def __init__(self, bar: QToolBar, items: list[tuple[QAction, int, QMenu | bool | None]], before: QAction):
        super().__init__(bar)
        self.bar = bar
        self.items = items
        self.order = list(bar.actions())
        self.hidden: list[QAction] = []
        self._width: dict[QAction, int] = {}
        self._busy = False
        self.button = QToolButton()
        self.button.setText("⋯")
        self.button.setToolTip("Các nút khác")
        self.button.setPopupMode(QToolButton.InstantPopup)
        self.menu = QMenu(self.button)
        self.menu.aboutToShow.connect(self._fill_menu)
        self.button.setMenu(self.menu)
        self.more = bar.insertWidget(before, self.button)
        self.order.insert(self.order.index(before), self.more)
        self.more.setVisible(False)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.fit)
        bar.installEventFilter(self)

    def eventFilter(self, obj, ev):  # noqa: N802
        if ev.type() in (QEvent.Resize, QEvent.Show, QEvent.StyleChange, QEvent.FontChange):
            self.schedule()
        return False

    def schedule(self) -> None:
        """Gọi khi chữ trên toolbar đổi."""
        if not self._busy:
            self._timer.start()

    def _measure(self) -> int:
        """Chiều rộng cần để hiện đủ mọi mục (không tính nút ⋯)."""
        gap = max(0, self.bar.layout().spacing())
        for a, _p, _m in self.items:
            w = self.bar.widgetForAction(a) if a not in self.hidden else None
            if w is not None:
                self._width[a] = w.sizeHint().width() + gap
        total = self.bar.sizeHint().width() + sum(self._width.get(a, 0) for a in self.hidden)
        return total - (self.button.sizeHint().width() + gap if self.more.isVisible() else 0)

    def fit(self) -> None:
        if self._busy or not self.bar.isVisible():
            return
        self._busy = True
        try:
            need, avail = self._measure(), self.bar.width()
            hide: list[QAction] = []
            if need > avail:
                need += self.button.sizeHint().width() + max(0, self.bar.layout().spacing())
                last = None
                for a, p, _m in sorted(self.items, key=lambda t: t[1]):
                    if need <= avail and p != last:
                        break
                    last = p
                    hide.append(a)
                    need -= self._width.get(a, 0)
            if set(hide) != set(self.hidden):
                self._apply(hide)
        finally:
            self._busy = False

    def _apply(self, hide: list[QAction]) -> None:
        for a in hide:
            if a not in self.hidden:
                # action của widget không có phím tắt → chỉ cần ẩn; action thường mà ẩn thì mất phím tắt → gỡ ra
                a.setVisible(False) if isinstance(a, QWidgetAction) else self.bar.removeAction(a)
        for a in [x for x in self.order if x in self.hidden and x not in hide]:
            if isinstance(a, QWidgetAction):
                a.setVisible(True)
                continue
            present = set(self.bar.actions())
            nxt = next((b for b in self.order[self.order.index(a) + 1:] if b in present), None)
            self.bar.insertAction(nxt, a) if nxt is not None else self.bar.addAction(a)
        self.hidden = hide
        in_menu = {a for a, _p, m in self.items if m is not False}
        self.more.setVisible(any(a in in_menu for a in hide))
        self._tidy_separators()

    def _tidy_separators(self) -> None:
        shown = False   # đã có mục nào hiện kể từ vạch ngăn trước chưa
        for a in self.bar.actions():
            if a.isSeparator():
                a.setVisible(shown)
                shown = False
            elif a.isVisible():
                shown = True

    def _fill_menu(self) -> None:
        self.menu.clear()
        kind = {a: m for a, _p, m in self.items}
        for a in self.order:
            if a not in self.hidden or kind.get(a) is False:
                continue
            m = kind.get(a)
            self.menu.addMenu(m) if isinstance(m, QMenu) else self.menu.addAction(a)


class SidePanels(QObject):
    """Tự gập cột phụ khi cửa sổ hẹp và mở lại khi rộng ra.

    Rộng ≥ `wide`: mở được mọi cột; ≥ `mid`: một cột; hẹp hơn: mặc định không cột nào. Người dùng vẫn tự mở
    được một cột ở cửa sổ hẹp (cột kia gập lại). Cột người dùng tự đóng thì không bao giờ tự mở lại.
    """

    def __init__(self, win: QWidget, is_open, set_open, close_order: list[int], wide: int, mid: int):
        super().__init__(win)
        self.is_open, self.set_open = is_open, set_open
        self.close_order = close_order       # cột gập trước đứng trước
        self.wide, self.mid = wide, mid
        self.auto_closed: list[int] = []
        self._slots = len(close_order)

    def slots_for(self, width: int) -> int:
        return len(self.close_order) if width >= self.wide else 1 if width >= self.mid else 0

    def _close_until(self, keep: int, spare: int | None = None) -> None:
        opened = [i for i in self.close_order if self.is_open(i)]
        for i in [x for x in opened if x != spare]:
            if len(opened) <= keep:
                break
            self.set_open(i, False)
            opened.remove(i)
            if i not in self.auto_closed:
                self.auto_closed.append(i)

    def resized(self, width: int) -> None:
        slots = self.slots_for(width)
        if slots == self._slots:
            return
        shrinking, self._slots = slots < self._slots, slots
        if shrinking:
            self._close_until(slots)
            return
        for i in reversed(self.close_order):
            if i in self.auto_closed and sum(map(self.is_open, self.close_order)) < slots:
                self.auto_closed.remove(i)
                self.set_open(i, True)

    def user_toggled(self, i: int) -> None:
        """Gọi sau khi người dùng (hoặc một lệnh của họ) đóng/mở cột i."""
        if i in self.auto_closed:
            self.auto_closed.remove(i)
        if self.is_open(i):
            self._close_until(max(1, self._slots), spare=i)

    def restore_for_save(self) -> None:
        """Trước khi lưu bố cục: mở lại các cột bị gập tự động để lần sau (cửa sổ rộng) vẫn thấy chúng."""
        for i in list(self.auto_closed):
            self.set_open(i, True)
        self.auto_closed.clear()


def fit_side_widths(total: int, want: dict[int, int], center: int = 400, least: int = 200) -> dict[int, int]:
    """Độ rộng thật của các cột đang mở: đúng ý người dùng nếu đủ chỗ, chật thì co đều để khung giữa còn ≥ `center`."""
    room, need = max(0, total - center), sum(want.values())
    if need <= room:
        return dict(want)
    return {i: max(min(w, least), w * room // need) for i, w in want.items()}


def valid_widths(saved, default: tuple[int, int] = (300, 400)) -> list[int]:
    """Hai độ rộng đọc từ settings.json; sai kiểu hoặc vô lý thì dùng mặc định."""
    ok = isinstance(saved, (list, tuple)) and len(saved) == 2 and all(type(x) is int and 100 <= x <= 4000 for x in saved)
    return list(saved) if ok else list(default)


def resize_to_screen(win: QWidget, w: int, h: int) -> None:
    """Cỡ cửa sổ mặc định, nhưng không lớn hơn màn hình (laptop nhỏ / phóng to 125–150%)."""
    screen = win.screen() or QGuiApplication.primaryScreen()
    if screen is not None:
        a = screen.availableGeometry()
        w, h = min(w, int(a.width() * 0.96)), min(h, int(a.height() * 0.94))
    win.resize(w, h)
