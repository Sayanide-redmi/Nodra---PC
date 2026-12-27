"""Plain text editor with line numbers and lightweight configuration highlighting."""
import re
from .theme import theme_color
from PySide6.QtCore import Qt, QRect, QSize
from PySide6.QtGui import QColor, QPainter, QSyntaxHighlighter, QTextCharFormat, QFont
from PySide6.QtWidgets import QPlainTextEdit, QWidget
from .typography import mono_font_family


class ConfigHighlight(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.rules = []
        for pattern, color in (
            (r'"(?:\\.|[^"\\])*"', "#a3d5b5"),
            (r'\b(?:true|false|null|[0-9]+(?:\.[0-9]+)?)\b', "#efbc85"),
            (r'^\s*[\w.\-]+\s*(?==|:)', "#c8aafa"),
            (r'^\s*\[[^\]]+\]', "#c8aafa"),
            (r'^\s*[#!;].*', "#8e889f"),
        ):
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(theme_color(color)))
            self.rules.append((re.compile(pattern), fmt))

    def highlightBlock(self, text):
        for pattern, fmt in self.rules:
            for match in pattern.finditer(text):
                self.setFormat(match.start(), match.end()-match.start(), fmt)


class Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.gutter_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_gutter(event)


class CodeEditor(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setFont(QFont(mono_font_family(), 10))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.gutter = Gutter(self)
        self.blockCountChanged.connect(self.update_margin)
        self.updateRequest.connect(self.update_gutter)
        self.highlighter = ConfigHighlight(self.document())
        self.update_margin()

    def refresh_theme(self):
        self.highlighter.setDocument(None)
        self.highlighter.deleteLater()
        self.highlighter = ConfigHighlight(self.document())
        self.gutter.update()

    def gutter_width(self):
        return 16 + self.fontMetrics().horizontalAdvance("9") * len(str(max(1, self.blockCount())))

    def update_margin(self, *_):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def update_gutter(self, rect, dy):
        if dy: self.gutter.scroll(0, dy)
        else: self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()): self.update_margin()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        r = self.contentsRect()
        self.gutter.setGeometry(QRect(r.left(), r.top(), self.gutter_width(), r.height()))

    def paint_gutter(self, event):
        painter = QPainter(self.gutter)
        painter.fillRect(event.rect(), QColor(theme_color("#211e30")))
        painter.setPen(QColor(theme_color("#9e96b1")))
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.drawText(0, top, self.gutter.width()-6, self.fontMetrics().height(),
                                 Qt.AlignmentFlag.AlignRight, str(number+1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            number += 1

