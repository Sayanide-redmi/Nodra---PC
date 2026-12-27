"""Application theme selection and derived console colors."""
from pathlib import Path

from PySide6.QtCore import QRegularExpression, QTimer, Qt
from PySide6.QtGui import QColor, QRegularExpressionValidator
from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from .profiles import default_path
from .storage import read_json, write_json
from .theme import apply_theme, theme_color
from .inline_dialogs import MessageBox as QMessageBox, exec_inline


NAMED_THEMES = {
    "Violet Dusk": ("#b99afa", "#6e77d8"),
    "Ocean Drift": ("#65c8e7", "#596fe0"),
    "Forest Glass": ("#83caa3", "#4d91b8"),
    "Sunset Ember": ("#f39a62", "#6178d1"),
    "Rose Nebula": ("#e985bc", "#7667d5"),
}
PRESET_COLORS = {
    "Violet": "#b99afa",
    "Blue": "#6aa9ee",
    "Cyan": "#59c5d2",
    "Green": "#68c58e",
    "Orange": "#f39a62",
    "Rose": "#e985bc",
    "Gold": "#e6b85f",
}
THEME_MODES = ("Preset Named Themes", "Preset Solid / Duo Colors", "Custom Solid / Duo Colors")
COLOR_STYLES = ("Solid color", "Duo color")


