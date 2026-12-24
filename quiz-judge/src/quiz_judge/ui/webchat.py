"""Dùng thẳng chat web của Claude / ChatGPT / Gemini trong app, bằng tài khoản của chính người dùng.

App chỉ làm hai việc: mở trang web trong khung bên phải (profile riêng, nhớ đăng nhập) và *dán* câu hỏi kèm
ngữ cảnh vào ô nhập của trang. Người dùng tự xem lại và nhấn Enter — app không tự gửi, không đọc câu trả lời.
Trang nào không chịu chạy/đăng nhập trong khung nhúng thì có nút mở bằng trình duyệt của máy.

File này giống hệt nhau ở Paper Reader, Quiz Judge và CP Judge (mỗi app đóng gói độc lập).
"""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from urllib.parse import quote

from PySide6.QtCore import QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QComboBox, QDialog, QPushButton, QVBoxLayout, QWidget

from ..config import data_dir

CLI = "claude-cli"
# Windows cắt URL dài khoảng 2000 ký tự khi mở trình duyệt → câu dài thì dán bằng clipboard.
MAX_URL = 1900
# Trang chat ẩn quá lâu thì huỷ web view để trả RAM (một trang chat tốn vài trăm MB); mở lại đúng hội thoại cũ.
RELEASE_AFTER_MS = 10 * 60_000


@dataclass(frozen=True)
class Provider:
    key: str
    name: str
    home: str
    ask: str = ""      # tiền tố URL *điền sẵn* câu hỏi (không được tự gửi); "" nếu trang không hỗ trợ


PROVIDERS = {p.key: p for p in (
    Provider("claude", "Claude", "https://claude.ai/new", "https://claude.ai/new?q="),
    # ChatGPT: ?q= gửi luôn câu hỏi, ?prompt= chỉ điền sẵn để người dùng xem lại
    Provider("chatgpt", "ChatGPT", "https://chatgpt.com/", "https://chatgpt.com/?prompt="),
    Provider("gemini", "Gemini", "https://gemini.google.com/app"),
)}

# Mở ngay trong app: trang chat + trang đăng nhập của chúng. Link khác (nguồn trích dẫn…) → trình duyệt của máy.
INTERNAL_HOSTS = ("claude.ai", "anthropic.com", "chatgpt.com", "openai.com", "gemini.google.com",
                  "accounts.google.com", "accounts.youtube.com", "consent.google.com", "appleid.apple.com",
                  "login.microsoftonline.com", "login.live.com")
LOGIN_HOSTS = ("auth.openai.com", "accounts.google.com", "appleid.apple.com", "login.microsoftonline.com", "login.live.com")
LOGIN_HINT = ("Đăng nhập một lần, lần sau app tự nhớ. Passkey lưu trong trình duyệt hoặc điện thoại không dùng được ở "
              "khung này: chọn cách khác (“Try another method”), như mật khẩu hoặc mã xác minh.")

# Ô nhập: contenteditable (Claude, Gemini, ChatGPT bản rộng) hoặc textarea (ChatGPT bản hẹp).
_FIND_JS = """const ok = e => e.getClientRects().length && !e.disabled && !e.readOnly;
  const el = [...document.querySelectorAll('[contenteditable="true"]'), ...document.querySelectorAll('textarea')].find(ok);
  const norm = s => (s || '').replace(/\\s+/g, '');
  const text = () => el.value ?? el.innerText;"""
# Đưa con trỏ vào ô nhập, trả về trạng thái:
#   none    — chưa thấy ô nhập (đang tải / chưa đăng nhập)
#   wait    — ô vừa xuất hiện: trang hay dựng lại ô nhập ngay sau khi tải, dán sớm sẽ mất chữ
#   blocked — có hộp thoại che (cookie, giới thiệu…): người dùng tự chọn, app không bấm hộ
#   same    — ô còn câu app chèn lần trước mà chưa gửi (trang tự lưu nháp) → chọn hết để thay
#   draft   — ô có chữ người dùng tự gõ → giữ lại, con trỏ xuống cuối
#   empty   — ô trống
_FOCUS_JS = """((last) => { %s
  if (!el) return 'none';
  el.__seen = el.__seen || Date.now();
  if (Date.now() - el.__seen < 1000) return 'wait';
  el.focus();
  if (document.activeElement !== el && !el.contains(document.activeElement)) return 'blocked';
  const now = norm(text()), same = now && now === last;
  if (now) {
    if (el.setSelectionRange) el.setSelectionRange(same ? 0 : el.value.length, el.value.length);
    else { const s = getSelection(); s.selectAllChildren(el); if (!same) s.collapseToEnd(); }
  }
  return same ? 'same' : now ? 'draft' : 'empty';
})(%s)"""
_FILLED_JS = """((head) => { %s
  return !!el && norm(text()).includes(head);
})(%s)"""


