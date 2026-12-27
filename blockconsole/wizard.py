from .theme import set_theme_sheet, theme_color
"""Three-page server creation wizard."""
from pathlib import Path
from PySide6.QtCore import Qt, QThreadPool, Signal, Slot, QBuffer, QIODevice
from PySide6.QtGui import QImage, QPainter, QColor, QPixmap, QPalette
from PySide6.QtWidgets import (QWizard, QWizardPage, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLineEdit, QTextEdit, QLabel, QPushButton, QComboBox, QCheckBox, QSpinBox, QScrollArea,
    QWidget, QFileDialog, QProgressBar, QMessageBox)
from .browser import Job, button
from .provision import ServerSpec, DEFAULTS, CHOICES, RANGES, releases, provision, validate_name
from .appearance import expand_codes, motd_html
from .widgets import Toggle, ThemedSpinBox
from .advanced import divider


from .inline_dialogs import MessageBox as QMessageBox, InputDialog as QInputDialog, exec_inline

class Page(QWizardPage):
    def __init__(self, title, subtitle):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(theme_color("#252039")))
        self.setPalette(palette)
        self.heading_text = title
        self.subtitle_text = subtitle

    def heading(self, layout):
        title = QLabel(self.heading_text, objectName="title")
        subtitle = QLabel(self.subtitle_text, objectName="muted")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)