class ThemeColorDialog(QDialog):
    """Embedded, themed QColorDialog with an explicit hex input and app buttons."""
    def __init__(self, initial, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Choose Theme Color")
        self.setMinimumSize(440, 390)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        layout.addWidget(QLabel("Pick a Color", objectName="cardTitle"))

        self.picker = QColorDialog(QColor(initial), self)
        self.picker.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        self.picker.setOption(QColorDialog.ColorDialogOption.NoButtons, True)
        self.picker.setWindowFlags(Qt.WindowType.Widget)
        surface = theme_color("#211e30")
        field = theme_color("#171526")
        outline = theme_color("#49405c")
        text = theme_color("#eee8fa")
        self.picker.setStyleSheet(
            f"QColorDialog, QColorDialog QWidget {{ background:{surface}; color:{text}; }}"
            f"QColorDialog QLineEdit, QColorDialog QSpinBox, QColorDialog QComboBox {{"
            f"background:{field}; color:{text}; border:1px solid {outline}; border-radius:7px; padding:5px; }}"
            f"QColorDialog QPushButton {{ background:{theme_color('#302a41')}; color:{text};"
            f"border:1px solid {outline}; border-radius:7px; padding:5px 9px; }}")
        layout.addWidget(self.picker, 1)

        hex_row = QHBoxLayout()
        hex_row.addWidget(QLabel("Hex color", objectName="muted"))
        self.hex = QLineEdit(QColor(initial).name().upper())
        self.hex.setMaxLength(7)
        self.hex.setValidator(QRegularExpressionValidator(QRegularExpression("^#[0-9A-Fa-f]{6}$"), self.hex))
        self.hex.textEdited.connect(self.set_hex_color)
        self.picker.currentColorChanged.connect(self.sync_hex)
        hex_row.addWidget(self.hex, 1)
        layout.addLayout(hex_row)

        buttons = QDialogButtonBox()
        save = buttons.addButton("Use Color", QDialogButtonBox.ButtonRole.AcceptRole)
        save.setObjectName("primary")
        cancel = buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        save.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        layout.addWidget(buttons)

    def set_hex_color(self, value):
        color = QColor(value)
        if color.isValid():
            self.picker.setCurrentColor(color)

    def sync_hex(self, color):
        self.hex.blockSignals(True)
        self.hex.setText(color.name().upper())
        self.hex.blockSignals(False)

    def selected_color(self):
        return self.picker.currentColor()


def complementary_color(value):
    color = QColor(value)
    if not color.isValid():
        color = QColor("#b99afa")
    hue, saturation, _, _ = color.getHslF()
    if hue < 0:
        hue, saturation = 0.72, 0.5
    return QColor.fromHslF((hue + 0.5) % 1.0, min(0.72, max(0.32, saturation * 0.66)), 0.48).name()


def colors_from_accent(accent, secondary=None):
    """Build the console palette from one or two chosen theme colors."""
    color = QColor(accent)
    if not color.isValid():
        color = QColor("#b99afa")
    second = QColor(secondary or complementary_color(color.name()))
    if not second.isValid():
        second = QColor(complementary_color(color.name()))
    hue, saturation, _, _ = color.getHslF()
    if hue < 0:
        hue, saturation = 0.72, 0.5
    background = QColor.fromHslF(hue, min(0.24, saturation * 0.22), 0.105).name()
    text = QColor.fromHslF(hue, min(0.14, saturation * 0.12), 0.93).name()
    return {"background": background, "text": text, "accent": color.name(),
            "secondary": second.name(), "success": "#78d9ba",
            "warning": "#eab879", "error": "#ff829b"}


def theme_style_for(settings):
    mode = settings.get("mode", THEME_MODES[0])
    if mode == THEME_MODES[0]:
        return "duo"
    key = "presetStyle" if mode == THEME_MODES[1] else "customStyle"
    return "duo" if settings.get(key) == "Duo color" else "solid"


def divider():
    line = QFrame()
    line.setObjectName("divider")
    line.setFrameShape(QFrame.Shape.HLine)
    return line


def setting_row(title, description, control):
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(2, 9, 2, 9)
    col = QVBoxLayout()
    col.setSpacing(3)
    col.addWidget(QLabel(title, objectName="section"))
    desc = QLabel(description, objectName="muted")
    desc.setWordWrap(True)
    col.addWidget(desc)
    layout.addLayout(col, 1)
    layout.addWidget(control)
    return row


class Preferences:
    def __init__(self, path=None):
        self.path = path or default_path().with_name("ui.json")
        data = {}
        try:
            data = read_json(self.path, {})
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        if not isinstance(data, dict):
            data = {}
        console = data.get("console", {})
        theme = data.get("theme", {})
        if not isinstance(console, dict):
            console = {}
        if not isinstance(theme, dict):
            theme = {}
        accent = data.get("accent") or console.get("accent") or NAMED_THEMES["Violet Dusk"][0]
        if not QColor(accent).isValid():
            accent = NAMED_THEMES["Violet Dusk"][0]
        secondary = data.get("secondaryAccent") or console.get("secondary")
        if not QColor(secondary or "").isValid():
            secondary = complementary_color(accent)

        detected_name = next((name for name, pair in NAMED_THEMES.items()
                              if QColor(pair[0]).name() == QColor(accent).name()), "")
        default_mode = "Preset Named Themes" if detected_name else "Custom Solid / Duo Colors"
        self.settings = {
            "mode": theme.get("mode", default_mode),
            "named": theme.get("named", detected_name or "Violet Dusk"),
            "presetStyle": theme.get("presetStyle", "Solid color"),
            "presetPrimary": theme.get("presetPrimary", "Violet"),
            "presetSecondary": theme.get("presetSecondary", "Blue"),
            "customStyle": theme.get("customStyle", "Duo color"),
            "customPrimary": theme.get("customPrimary", QColor(accent).name()),
            "customSecondary": theme.get("customSecondary", QColor(secondary).name()),
        }
        if self.settings["mode"] not in THEME_MODES:
            self.settings["mode"] = default_mode
        for key in ("customPrimary", "customSecondary"):
            if not QColor(self.settings[key]).isValid():
                self.settings[key] = complementary_color(accent) if key == "customSecondary" else QColor(accent).name()
        if self.settings["named"] not in NAMED_THEMES:
            self.settings["named"] = "Violet Dusk"
        if self.settings["presetPrimary"] not in PRESET_COLORS:
            self.settings["presetPrimary"] = "Violet"
        if self.settings["presetSecondary"] not in PRESET_COLORS:
            self.settings["presetSecondary"] = "Blue"
        if self.settings["presetStyle"] not in COLOR_STYLES:
            self.settings["presetStyle"] = "Solid color"
        if self.settings["customStyle"] not in COLOR_STYLES:
            self.settings["customStyle"] = "Duo color"
        self.theme_style = theme_style_for(self.settings)
        self.colors = colors_from_accent(accent, secondary)
        if self.settings["mode"] == "Preset Named Themes" and self.settings["named"] in NAMED_THEMES:
            self.colors = colors_from_accent(*NAMED_THEMES[self.settings["named"]])

    def save(self, colors, settings):
        self.settings = settings.copy()
        style = theme_style_for(self.settings)
        palette = colors_from_accent(colors.get("accent", NAMED_THEMES["Violet Dusk"][0]),
                                     colors.get("secondary"))
        write_json(self.path, {"accent": palette["accent"], "secondaryAccent": palette["secondary"],
                               "console": palette, "theme": self.settings})
        self.colors = palette
        self.theme_style = style


class Advanced(QWidget):
    def __init__(self, window, prefs):
        super().__init__()
        self.window, self.prefs = window, prefs
        self.colors = prefs.colors.copy()
        self.settings = prefs.settings.copy()
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(100)
        self.preview_timer.timeout.connect(self.preview)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 12)
        layout.addWidget(QLabel("Appearance", objectName="title"))
        layout.addWidget(QLabel("Choose a named theme, preset colors, or your own solid and duo palette.", objectName="muted"))
        layout.addWidget(divider())
        layout.addWidget(QLabel("Accent Colors", objectName="cardTitle"))

        self.mode = QComboBox()
        self.mode.addItems(THEME_MODES)
        if self.settings["mode"] not in THEME_MODES:
            self.settings["mode"] = THEME_MODES[0]
        self.mode.setCurrentText(self.settings["mode"])
        layout.addWidget(setting_row("Theme source", "Changes preview immediately and saves automatically.", self.mode))

        self.pages = QStackedWidget()
        self.pages.addWidget(self._named_page())
        self.pages.addWidget(self._preset_page())
        self.pages.addWidget(self._custom_page())
        self.pages.setCurrentIndex(THEME_MODES.index(self.mode.currentText()))
        layout.addWidget(self.pages)
        layout.addWidget(divider())
        self.preview_note = QLabel("Solid themes generate a complementary secondary palette. Duo themes blend your chosen colors over dark gradient spots.", objectName="muted")
        self.preview_note.setWordWrap(True)
        layout.addWidget(self.preview_note)
        layout.addStretch()

        self.mode.currentTextChanged.connect(self.change_mode)
        self.named.currentTextChanged.connect(lambda _: self.apply_choice())
        for combo in (self.preset_style, self.preset_primary, self.preset_secondary,
                      self.custom_style):
            combo.currentTextChanged.connect(lambda _: self.apply_choice())
        self.sync_swatches()

    @staticmethod
    def _fill_color_combo(combo, colors):
        for name, value in colors.items():
            combo.addItem(name, value)

    def _named_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.named = QComboBox()
        self.named.addItems(NAMED_THEMES)
        self.named.setCurrentText(self.settings["named"] if self.settings["named"] in NAMED_THEMES else "Violet Dusk")
        layout.addWidget(setting_row("Named theme", "Curated color pairs with matching interface and background tones.", self.named))
        return page

    def _preset_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.preset_style = QComboBox()
        self.preset_style.addItems(COLOR_STYLES)
        self.preset_style.setCurrentText(self.settings["presetStyle"])
        self.preset_primary = QComboBox()
        self.preset_secondary = QComboBox()
        self._fill_color_combo(self.preset_primary, PRESET_COLORS)
        self._fill_color_combo(self.preset_secondary, PRESET_COLORS)
        self.preset_primary.setCurrentText(self.settings["presetPrimary"])
        self.preset_secondary.setCurrentText(self.settings["presetSecondary"])
        layout.addWidget(setting_row("Color style", "Use one accent or blend two preset colors.", self.preset_style))
        layout.addWidget(setting_row("Primary color", "Main interface accent and icon color.", self.preset_primary))
        layout.addWidget(setting_row("Secondary color", "Used by duo highlights and the dark gradient spots.", self.preset_secondary))
        return page

    def _custom_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.custom_style = QComboBox()
        self.custom_style.addItems(COLOR_STYLES)
        self.custom_style.setCurrentText(self.settings["customStyle"])
        self.custom_primary = QPushButton()
        self.custom_primary.setFixedWidth(145)
        self.custom_secondary = QPushButton()
        self.custom_secondary.setFixedWidth(145)
        self.custom_primary.clicked.connect(lambda: self.pick_custom("customPrimary"))
        self.custom_secondary.clicked.connect(lambda: self.pick_custom("customSecondary"))
        layout.addWidget(setting_row("Color style", "Use one custom accent or a custom color duo.", self.custom_style))
        layout.addWidget(setting_row("Primary color", "Main interface accent and icon color.", self.custom_primary))
        layout.addWidget(setting_row("Secondary color", "Used by duo highlights and the dark gradient spots.", self.custom_secondary))
        return page

    def sync_swatches(self):
        self._style_swatch(self.custom_primary, self.settings["customPrimary"])
        self._style_swatch(self.custom_secondary, self.settings["customSecondary"])
        duo = self.style_for_mode() == "duo"
        self.preset_secondary.setEnabled(duo)
        self.custom_secondary.setEnabled(duo)

    @staticmethod
    def _style_swatch(button, value):
        color = QColor(value)
        foreground = "#101018" if color.lightness() > 140 else "#ffffff"
        button.setText(color.name().upper())
        button.setStyleSheet(f"background:{color.name()}; color:{foreground}; border-radius:8px; padding:7px;")

    def style_for_mode(self):
        if self.mode.currentText() == THEME_MODES[0]:
            return "duo"
        combo = self.custom_style if self.mode.currentText() == THEME_MODES[2] else self.preset_style
        return "duo" if combo.currentText() == "Duo color" else "solid"

    def change_mode(self, mode):
        if mode not in THEME_MODES:
            return
        self.pages.setCurrentIndex(THEME_MODES.index(mode))
        self.sync_swatches()
        self.apply_choice()

    def apply_choice(self):
        mode = self.mode.currentText()
        settings = self.settings.copy()
        settings["mode"] = mode
        if mode == THEME_MODES[0]:
            name = self.named.currentText()
            primary, secondary = NAMED_THEMES[name]
            settings["named"] = name
            style = "duo"
        elif mode == THEME_MODES[1]:
            primary = self.preset_primary.currentData()
            secondary = self.preset_secondary.currentData()
            settings["presetStyle"] = self.preset_style.currentText()
            settings["presetPrimary"] = self.preset_primary.currentText()
            settings["presetSecondary"] = self.preset_secondary.currentText()
            style = self.style_for_mode()
            if style == "solid":
                secondary = primary
        else:
            primary = settings["customPrimary"]
            secondary = settings["customSecondary"]
            settings["customStyle"] = self.custom_style.currentText()
            style = self.style_for_mode()
            if style == "solid":
                secondary = primary
        self.settings = settings
        self.colors = colors_from_accent(primary, secondary)
        self.sync_swatches()
        self.preview_timer.start()

    def pick_custom(self, key):
        dialog = ThemeColorDialog(self.settings[key], self)
        if exec_inline(dialog):
            self.settings[key] = dialog.selected_color().name()
            self.apply_choice()

    def preview(self):
        style = self.style_for_mode()
        try:
            self.prefs.save(self.colors, self.settings)
        except OSError as exc:
            QMessageBox.warning(self, "Save failed", str(exc))
            return
        apply_theme(self.colors["accent"], self.colors["secondary"], style)
        self.window.apply_console_theme()
        self.window.render_console()