def _norm(s: str) -> str:
    return "".join(s.split())


def is_internal(host: str) -> bool:
    host = host.lower()
    return any(host == h or host.endswith("." + h) for h in INTERNAL_HOSTS)


def is_login(url: QUrl) -> bool:
    return url.host().lower() in LOGIN_HOSTS or (url.host() in ("claude.ai", "chatgpt.com")
                                                 and url.path().startswith(("/login", "/auth")))


def ask_url(p: Provider, prompt: str) -> str | None:
    """URL mở sẵn câu hỏi, hoặc None nếu trang không hỗ trợ / câu quá dài."""
    if not p.ask:
        return None
    url = p.ask + quote(prompt, safe="")
    return url if len(url) <= MAX_URL else None


def web_prompt(question: str, context: str = "") -> str:
    """Câu hỏi + ngữ cảnh ở dạng đọc được (người dùng thấy và sửa được trước khi gửi)."""
    if not context.strip():
        return question
    return f"{question}\n\n--- Ngữ cảnh ---\n{context.strip()}\n--- Hết ngữ cảnh ---\n\nTrả lời bằng tiếng Việt, giữ thuật ngữ tiếng Anh."


def default_provider(settings) -> str:
    """Lựa chọn đã lưu; chưa chọn thì dùng Claude Code CLI nếu máy có, không thì trang web Claude."""
    k = settings.ai_provider
    if k == CLI or k in PROVIDERS:
        return k
    return CLI if shutil.which(settings.claude_cmd) else "claude"


def open_in_browser(p: Provider, prompt: str) -> str:
    """Mở trang chat bằng trình duyệt của máy. Trả về lời nhắn cho người dùng."""
    if not prompt:
        QDesktopServices.openUrl(QUrl(p.home))
        return (f"Đã mở {p.name} trong trình duyệt, không kèm câu hỏi vì ô bên dưới đang trống. "
                "Đăng nhập và câu trả lời bên đó không chuyển về app.")
    QGuiApplication.clipboard().setText(prompt)
    url = ask_url(p, prompt)
    QDesktopServices.openUrl(QUrl.fromEncoded(url.encode()) if url else QUrl(p.home))
    if url:
        return f"Đã mở {p.name} trong trình duyệt kèm câu hỏi — xem lại, gửi và đọc câu trả lời ở đó."
    return f"Đã mở {p.name} trong trình duyệt — câu hỏi đã được chép: nhấn Ctrl+V, gửi và đọc câu trả lời ở đó."


class ProviderBox(QComboBox):
    """Ô chọn nơi hỏi: Claude Code (trong app) hoặc chat web."""
    provider_changed = Signal(str)

    def __init__(self, settings, parent: QWidget | None = None):
        super().__init__(parent)
        self.settings = settings
        self.addItem("Claude Code (CLI)", CLI)
        for p in PROVIDERS.values():
            self.addItem(f"{p.name} — chat web", p.key)
        self.setToolTip("Claude Code: trả lời ngay trong app, sửa được file, cần cài Claude Code CLI.\n"
                        "Chat web: dùng trang Claude / ChatGPT / Gemini bằng tài khoản của bạn, không cần cài gì.")
        self.setSizeAdjustPolicy(QComboBox.AdjustToContents)      # luôn đủ chỗ cho tên dài nhất, kể cả khi phóng chữ
        self.select(default_provider(settings))
        self.currentIndexChanged.connect(self._changed)

    @property
    def key(self) -> str:
        return self.currentData()

    @property
    def provider(self) -> Provider | None:
        return PROVIDERS.get(self.key)

    def select(self, key: str) -> None:
        self.setCurrentIndex(max(0, self.findData(key)))

    def _changed(self, _i: int) -> None:
        self.settings.ai_provider = self.key
        self.settings.save()
        self.provider_changed.emit(self.key)