class IdentityPage(Page):
    def __init__(self):
        super().__init__("1 · Name and appearance", "Choose how the new server appears.")
        self.icon_bytes = None
        layout = QVBoxLayout(self)
        self.heading(layout)
        form = QFormLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("My survival server")
        self.description = QTextEdit()
        self.description.setMaximumHeight(65)
        self.parent = QLineEdit(str(Path.home() / "Documents" / "Minecraft Servers"))
        parent_row = QHBoxLayout()
        parent_row.addWidget(self.parent, 1)
        parent_row.addWidget(button("Browse", self.browse))
        self.motd = QTextEdit()
        self.motd.setPlainText("§aWelcome to my server!")
        self.motd.setMaximumHeight(72)
        form.addRow("Server name", self.name)
        form.addRow("Description", self.description)
        form.addRow("Parent folder", parent_row)
        form.addRow("MOTD", self.motd)
        layout.addLayout(form)
        self.preview = QLabel()
        self.preview.setWordWrap(True)
        set_theme_sheet(self.preview, "background:#171526; border:1px solid #514568; border-radius:10px; padding:10px;")
        layout.addWidget(self.preview)
        icon_row = QHBoxLayout()
        self.icon = QLabel("No icon")
        self.icon.setFixedSize(72, 72)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_row.addWidget(self.icon)
        icon_row.addWidget(button("Choose server icon", self.choose_icon))
        icon_row.addStretch()
        layout.addLayout(icon_row)
        layout.addStretch()
        self.name.textChanged.connect(self.completeChanged)
        self.parent.textChanged.connect(self.completeChanged)
        self.motd.textChanged.connect(self.update_preview)
        self.update_preview()

    def isComplete(self):
        try: validate_name(self.name.text())
        except ValueError: return False
        return bool(self.parent.text().strip())

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose parent folder", self.parent.text())
        if folder: self.parent.setText(folder)

    def update_preview(self):
        self.preview.setText("<b>MOTD preview</b><br>" + motd_html(self.motd.toPlainText()))

    def choose_icon(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose server icon", "", "Images (*.png *.jpg *.jpeg *.webp)")
        if not path: return
        image = QImage(path)
        if image.isNull():
            QMessageBox.warning(self, "Invalid image", "Could not read this image.")
            return
        image = image.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        canvas = QImage(64, 64, QImage.Format.Format_ARGB32)
        canvas.fill(QColor("transparent"))
        painter = QPainter(canvas)
        painter.drawImage((64-image.width())//2, (64-image.height())//2, image)
        painter.end()
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        canvas.save(buffer, "PNG")
        self.icon_bytes = bytes(buffer.data())
        self.icon.setPixmap(QPixmap.fromImage(canvas))


class VersionPage(Page):
    def __init__(self):
        super().__init__("2 · Version and loader", "Select a Minecraft release and loader. The latest compatible stable loader is selected automatically.")
        layout = QVBoxLayout(self)
        self.heading(layout)
        form = QFormLayout()
        self.game = QComboBox()
        self.loader = QComboBox()
        self.loader.addItems(["Fabric", "Vanilla", "Paper", "Quilt", "Forge", "NeoForge", "Velocity"])
        self.java = QLineEdit("java")
        self.auto_java = Toggle(True, "Download Java if needed")
        self.contact = QLineEdit()
        self.contact.setPlaceholderText("Your email or project URL")
        self.contact_row = QWidget()
        cr = QHBoxLayout(self.contact_row)
        cr.setContentsMargins(0, 0, 0, 0)
        cr.addWidget(QLabel("Paper download contact"))
        cr.addWidget(self.contact, 1)
        self.loader.currentTextChanged.connect(self.loader_changed)
        self.contact_row.hide()
        self.game_label = QLabel("Minecraft version")
        form.addRow(self.game_label, self.game)
        form.addRow("Loader", self.loader)
        form.addRow("Java executable", self.java)
        layout.addLayout(form)
        layout.addWidget(self.contact_row)
        layout.addWidget(divider())
        auto_row = QHBoxLayout()
        auto_row.addWidget(QLabel("Download Java if missing or too old"), 1)
        auto_row.addWidget(self.auto_java)
        layout.addLayout(auto_row)
        self.info = QLabel("Loading official Minecraft releases…")
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        layout.addWidget(button("Reload versions", lambda: self.wizard().load_versions()))
        layout.addStretch()
        self.game.currentIndexChanged.connect(self.completeChanged)
        self.java.textChanged.connect(self.completeChanged)
        self.contact.textChanged.connect(self.completeChanged)

    def loader_changed(self, loader):
        velocity = loader == "Velocity"
        self.game.setVisible(not velocity)
        self.game_label.setVisible(not velocity)
        self.contact_row.setVisible(loader == "Paper")
        if velocity:
            self.info.setText("Nodra will install the latest stable Velocity proxy. It needs Java 25 or newer; backend servers are connected from the Dashboard.")
        elif self.game.count():
            self.info.setText(f"{self.game.count()} official releases available. A compatible Java runtime must already be installed.")
        if hasattr(self.wizard(), "properties"):
            self.wizard().properties.set_velocity(velocity)
        self.completeChanged.emit()

    def isComplete(self):
        return (self.loader.currentText() == "Velocity" or self.game.count() > 0) and bool(self.java.text().strip()) and (self.loader.currentText() != "Paper" or bool(self.contact.text().strip()))

    def set_versions(self, versions):
        self.game.clear()
        self.game.addItems(versions)
        index = self.game.findText("1.21.11")
        if index >= 0: self.game.setCurrentIndex(index)
        if self.loader.currentText() == "Velocity":
            self.info.setText("Nodra will install the latest stable Velocity proxy. It needs Java 25 or newer; backend servers are connected from the Dashboard.")
        else:
            self.info.setText(f"{len(versions)} official releases available. A compatible Java runtime must already be installed.")
        self.completeChanged.emit()


class PropertiesPage(Page):
    def __init__(self):
        super().__init__("3 · Properties", "Set gameplay and performance options. The server fills in its other defaults on first start.")
        layout = QVBoxLayout(self)
        self.heading(layout)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(180)
        inner = QWidget()
        inner.setObjectName("solidPage")
        form = QFormLayout(inner)
        self.fields = {}
        headings = {"gamemode": "Gameplay", "level-name": "World",
                    "view-distance": "Performance", "server-port": "Connection"}
        for key, value in DEFAULTS.items():
            if key in headings:
                if key != "gamemode":
                    form.addRow(divider())
                form.addRow(QLabel(headings[key], objectName="section"))
            if isinstance(value, bool):
                widget = Toggle(value, key)
            elif key in CHOICES:
                widget = QComboBox()
                for choice in CHOICES[key]:
                    label = choice.removeprefix("minecraft:").replace("_", " ").title()
                    widget.addItem(label, choice)
                widget.setCurrentIndex(max(0, widget.findData(value)))
            elif key in RANGES:
                widget = ThemedSpinBox()
                widget.setRange(*RANGES[key])
                widget.setValue(value)
            else: widget = QLineEdit(str(value))
            self.fields[key] = widget
            if isinstance(widget, Toggle):
                row = QHBoxLayout()
                row.addStretch()
                row.addWidget(widget)
                form.addRow(key.replace("-", " ").title(), row)
            else:
                form.addRow(key.replace("-", " ").title(), widget)
        scroll.setWidget(inner)
        self.settings_scroll = scroll
        layout.addWidget(scroll, 1)
        ram = QHBoxLayout()
        self.minimum, self.maximum = ThemedSpinBox(), ThemedSpinBox()
        for w, value in ((self.minimum, 2), (self.maximum, 4)):
            w.setRange(1, 256)
            w.setValue(value)
        ram.addWidget(QLabel("Min RAM (GB)"))
        ram.addWidget(self.minimum)
        ram.addWidget(QLabel("Max RAM (GB)"))
        ram.addWidget(self.maximum)
        layout.addLayout(ram)
        self.eula = Toggle(False, "I agree to the Minecraft EULA")
        link = QLabel('<a href="https://www.minecraft.net/en-us/eula">Read the Minecraft EULA</a>')
        link.setOpenExternalLinks(True)
        self.eula_link = link
        layout.addWidget(self.eula_link)
        eula_row = QHBoxLayout()
        eula_row.addWidget(QLabel("I agree to the Minecraft EULA"), 1)
        eula_row.addWidget(self.eula)
        self.eula_row = QWidget()
        self.eula_row.setLayout(eula_row)
        layout.addWidget(self.eula_row)
        self.velocity_mode = False
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.eula.toggled.connect(self.completeChanged)
        self.minimum.valueChanged.connect(self.completeChanged)
        self.maximum.valueChanged.connect(self.completeChanged)

    def isComplete(self):
        return (self.velocity_mode or self.eula.isChecked()) and self.minimum.value() <= self.maximum.value()

    def set_velocity(self, enabled):
        self.velocity_mode = bool(enabled)
        self.settings_scroll.setVisible(not enabled)
        self.eula_link.setVisible(not enabled)
        self.eula_row.setVisible(not enabled)
        self.status.setText("Velocity is the public entry point. Add compatible backend servers from the Dashboard after creation." if enabled else "")
        self.completeChanged.emit()

    def values(self):
        result = {}
        for key, widget in self.fields.items():
            if isinstance(widget, QCheckBox): result[key] = widget.isChecked()
            elif isinstance(widget, QSpinBox): result[key] = widget.value()
            elif isinstance(widget, QComboBox): result[key] = widget.currentData()
            else: result[key] = widget.text()
        return result


class CreateWizard(QWizard):
    versions_ready = Signal(object)
    progress = Signal(str)
    created = Signal(object)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAutoFillBackground(True)
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(theme_color("#252039")))
        self.setPalette(palette)
        self.setWindowTitle("Create new server")
        self.resize(650, 590)
        self.setMinimumSize(570, 500)
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.identity, self.version, self.properties = IdentityPage(), VersionPage(), PropertiesPage()
        self.version.loader.currentTextChanged.connect(lambda value: self.properties.set_velocity(value == "Velocity"))
        self.addPage(self.identity)
        self.addPage(self.version)
        self.addPage(self.properties)
        self.result_profile = None
        self.busy = False
        self.jobs = []
        self.versions_ready.connect(self.versions_loaded, Qt.ConnectionType.QueuedConnection)
        self.progress.connect(self.properties.status.setText, Qt.ConnectionType.QueuedConnection)
        self.created.connect(self.finish_create, Qt.ConnectionType.QueuedConnection)
        self.failed.connect(self.failure, Qt.ConnectionType.QueuedConnection)
        self.load_versions()

    def load_versions(self):
        job = Job(releases)
        self.jobs.append(job)
        job.signals.done.connect(self.versions_ready.emit)
        job.signals.failed.connect(lambda msg: self.versions_ready.emit(msg))
        QThreadPool.globalInstance().start(job)

    @Slot(object)
    def versions_loaded(self, result):
        if isinstance(result, str):
            self.version.info.setText("Could not load releases: " + result)
        else: self.version.set_versions(result)

    def validateCurrentPage(self):
        if self.currentPage() == self.identity:
            try: validate_name(self.identity.name.text())
            except ValueError as exc:
                QMessageBox.warning(self, "Invalid name", str(exc))
                return False
        return super().validateCurrentPage()

    def accept(self):
        if self.busy or not self.properties.isComplete(): return
        spec = ServerSpec(self.identity.parent.text().strip(), self.identity.name.text(),
            self.identity.description.toPlainText(), expand_codes(self.identity.motd.toPlainText()),
            self.version.game.currentText(), self.version.loader.currentText(), self.version.java.text().strip(),
            self.properties.minimum.value(), self.properties.maximum.value(), self.identity.icon_bytes,
            self.properties.values(), self.properties.eula.isChecked(), self.version.auto_java.isChecked(),
            self.version.contact.text().strip())
        self.busy = True
        for role in (QWizard.WizardButton.BackButton, QWizard.WizardButton.NextButton,
                     QWizard.WizardButton.FinishButton, QWizard.WizardButton.CancelButton):
            self.button(role).setEnabled(False)
        self.properties.status.setText("Preparing server…")
        job = Job(lambda: provision(spec, self.progress.emit))
        self.jobs.append(job)
        job.signals.done.connect(self.created.emit)
        job.signals.failed.connect(self.failed.emit)
        QThreadPool.globalInstance().start(job)

    @Slot(object)
    def finish_create(self, profile):
        self.busy = False
        self.result_profile = profile
        super().accept()

    @Slot(str)
    def failure(self, message):
        self.busy = False
        self.properties.status.setText("Creation failed.")
        for role in (QWizard.WizardButton.BackButton, QWizard.WizardButton.FinishButton, QWizard.WizardButton.CancelButton):
            self.button(role).setEnabled(True)
        QMessageBox.warning(self, "Creation failed", message)

    def reject(self):
        if not self.busy: super().reject()

