"""Dashboard controls for secure Velocity routing and Playit tunnels."""
from dataclasses import replace
from pathlib import Path
import re

from PySide6.QtCore import QTimer, QThreadPool, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QLineEdit, QWidget, QCheckBox

from .browser import Job, button
from .networking import (agent_path, agent_running, bind_profile_to_loopback,
                         configure_paper_backend, download_playit_agent, launch_agent,
                         local_port, set_tunnel_autostart, stop_agent, tunnel_autostart,
                         velocity_routes)
from .notifications import notify
from .profiles import is_paper
from .inline_dialogs import MessageBox
from .widgets import ThemedIconLabel


class NetworkPanel(QFrame):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.profile_id = None
        self.setObjectName("dashboardCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        heading = QHBoxLayout()
        heading.addWidget(ThemedIconLabel("server", size=18))
        heading.addWidget(QLabel("Proxy & Tunnel", objectName="cardTitle"))
        heading.addStretch()
        self.local_port_label = QLabel("Local endpoint: —", objectName="muted")
        heading.addWidget(self.local_port_label)
        layout.addLayout(heading)
        layout.addWidget(QLabel(
            "Velocity keeps backend servers on loopback. Playit relays player connections without exposing your home address.",
            objectName="muted"))

        self.velocity_box = QWidget()
        velocity_layout = QVBoxLayout(self.velocity_box)
        velocity_layout.setContentsMargins(0, 2, 0, 2)
        velocity_layout.setSpacing(6)
        velocity_layout.addWidget(QLabel("Velocity backend", objectName="section"))
        route = QHBoxLayout()
        self.backend = QComboBox()
        self.backend.setMinimumWidth(180)
        route.addWidget(self.backend, 1)
        self.route_button = button("Secure & Add Backend", self.add_backend, True)
        route.addWidget(self.route_button)
        velocity_layout.addLayout(route)
        self.route_hint = QLabel("Choose a stopped Paper server. Nodra backs up its settings, binds it to localhost, and enables modern forwarding.", objectName="muted")
        self.route_hint.setWordWrap(True)
        velocity_layout.addWidget(self.route_hint)
        self.route_list = QLabel("No backend routes yet.", objectName="muted")
        self.route_list.setWordWrap(True)
        velocity_layout.addWidget(self.route_list)
        layout.addWidget(self.velocity_box)

        self.direct_box = QWidget()
        direct_layout = QHBoxLayout(self.direct_box)
        direct_layout.setContentsMargins(0, 2, 0, 2)
        self.direct_hint = QLabel("For a direct tunnel, bind the selected server to localhost so clients cannot bypass the relay.", objectName="muted")
        self.direct_hint.setWordWrap(True)
        direct_layout.addWidget(self.direct_hint, 1)
        self.bind_button = button("Secure Local Bind", self.secure_direct, True)
        direct_layout.addWidget(self.bind_button)
        layout.addWidget(self.direct_box)

        layout.addWidget(QLabel("Playit tunnel", objectName="section"))
        address_row = QHBoxLayout()
        self.public_address = QLineEdit()
        self.public_address.setPlaceholderText("Paste the public hostname from your Playit tunnel")
        address_row.addWidget(self.public_address, 1)
        address_row.addWidget(button("Save Address", self.save_address))
        self.agent_button = button("Download Agent", self.download_agent)
        address_row.addWidget(self.agent_button)
        self.start_button = button("Start Agent", self.start_agent, True)
        address_row.addWidget(self.start_button)
        self.stop_button = button("Stop Agent", self.stop_agent)
        address_row.addWidget(self.stop_button)
        layout.addLayout(address_row)
        self.auto_start = QCheckBox("Start Playit automatically when this server starts")
        self.auto_start.toggled.connect(self.save_autostart)
        layout.addWidget(self.auto_start)

        setup_row = QHBoxLayout()
        self.agent_status = QLabel("Playit agent is not running.", objectName="muted")
        setup_row.addWidget(self.agent_status, 1)
        setup_row.addWidget(button("Open Playit Setup", self.open_playit))
        layout.addLayout(setup_row)
        self.setup = QLabel("In Playit, create a Minecraft Java tunnel for TCP and set its origin to 127.0.0.1 at the local endpoint shown above. Set Proxy Protocol to None. Then paste its public hostname here.", objectName="muted")
        self.setup.setWordWrap(True)
        layout.addWidget(self.setup)

        self.timer = QTimer(self)
        self.timer.setInterval(2500)
        self.timer.timeout.connect(self.refresh_agent_state)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_agent_state()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def load_profile(self, profile):
        if not profile:
            self.profile_id = None
            self.setEnabled(False)
            self.public_address.clear()
            self.local_port_label.setText("Local endpoint: —")
            return
        self.setEnabled(True)
        changed = self.profile_id != profile.id
        self.profile_id = profile.id
        if changed and not self.public_address.hasFocus():
            self.public_address.setText(profile.join_address or "")
        self.auto_start.blockSignals(True)
        self.auto_start.setChecked(tunnel_autostart(profile))
        self.auto_start.blockSignals(False)
        port = local_port(profile)
        self.local_port_label.setText(f"Local endpoint: 127.0.0.1:{port}/TCP")
        velocity = profile.loader == "Velocity"
        self.velocity_box.setVisible(velocity)
        self.direct_box.setVisible(not velocity)
        self.backend.blockSignals(True)
        previous = self.backend.currentData()
        self.backend.clear()
        choices = [item for item in self.window.profiles if item.id != profile.id and is_paper(item)]
        for item in choices:
            self.backend.addItem(f"{item.name}  ·  127.0.0.1:{local_port(item)}", item.id)
        if previous:
            index = self.backend.findData(previous)
            if index >= 0:
                self.backend.setCurrentIndex(index)
        self.backend.blockSignals(False)
        self.backend.setEnabled(bool(choices))
        self.route_button.setEnabled(bool(choices) and profile.id not in self.window.active
                                     and profile.id not in self.window.maintenance)
        self.route_hint.setText(
            "Choose a stopped Paper server. Nodra backs up its settings, binds it to localhost, and enables modern forwarding."
            if choices else "Import or create a Paper backend first. Start it once, stop it, then add it here.")
        routes = velocity_routes(profile)
        self.route_list.setText("Configured backends: " + "  ·  ".join(f"{name} → {address}" for name, address in routes)
                                if routes else "No backend routes yet.")
        self.bind_button.setEnabled(profile.id not in self.window.active and profile.id not in self.window.maintenance)
        self.refresh_agent_state()

    def current_profile(self):
        return self.window.profile_for(self.profile_id)

    def add_backend(self):
        proxy = self.current_profile()
        backend = self.window.profile_for(self.backend.currentData())
        if not proxy or not backend:
            return
        if proxy.id in self.window.active or backend.id in self.window.active or proxy.id in self.window.maintenance or backend.id in self.window.maintenance:
            MessageBox.information(self, "Stop both servers", "Stop the Velocity proxy and Paper backend before changing routing.")
            return
        answer = MessageBox.question(self, "Secure Paper backend",
            "Nodra will back up Velocity and Paper configuration, set Paper to offline-mode behind the proxy, bind Paper to 127.0.0.1, and configure Velocity modern forwarding. Continue?")
        if answer != MessageBox.StandardButton.Yes:
            return
        try:
            name, port = configure_paper_backend(proxy, backend)
        except (OSError, ValueError, UnicodeError) as exc:
            MessageBox.warning(self, "Backend setup failed", str(exc))
            return
        self.window.append_log(proxy.id, f"--- Velocity backend '{name}' configured at 127.0.0.1:{port}; restart both servers to apply. ---\n")
        self.window.append_log(backend.id, "--- Paper backend secured for Velocity modern forwarding; restart to apply. ---\n")
        notify(self.window, "Velocity Backend Added", backend.name)
        self.load_profile(proxy)

    def secure_direct(self):
        profile = self.current_profile()
        if not profile:
            return
        if profile.id in self.window.active or profile.id in self.window.maintenance:
            MessageBox.information(self, "Stop the server", "Stop this server before changing its network bind.")
            return
        answer = MessageBox.question(self, "Bind server to localhost",
            "This changes server-ip to 127.0.0.1 and backs up server.properties. The tunnel can still connect locally, but other devices cannot join directly by LAN or an existing port-forward. Continue?")
        if answer != MessageBox.StandardButton.Yes:
            return
        try:
            port = bind_profile_to_loopback(profile)
        except (OSError, ValueError, UnicodeError) as exc:
            MessageBox.warning(self, "Local-only bind failed", str(exc))
            return
        self.window.append_log(profile.id, f"--- Server bound to 127.0.0.1:{port}; public traffic should enter through Playit. ---\n")
        notify(self.window, "Local Bind Secured", profile.name)

    def save_address(self):
        profile = self.current_profile()
        if not profile:
            return
        address = self.public_address.text().strip()
        if address and not re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]{1,5})?", address):
            MessageBox.warning(self, "Invalid public address", "Enter the hostname and optional port shown by Playit.")
            return
        if ":" in address and not 1 <= int(address.rsplit(":", 1)[1]) <= 65535:
            MessageBox.warning(self, "Invalid public address", "Port must be between 1 and 65535.")
            return
        updated = replace(profile, join_address=address)
        profiles = [updated if item.id == profile.id else item for item in self.window.profiles]
        if self.window.save_profiles(profiles):
            self.window.refresh_servers()
            self.window.update_header()
            self.window.dashboard.tick()
            notify(self.window, "Public Join Address Saved", address or "Address cleared")

    def save_autostart(self, enabled):
        try:
            set_tunnel_autostart(self.current_profile(), enabled)
        except (OSError, ValueError) as exc:
            MessageBox.warning(self, "Setting not saved", str(exc))

    def download_agent(self):
        if getattr(self, "download_job", None):
            return
        self.agent_button.setEnabled(False)
        self.agent_button.setText("Downloading…")
        self.download_job = Job(download_playit_agent)
        self.download_job.signals.done.connect(self.downloaded)
        self.download_job.signals.failed.connect(self.download_failed)
        QThreadPool.globalInstance().start(self.download_job)

    def downloaded(self, path):
        self.download_job = None
        self.agent_button.setText("Agent Ready")
        self.agent_button.setEnabled(True)
        notify(self.window, "Signed Playit Agent Ready", Path(path).name)
        self.refresh_agent_state()

    def download_failed(self, message):
        self.download_job = None
        self.agent_button.setText("Download Agent")
        self.agent_button.setEnabled(True)
        MessageBox.warning(self, "Playit download failed", message)

    def start_agent(self):
        try:
            launch_agent()
        except (OSError, RuntimeError, ValueError) as exc:
            MessageBox.warning(self, "Could not start Playit", str(exc))
            return
        notify(self.window, "Playit Agent Started", "Finish claiming and tunnel setup in Playit.")
        self.refresh_agent_state()

    def stop_agent(self):
        if stop_agent():
            notify(self.window, "Playit Agent Stopped", "Public tunnels are offline.")
        self.refresh_agent_state()

    def refresh_agent_state(self):
        running = agent_running()
        self.agent_status.setText("Playit agent is running." if running else "Playit agent is not running.")
        self.start_button.setEnabled(Path(agent_path()).is_file() and not running)
        self.stop_button.setEnabled(running)
        if self.agent_button.text() != "Downloading…":
            self.agent_button.setText("Agent Ready" if Path(agent_path()).is_file() else "Download Agent")

    def open_playit(self):
        QDesktopServices.openUrl(QUrl("https://playit.gg/account/tunnels"))