def _page_classes():
    from PySide6.QtWebEngineCore import QWebEnginePage

    class ChatPage(QWebEnginePage):
        """Trang chat chính. Cửa sổ con: đăng nhập thì hiện hộp thoại trong app, link ngoài thì ra trình duyệt."""

        def __init__(self, profile, parent, host: "WebChat"):
            super().__init__(profile, parent)
            self.host = host

        def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802
            clicked = nav_type == QWebEnginePage.NavigationType.NavigationTypeLinkClicked
            if is_main_frame and clicked and url.scheme() in ("http", "https") and not is_internal(url.host()):
                QDesktopServices.openUrl(url)
                return False
            return super().acceptNavigationRequest(url, nav_type, is_main_frame)

        def createWindow(self, _type):  # noqa: N802
            return PopupPage(self.profile(), self.host)

    class PopupPage(QWebEnginePage):
        """Trang do window.open / target=_blank tạo ra: chưa biết đi đâu cho tới lần điều hướng đầu tiên."""

        def __init__(self, profile, host: "WebChat"):
            super().__init__(profile, host)
            self.host = host
            self.dialog = None
            self.windowCloseRequested.connect(self._close)
            host.track(self)

        def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802
            if is_main_frame and self.dialog is None and url.scheme() in ("http", "https"):
                if not is_internal(url.host()):
                    QDesktopServices.openUrl(url)
                    QTimer.singleShot(0, self._close)
                    return False
                self._show()
            return super().acceptNavigationRequest(url, nav_type, is_main_frame)

        def _show(self):
            from PySide6.QtWebEngineWidgets import QWebEngineView
            self.dialog = QDialog(self.host.window())
            self.dialog.setWindowTitle("Đăng nhập")
            self.dialog.resize(480, 640)
            lay = QVBoxLayout(self.dialog)
            lay.setContentsMargins(0, 0, 0, 0)
            view = QWebEngineView(self.dialog)
            view.setPage(self)
            lay.addWidget(view)
            self.dialog.finished.connect(lambda _r: self._close())
            self.dialog.show()
            self.host.status.emit(LOGIN_HINT)

        def _close(self):
            d, self.dialog = self.dialog, None
            self.host.untrack(self)
            self.deleteLater()
            if d is not None:
                d.deleteLater()

    return ChatPage


