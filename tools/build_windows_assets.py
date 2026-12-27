"""Build Nodra's transparent Windows icon and one-file boot splash assets."""

from __future__ import annotations

import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication


ROOT = Path(__file__).resolve().parents[1]
BRANDING = ROOT / "blockconsole" / "nodra.svg"
MARK = ROOT / "blockconsole" / "nodra-mark.svg"
ASSETS = ROOT / "assets"


def create_mark_svg() -> bytes:
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    original = ET.parse(BRANDING).getroot()
    paths = original.findall("{http://www.w3.org/2000/svg}path")
    if len(paths) < 2:
        raise RuntimeError("Nodra's source logo does not contain the expected mark path.")
    svg = ET.Element("{http://www.w3.org/2000/svg}svg", {
        "width": "512", "height": "512", "viewBox": "0 0 64 64",
    })
    ET.SubElement(svg, "{http://www.w3.org/2000/svg}path", {
        "d": paths[1].get("d", ""), "fill": "#ffffff", "fill-rule": "evenodd",
    })
    markup = ET.tostring(svg, encoding="utf-8", xml_declaration=True)
    MARK.write_bytes(markup)
    return markup


def render_svg(renderer: QSvgRenderer, size: int) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return image


def build_ico(renderer: QSvgRenderer) -> None:
    sizes = (16, 24, 32, 48, 64, 128, 256)
    images = []
    for size in sizes:
        image = render_svg(renderer, size)
        data = QByteArray()
        buffer = QBuffer(data)
        if not buffer.open(QIODevice.OpenModeFlag.WriteOnly) or not image.save(buffer, "PNG"):
            raise RuntimeError(f"Could not render {size}px icon image.")
        buffer.close()
        images.append(bytes(data))

    offset = 6 + 16 * len(sizes)
    entries = bytearray()
    for size, png in zip(sizes, images):
        dimension = 0 if size == 256 else size
        entries.extend(struct.pack("<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(png), offset))
        offset += len(png)
    (ASSETS / "nodra-mark.ico").write_bytes(struct.pack("<HHH", 0, 1, len(sizes)) + entries + b"".join(images))
    render_svg(renderer, 512).save(str(ASSETS / "nodra-mark.png"), "PNG")


def build_splash(mark_renderer: QSvgRenderer) -> None:
    image = QImage(560, 250, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    panel = QRectF(2, 2, 556, 246)
    painter.setBrush(QColor("#15151d"))
    painter.setPen(QPen(QColor("#3b3948"), 2))
    painter.drawRoundedRect(panel, 26, 26)

    logo = render_svg(mark_renderer, 144)
    painter.drawImage(QRectF(60, 53, 144, 144), logo)
    font_id = QFontDatabase.addApplicationFont(str(ROOT / "blockconsole" / "fonts" / "inter-Inter-Variable.ttf"))
    families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
    font = QFont(families[0] if families else "Segoe UI", 20, QFont.Weight.DemiBold)
    painter.setFont(font)
    painter.setPen(QColor("#f5f3fc"))
    painter.drawText(QRectF(232, 88, 280, 42), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Starting Nodra")

    subtitle = QFont(families[0] if families else "Segoe UI", 9)
    painter.setFont(subtitle)
    painter.setPen(QColor("#a6a3b4"))
    painter.drawText(QRectF(234, 132, 280, 28), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "Local server management")

    gradient = QLinearGradient(233, 179, 499, 179)
    gradient.setColorAt(0, QColor("#a991ff"))
    gradient.setColorAt(1, QColor("#5d4dbd"))
    painter.setPen(QPen(gradient, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawLine(234, 180, 500, 180)
    painter.end()
    if not image.save(str(ASSETS / "nodra-startup.png"), "PNG"):
        raise RuntimeError("Could not save the one-file startup splash image.")


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    app = QApplication([])
    markup = create_mark_svg()
    renderer = QSvgRenderer(markup)
    if not renderer.isValid():
        raise RuntimeError("Could not load the white Nodra logo mark.")
    build_ico(renderer)
    build_splash(renderer)
    app.quit()
    print(f"Created {ASSETS / 'nodra-mark.ico'} and {ASSETS / 'nodra-startup.png'}")


if __name__ == "__main__":
    main()
