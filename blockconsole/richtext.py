"""Rich project descriptions and asynchronously loaded images."""
from collections import OrderedDict
from html import escape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Qt, QUrl, QTimer, QByteArray, QBuffer, QIODevice
from PySide6.QtGui import QImage, QImageReader, QTextDocument
from PySide6.QtWidgets import QApplication, QTextBrowser
from markdown_it import MarkdownIt
from .theme import theme_color


def https_url(value, base=""):
    if not value: return ""
    url = urljoin(base, value)
    parsed = urlparse(url)
    return url if parsed.scheme == "https" and parsed.netloc and not parsed.username else ""


class RichHTML(HTMLParser):
    """Keep the formatting subset supported by Qt's text document."""
    tags = set("p br hr h1 h2 h3 h4 h5 h6 strong b em i u s del pre code blockquote ul ol li table thead tbody tr th td a img div span center sup sub".split())
    void = {"br", "hr", "img"}

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.output, self.blocked = base, [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "iframe", "object"):
            self.blocked += 1
            return
        if self.blocked or tag not in self.tags: return
        attrs = dict(attrs)
        safe = []
        if tag in ("a", "img"):
            key = "href" if tag == "a" else "src"
            url = https_url(attrs.get(key), self.base)
            if not url:
                if tag == "img" and attrs.get("alt"): self.output.append(escape(attrs["alt"]))
                return
            safe.append((key, url))
        for key in ("alt", "title"):
            if attrs.get(key): safe.append((key, attrs[key]))
        for key in ("width", "height"):
            value = attrs.get(key, "")
            if tag == "img" and value and value.isdigit():
                safe.append((key, str(min(1200, max(1, int(value))))))
        if attrs.get("align") in ("left", "right", "center"):
            safe.append(("align", attrs["align"]))
        if tag in ("td", "th"):
            for key in ("colspan", "rowspan"):
                value = attrs.get(key, "")
                if value and value.isdigit(): safe.append((key, str(min(20, max(1, int(value))))))
        self.output.append("<" + tag + "".join(f' {k}="{escape(v, quote=True)}"' for k, v in safe) + ">")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.void: self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "iframe", "object"):
            self.blocked = max(0, self.blocked-1)
        elif not self.blocked and tag in self.tags and tag not in self.void:
            self.output.append("</" + tag + ">")

    def handle_data(self, data):
        if not self.blocked: self.output.append(escape(data))


_markdown = MarkdownIt("commonmark", {"html": True}).enable("table").enable("strikethrough")


def render_description(body, is_html=False, base=""):
    parser = RichHTML(base)
    parser.feed(body if is_html else _markdown.render(body))
    parser.close()
    return "".join(parser.output)


class ImageSignals(QObject):
    done = Signal(str, object)


class ImageJob(QRunnable):
    def __init__(self, url):
        super().__init__()
        self.url, self.signals = url, ImageSignals()

    def run(self):
        image = QImage()
        try:
            with urlopen(Request(self.url, headers={"User-Agent": "BlockConsole/10.0"}), timeout=15) as response:
                if not https_url(response.geturl()): raise ValueError("Invalid image URL")
                data = response.read(8 * 1024 * 1024 + 1)
            if len(data) <= 8 * 1024 * 1024:
                buf = QBuffer()
                buf.setData(QByteArray(data))
                buf.open(QIODevice.OpenModeFlag.ReadOnly)
                reader = QImageReader(buf)
                size = reader.size()
                if size.isValid() and size.width() * size.height() <= 30_000_000:
                    if size.width() > 1600 or size.height() > 1600:
                        reader.setScaledSize(size.scaled(1600, 1600, Qt.AspectRatioMode.KeepAspectRatio))
                    image = reader.read()
        except (OSError, ValueError):
            pass
        try: self.signals.done.emit(self.url, image)
        except RuntimeError: pass


class ImageService(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.cache = OrderedDict()
        self.cache_bytes = 0
        self.pending = {}

    def get(self, url, callback):
        url = https_url(url)
        if not url: return
        if url in self.cache:
            image = self.cache[url]
            self.cache.move_to_end(url)
            QTimer.singleShot(0, lambda: callback(image))
            return
        if url in self.pending:
            self.pending[url].append(callback)
            return
        self.pending[url] = [callback]
        job = ImageJob(url)
        job.signals.done.connect(self.finished)
        self.pool.start(job)

    def finished(self, url, image):
        self.cache[url] = image
        self.cache_bytes += image.sizeInBytes()
        while len(self.cache) > 32 or self.cache_bytes > 64 * 1024 * 1024:
            _, old = self.cache.popitem(last=False)
            self.cache_bytes -= old.sizeInBytes()
        for callback in self.pending.pop(url, []):
            try: callback(image)
            except RuntimeError: pass


def image_service():
    app = QApplication.instance()
    if not hasattr(app, "_project_images"): app._project_images = ImageService(app)
    return app._project_images


class ReadmeBrowser(QTextBrowser):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._requested = set()
        self.setOpenLinks(False)
        self.refresh_theme()

    def refresh_theme(self):
        link = theme_color("#bca4ef")
        text = theme_color("#e9e6f8")
        muted = theme_color("#39324a")
        self.document().setDefaultStyleSheet(
            f"body {{color:{text};}} a {{color:{link};text-decoration:underline;}} "
            f"pre,code {{background-color:{muted};font-family:'IBM Plex Mono',Consolas;}} "
            f"th {{background-color:{muted};font-weight:bold;}} "
            "h1 {font-size:22pt;} h2 {font-size:17pt;} h3 {font-size:14pt;} "
            "p {margin-top:7px;margin-bottom:7px;}")

    def set_description(self, body, is_html=False, base=""):
        self._requested.clear()
        self.document().setBaseUrl(QUrl(base))
        self.setHtml(render_description(body or "No description provided.", is_html, base))

    def loadResource(self, kind, url):
        if kind != QTextDocument.ResourceType.ImageResource: return None
        address = https_url(url.toString(), self.document().baseUrl().toString())
        if not address: return QImage()
        if address not in self._requested and len(self._requested) < 64:
            self._requested.add(address)
            def request():
                try:
                    image_service().get(address, lambda image: self.image_ready(url, image))
                except RuntimeError: pass
            QTimer.singleShot(0, request)
        placeholder = QImage(1, 1, QImage.Format.Format_ARGB32)
        placeholder.fill(Qt.GlobalColor.transparent)
        return placeholder

    def image_ready(self, url, image):
        if image.isNull(): return
        width = max(120, self.viewport().width()-28)
        if image.width() > width:
            image = image.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
        doc = self.document()
        doc.addResource(QTextDocument.ResourceType.ImageResource, url, image)
        doc.markContentsDirty(0, doc.characterCount())
        self.viewport().update()