class WebChat(QWidget):
    """Khung chứa trang chat; tạo khi cần, đổi nhà cung cấp thì nạp trang khác trong cùng profile."""
    status = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.provider: Provider | None = None
        self.web = None
        self._profile = None
        self._popups: list = []
        self._last_url: dict[str, QUrl] = {}      # quay lại đúng hội thoại khi đổi qua lại / sau khi giải phóng RAM
        self._prompt = ""                         # câu hỏi đang chờ dán
        self._tries = self._pastes = 0
        self._hinting = False                     # đang hiện lời nhắc ở trang đăng nhập
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._insert_timer = QTimer(self)
        self._insert_timer.setSingleShot(True)
        self._insert_timer.setInterval(500)
        self._insert_timer.timeout.connect(self._try_insert)
        self._release_timer = QTimer(self)
        self._release_timer.setSingleShot(True)
        self._release_timer.setInterval(RELEASE_AFTER_MS)
        self._release_timer.timeout.connect(self.release)
        QGuiApplication.instance().aboutToQuit.connect(self.shutdown)

    # ---- vòng đời ---------------------------------------------------------------
    def track(self, page) -> None:
        self._popups.append(page)

    def untrack(self, page) -> None:
        if page in self._popups:
            self._popups.remove(page)

    def _ensure_profile(self):
        if self._profile is None:
            from PySide6.QtWebEngineCore import QWebEngineProfile
            root = data_dir() / "webchat"
            prof = QWebEngineProfile("webchat", self)
            prof.setPersistentStoragePath(str(root / "storage"))
            prof.setCachePath(str(root / "cache"))
            prof.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
            prof.downloadRequested.connect(lambda d: d.accept())   # về thư mục Tải xuống của máy
            self._profile = prof
        return self._profile

    def _ensure_web(self):
        if self.web is not None:
            return
        from PySide6.QtWebEngineCore import QWebEngineSettings
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self.web = QWebEngineView(self)
        page = _page_classes()(self._ensure_profile(), self.web, self)
        # để nút “Copy” của trang chat dùng được
        page.settings().setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
        self.web.setPage(page)
        self.web.urlChanged.connect(self._url_changed)
        self.web.loadFinished.connect(self._load_finished)
        self._lay.addWidget(self.web)

    def _url_changed(self, url: QUrl) -> None:
        home = QUrl(self.provider.home).host() if self.provider else ""
        if home and url.host() == home and not is_login(url):           # bỏ qua trang đăng nhập, about:blank…
            self._last_url[self.provider.key] = url
        if is_login(url) != self._hinting:
            self._hinting = not self._hinting
            self.status.emit(LOGIN_HINT if self._hinting else "")

    def _load_finished(self, ok: bool) -> None:
        if not ok and self.web is not None and self.web.url().host() == "":
            self.status.emit(f"Không tải được {self.provider.name} — kiểm tra mạng, hoặc bấm “Trình duyệt ↗”.")

    def show_provider(self, p: Provider) -> None:
        if p is self.provider and self.web is not None:
            return
        self.provider = p
        self._cancel_insert()
        self._ensure_web()
        self.web.load(self._last_url.get(p.key) or QUrl(p.home))

    def new_chat(self) -> None:
        if self.provider is not None:
            self._cancel_insert()
            self._ensure_web()
            self.web.load(QUrl(self.provider.home))

    def showEvent(self, ev):  # noqa: N802
        super().showEvent(ev)
        self._release_timer.stop()
        if self.web is None and self.provider is not None:
            p, self.provider = self.provider, None
            self.show_provider(p)

    def hideEvent(self, ev):  # noqa: N802
        super().hideEvent(ev)
        if self.web is not None:
            self._release_timer.start()

    def release(self) -> None:
        """Huỷ web view (renderer Chromium thoát, trả RAM). Đăng nhập và hội thoại vẫn còn."""
        self._cancel_insert()
        if self.web is not None:
            self._lay.removeWidget(self.web)
            self.web.deleteLater()
            self.web = None

    def shutdown(self) -> None:
        """Trang phải bị huỷ trước profile, nếu không QtWebEngine có thể crash lúc thoát."""
        import shiboken6
        self._cancel_insert()
        for page in list(self._popups):
            if page.dialog is not None and shiboken6.isValid(page.dialog):
                shiboken6.delete(page.dialog)
            if shiboken6.isValid(page):
                shiboken6.delete(page)
        self._popups.clear()
        if self.web is not None and shiboken6.isValid(self.web):
            shiboken6.delete(self.web)
        self.web = None
        if self._profile is not None and shiboken6.isValid(self._profile):
            shiboken6.delete(self._profile)
        self._profile = None

    # ---- dán câu hỏi ----------------------------------------------------------------
    def insert(self, prompt: str) -> None:
        """Dán `prompt` vào ô nhập của trang; đợi trang tải xong nếu cần. Không tự gửi."""
        self._insert_timer.stop()
        self._prompt, self._tries, self._pastes = prompt, 0, 0
        self._ensure_web()
        QGuiApplication.clipboard().setText(prompt)
        self.status.emit(f"Đang chèn vào {self.provider.name}…")
        self._try_insert()

    def _cancel_insert(self) -> None:
        self._insert_timer.stop()
        self._prompt = ""

    def _js(self, template: str, arg: str, done) -> None:
        self.web.page().runJavaScript(template % (_FIND_JS, json.dumps(arg)), 0, done)

    @property
    def _last_file(self):
        return data_dir() / "webchat" / "last_prompt.txt"

    def _try_insert(self) -> None:
        if self._prompt and self.web is not None:
            try:
                last = _norm(self._last_file.read_text(encoding="utf-8"))
            except OSError:
                last = ""
            self._js(_FOCUS_JS, last, self._focused)

    def _focused(self, state) -> None:
        if not self._prompt or self.web is None:
            return
        if state in ("same", "draft", "empty"):
            from PySide6.QtWebEngineCore import QWebEnginePage
            # đặt lại clipboard ngay trước khi dán: lúc đợi trang tải người dùng có thể đã chép thứ khác
            QGuiApplication.clipboard().setText(("\n\n" if state == "draft" else "") + self._prompt)
            self.web.setFocus()
            self.web.page().triggerAction(QWebEnginePage.WebAction.Paste)
            QTimer.singleShot(700, self._check_filled)
            return
        if state == "blocked":
            self.status.emit(f"{self.provider.name} đang hiện hộp thoại (cookie, thông báo…) — bạn chọn trong đó, "
                             "app sẽ chèn tiếp ngay sau đó.")
        self._retry(limit=240 if state == "blocked" else 40)      # 2 phút / 20 giây

    def _check_filled(self) -> None:
        if self._prompt and self.web is not None:
            QGuiApplication.clipboard().setText(self._prompt)
            self._js(_FILLED_JS, _norm(self._prompt)[:40], self._filled)

    def _filled(self, ok) -> None:
        if not self._prompt or self.web is None:
            return
        self._pastes += 1
        # đoạn dài có thể bị trang đổi thành file đính kèm (ô vẫn trống) → không dán lại kẻo bị đôi
        if ok or len(self._prompt) > 2000:
            try:
                self._last_file.parent.mkdir(parents=True, exist_ok=True)
                self._last_file.write_text(self._prompt, encoding="utf-8")
            except OSError:
                pass
            self._prompt = ""
            self.status.emit("Đã chèn câu hỏi — xem lại rồi nhấn Enter để gửi.")
        else:
            self._retry(limit=40 if self._pastes < 3 else 0)

    def _retry(self, limit: int) -> None:
        self._tries += 1
        if self._tries < limit:
            self._insert_timer.start()
            return
        self._prompt = ""
        self.status.emit("Chưa chèn được (có thể cần đăng nhập). Câu hỏi đã được chép: bấm vào ô chat rồi Ctrl+V.")


class WebChatMixin:
    """Ghép chat web vào khung chat có sẵn của app.

    Lớp dùng mixin phải có: `settings`, `input`, `status`, `send_btn`, `new_btn`, `busy`, `send()`,
    và cài đặt `web_question()`, `web_sent()`.
    """

    def web_question(self) -> tuple[str, str]:
        """(câu hỏi, ngữ cảnh) — ngữ cảnh phải tự đủ vì trang web không đọc được file trên máy."""
        raise NotImplementedError

    def web_default_question(self) -> str:
        """Câu hỏi dùng khi ô nhập trống mà đã có sẵn thứ để hỏi (đoạn đang chọn, bài vừa chấm…); "" nếu không có."""
        return ""

    def web_sent(self) -> None:
        self.input.clear()

    def init_web(self, area: QVBoxLayout, cli_widget: QWidget) -> None:
        """`area`: chỗ đang chứa khung chat CLI (`cli_widget`)."""
        self._cli_widget = cli_widget
        self._cli_texts = (self.input.placeholderText(), self.new_btn.text())
        self.provider_box = ProviderBox(self.settings)
        self.webchat = WebChat()
        self.webchat.status.connect(lambda t: self.web_mode and self.status.setText(t))
        area.addWidget(self.webchat, 1)
        self.browser_btn = QPushButton("Trình duyệt ↗")
        self.browser_btn.setToolTip("Mang câu hỏi đang gõ (kèm ngữ cảnh) sang trình duyệt của máy, nơi bạn đã đăng nhập sẵn.\n"
                                    "Chỉ một chiều: đăng nhập và câu trả lời bên đó không chuyển về app.")
        self.browser_btn.clicked.connect(self._open_browser)
        self.provider_box.provider_changed.connect(lambda _k: self._apply_provider())
        self._apply_provider()

    @property
    def web_mode(self) -> bool:
        return self.provider_box.provider is not None

    def _apply_provider(self) -> None:
        web = self.web_mode
        self._cli_widget.setVisible(not web)
        self.webchat.setVisible(web)
        self.browser_btn.setVisible(web)
        self.status.setText("")
        if not self.busy:
            self._idle_button()
        if web:
            name = self.provider_box.provider.name
            self.input.setPlaceholderText(f"Câu hỏi kèm ngữ cảnh cho {name}… (Ctrl+Enter để chèn vào chat)")
            self.new_btn.setText("Chat mới")
            if self.isVisible():
                self.webchat.show_provider(self.provider_box.provider)
            else:
                self.webchat.provider = self.provider_box.provider    # tải khi khung hiện ra
        else:
            self.webchat._cancel_insert()       # câu đang chờ chèn vào trang web không còn ý nghĩa
            self.input.setPlaceholderText(self._cli_texts[0])
            self.new_btn.setText(self._cli_texts[1])

    def _idle_button(self) -> None:
        self.send_btn.setText("Chèn vào chat" if self.web_mode else "Gửi")

    def _web_prompt(self) -> str:
        q, ctx = self.web_question()
        q = q or self.web_default_question()
        return web_prompt(q, ctx) if q else ""

    def send_web(self) -> None:
        prompt = self._web_prompt()
        if not prompt:
            self.status.setText("Gõ câu hỏi trước đã (hoặc chat thẳng trong khung phía trên).")
            return
        self.webchat.show_provider(self.provider_box.provider)
        self.webchat.insert(prompt)
        self.web_sent()

    def _open_browser(self) -> None:
        prompt = self._web_prompt()
        self.status.setText(open_in_browser(self.provider_box.provider, prompt))
        if prompt:
            self.web_sent()

    def ensure_cli(self) -> bool:
        """Việc cần sửa file trên máy → chuyển sang Claude Code nếu có; không có thì báo và trả về False."""
        if not self.web_mode:
            return True
        if shutil.which(self.settings.claude_cmd):
            self.provider_box.select(CLI)
            return True
        self.status.setText("Việc này cần đọc/ghi file trên máy nên phải dùng Claude Code CLI (chưa thấy cài). "
                            "Chat web chỉ dùng để hỏi đáp.")
        return False
