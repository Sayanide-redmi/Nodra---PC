"""BlockConsole's themed desktop interface."""
from dataclasses import replace
import queue
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .connections import join_address, local_addresses, server_port
from .profiles import Profile, Store
from .processes import ServerProcess

BG = "#141321"
PANEL = "#201e32"
SURFACE = "#29263e"
INPUT = "#191827"
BORDER = "#403b59"
TEXT = "#eeeafa"
MUTED = "#b6aecb"
ACCENT = "#ab92f4"
HOVER = "#c0aafa"
TEAL = "#77ddca"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("BlockConsole")
        self.geometry("1120x720")
        self.minsize(850, 540)
        self.configure(bg=BG)
        self.store = Store()
        self.profiles = []
        self.events = queue.Queue()
        self.active = {}
        self.logs = {}
        self.selected = None
        self.addresses = local_addresses()
        self._style()
        try:
            self.profiles = self.store.load()
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showerror("Profiles could not be loaded", str(exc), parent=self)
            self.storage_error = True
        else:
            self.storage_error = False
        self._build()
        if self.profiles:
            self.selected = self.profiles[0].id
        self._refresh()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(100, self._poll)

    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=PANEL, foreground=TEXT, font=("Segoe UI", 10),
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER)
        s.configure("TFrame", background=PANEL)
        s.configure("Root.TFrame", background=BG)
        s.configure("TLabel", background=PANEL, foreground=TEXT)
        s.configure("Root.TLabel", background=BG, foreground=TEXT)
        s.configure("Brand.TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 24, "bold"))
        s.configure("Sub.TLabel", background=BG, foreground=MUTED)
        s.configure("Title.TLabel", foreground=TEXT, font=("Segoe UI", 18, "bold"))
        s.configure("Muted.TLabel", foreground=MUTED)
        s.configure("Section.TLabel", foreground=ACCENT, font=("Segoe UI", 10, "bold"))
        s.configure("TButton", background=SURFACE, foreground=TEXT, padding=(11, 7),
                    borderwidth=1, relief="flat")
        s.map("TButton", background=[("disabled", PANEL), ("active", BORDER)],
              foreground=[("disabled", "#817991"), ("active", TEXT)])
        s.configure("Accent.TButton", background=ACCENT, foreground=INPUT)
        s.map("Accent.TButton", background=[("disabled", SURFACE), ("active", HOVER)],
              foreground=[("disabled", "#817991"), ("active", INPUT)])
        s.configure("TEntry", fieldbackground=INPUT, foreground=TEXT, insertcolor=TEXT,
                    bordercolor=BORDER, padding=8)
        s.map("TEntry", fieldbackground=[("disabled", SURFACE), ("readonly", INPUT)],
              foreground=[("disabled", MUTED), ("readonly", TEXT)],
              bordercolor=[("focus", ACCENT)])
        s.configure("TCombobox", fieldbackground=INPUT, background=SURFACE, foreground=TEXT,
                    arrowcolor=ACCENT, padding=5)
        s.map("TCombobox", fieldbackground=[("readonly", INPUT)], foreground=[("readonly", TEXT)])
        self.option_add("*TCombobox*Listbox.background", INPUT)
        self.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", BORDER)
        s.configure("Treeview", background=INPUT, fieldbackground=INPUT, foreground=TEXT,
                    rowheight=38, borderwidth=0)
        s.map("Treeview", background=[("selected", BORDER)], foreground=[("selected", TEXT)])
        s.configure("Treeview.Heading", background=SURFACE, foreground=MUTED, padding=6)
        s.configure("TScrollbar", background=BORDER, troughcolor=INPUT, arrowcolor=MUTED)
        s.configure("Vertical.TScrollbar", background=BORDER, troughcolor=INPUT, arrowcolor=MUTED)

    def _build(self):
        outer = ttk.Frame(self, style="Root.TFrame", padding=20)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="BlockConsole", style="Brand.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Minecraft server workspace", style="Sub.TLabel").pack(anchor="w", pady=(0, 16))
        workspace = ttk.Frame(outer, style="Root.TFrame")
        workspace.pack(fill="both", expand=True)
        left = ttk.Frame(workspace, padding=14, width=255)
        left.pack(side="left", fill="y", padx=(0, 12))
        left.pack_propagate(False)
        ttk.Label(left, text="SERVERS", style="Section.TLabel").pack(anchor="w", pady=(0, 10))
        self.tree = ttk.Treeview(left, columns=("status",), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Profile")
        self.tree.heading("status", text="State")
        self.tree.column("#0", width=124, minwidth=70, stretch=True)
        self.tree.column("status", width=72, minwidth=72, stretch=False)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._select)
        ttk.Button(left, text="Import folder", style="Accent.TButton", command=self._import).pack(fill="x", pady=(12, 4))
        ttk.Button(left, text="Edit profile", command=self._edit).pack(fill="x", pady=4)
        ttk.Button(left, text="Remove profile", command=self._remove).pack(fill="x", pady=4)
        ttk.Button(left, text="Connection help", command=self._help).pack(fill="x", pady=4)
        right = ttk.Frame(workspace, padding=16)
        right.pack(side="left", fill="both", expand=True)
        self.heading = ttk.Label(right, text="Select a server", style="Title.TLabel")
        self.heading.pack(anchor="w")
        self.detail = ttk.Label(right, text="", style="Muted.TLabel", wraplength=620)
        self.detail.pack(anchor="w", pady=(2, 10))
        controls = ttk.Frame(right)
        controls.pack(fill="x", pady=(0, 12))
        self.start_button = ttk.Button(controls, text="Start", style="Accent.TButton", command=self._start)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(controls, text="Stop", command=self._stop)
        self.stop_button.pack(side="left", padx=6)
        ttk.Button(controls, text="Open folder", command=self._folder).pack(side="left")
        connection = ttk.Frame(right, padding=10)
        connection.pack(fill="x", pady=(0, 12))
        ttk.Label(connection, text="JOIN ADDRESS", style="Section.TLabel").pack(anchor="w")
        address_row = ttk.Frame(connection)
        address_row.pack(fill="x", pady=(6, 0))
        self.address = tk.StringVar()
        self.address_box = ttk.Combobox(address_row, textvariable=self.address, state="readonly")
        self.address_box.pack(side="left", fill="x", expand=True)
        ttk.Button(address_row, text="Copy address", command=self._copy_address).pack(side="left", padx=(8, 0))
        self.address_hint = ttk.Label(connection, text="", style="Muted.TLabel")
        self.address_hint.pack(anchor="w", pady=(4, 0))
        console_header = ttk.Frame(right)
        console_header.pack(fill="x", pady=(0, 6))
        ttk.Label(console_header, text="LIVE CONSOLE", style="Section.TLabel").pack(side="left")
        ttk.Button(console_header, text="Clear", command=self._clear).pack(side="right")
        console_frame = ttk.Frame(right)
        console_frame.pack(fill="both", expand=True)
        self.console = tk.Text(console_frame, bg=INPUT, fg=TEXT, insertbackground=TEXT,
                               selectbackground=BORDER, selectforeground=TEXT,
                               font=("Consolas", 10), wrap="word", state="disabled",
                               borderwidth=0, padx=12, pady=10, highlightthickness=1,
                               highlightbackground=BORDER)
        scroll = ttk.Scrollbar(console_frame, orient="vertical", command=self.console.yview)
        self.console.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.console.pack(side="left", fill="both", expand=True)
        bar = ttk.Frame(right)
        bar.pack(fill="x", pady=(10, 0))
        self.command = ttk.Entry(bar)
        self.command.pack(side="left", fill="x", expand=True)
        self.command.bind("<Return>", lambda event: self._send())
        ttk.Button(bar, text="Send command", command=self._send).pack(side="right", padx=(8, 0))

    def _update_address(self, profile):
        if not profile:
            self.address_box.configure(values=())
            self.address.set("")
            self.address_hint.configure(text="Select a server to see its join addresses.")
            return
        port = server_port(profile.folder)
        values = [join_address("localhost", port)] + [join_address(ip, port) for ip in self.addresses]
        if tuple(self.address_box.cget("values")) != tuple(values):
            self.address_box.configure(values=values)
            self.address.set(values[1] if len(values) > 1 else values[0])
        self.address_hint.configure(text="localhost is for this PC. Other devices on your LAN can use an IPv4 address."
                                    if self.addresses else "Only localhost was detected.")

    def _copy_address(self):
        if not self.address.get():
            return
        self.clipboard_clear()
        self.clipboard_append(self.address.get())
        self.address_hint.configure(text="Address copied to clipboard.")


    def current(self):
        return next((p for p in self.profiles if p.id == self.selected), None)

    def _status(self, ident):
        proc = self.active.get(ident)
        if not proc:
            return "Stopped"
        if proc.stopping:
            return "Stopping"
        return "Running" if proc.ready else "Starting"

    def _refresh(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for p in self.profiles:
            self.tree.insert("", "end", iid=p.id, text=p.name, values=(self._status(p.id),))
        if self.selected and self.tree.exists(self.selected):
            self.tree.selection_set(self.selected)
        self._display()

    def _select(self, event=None):
        selected = self.tree.selection()
        self.selected = selected[0] if selected else None
        self._display()

    def _display(self):
        p = self.current()
        self.heading.configure(text=p.name if p else "Select a server")
        self.detail.configure(text=(f"{self._status(p.id)}  |  {p.min_gb}–{p.max_gb} GB RAM\n{p.folder}" if p else "Import a folder to get started."))
        self._update_address(p)
        self.start_button.configure(state="normal" if p and p.id not in self.active else "disabled")
        self.stop_button.configure(state="normal" if p and p.id in self.active else "disabled",
                                   text="Force stop" if p and p.id in self.active and self.active[p.id].stopping else "Stop")
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        lines = self.logs.get(p.id, []) if p else []
        if lines:
            self.console.insert("end", "".join(lines))
        else:
            self.console.insert("end", "Console output will appear here.", "hint")
        self.console.tag_configure("hint", foreground=MUTED)
        self.console.see("end")
        self.console.configure(state="disabled")

    def _save(self, updated):
        if self.storage_error:
            messagebox.showerror("Storage unavailable", f"Repair or move {self.store.path} before saving.", parent=self)
            return False
        try:
            self.store.save(updated)
        except OSError as exc:
            messagebox.showerror("Save failed", str(exc), parent=self)
            return False
        self.profiles = updated
        return True

    def _import(self):
        folder = filedialog.askdirectory(title="Choose Minecraft server folder", parent=self)
        if not folder:
            return
        if any(Path(p.folder) == Path(folder).resolve() for p in self.profiles):
            messagebox.showinfo("Already imported", "This folder already has a profile.", parent=self)
            return
        try:
            p = Profile.create(folder)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Import failed", str(exc), parent=self)
            return
        if self._save(self.profiles + [p]):
            self.selected = p.id
            self._refresh()

    def _edit(self):
        p = self.current()
        if not p:
            return
        if p.id in self.active:
            messagebox.showinfo("Server running", "Stop the server before editing its profile.", parent=self)
            return
        dialog = tk.Toplevel(self)
        dialog.title("Edit server profile")
        dialog.transient(self)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=16)
        frame.pack(fill="both", expand=True)
        values = {}
        for row, (label, value) in enumerate((("Name", p.name), ("JAR filename", p.jar),
                ("Java executable", p.java), ("Minimum RAM (GB)", p.min_gb), ("Maximum RAM (GB)", p.max_gb))):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=5)
            values[label] = tk.StringVar(value=str(value))
            ttk.Entry(frame, textvariable=values[label], width=36).grid(row=row, column=1, sticky="ew")
        def save():
            try:
                updated = replace(p, name=values["Name"].get().strip(), jar=values["JAR filename"].get().strip(),
                    java=values["Java executable"].get().strip(), min_gb=int(values["Minimum RAM (GB)"].get()),
                    max_gb=int(values["Maximum RAM (GB)"].get()))
                updated.validate()
            except (ValueError, OSError) as exc:
                messagebox.showerror("Invalid profile", str(exc), parent=dialog)
                return
            if self._save([updated if item.id == p.id else item for item in self.profiles]):
                dialog.destroy()
                self._refresh()
        ttk.Button(frame, text="Save profile", command=save).grid(row=5, column=1, sticky="e", pady=(12, 0))

    def _remove(self):
        p = self.current()
        if not p:
            return
        if p.id in self.active:
            messagebox.showinfo("Server running", "Stop the server before removing its profile.", parent=self)
            return
        if messagebox.askyesno("Remove profile", "Remove this profile? The server folder stays untouched.", parent=self):
            if self._save([item for item in self.profiles if item.id != p.id]):
                self.selected = None
                self._refresh()

    def _start(self):
        p = self.current()
        if not p or p.id in self.active:
            return
        try:
            proc = ServerProcess(p.id, self.events)
            proc.start(p.command(), p.folder)
        except (OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror("Start failed", str(exc), parent=self)
            return
        self.active[p.id] = proc
        self._append(p.id, "\n--- Starting server ---\n")
        self._refresh()

    def _stop(self):
        p = self.current()
        proc = self.active.get(p.id) if p else None
        if not proc:
            return
        try:
            if proc.stopping:
                if messagebox.askyesno("Force stop", "Force stopping may lose unsaved world changes. Continue?", parent=self):
                    proc.terminate()
            else:
                proc.stop()
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showerror("Stop failed", str(exc), parent=self)
        self._refresh()

    def _send(self):
        p = self.current()
        proc = self.active.get(p.id) if p else None
        command = self.command.get().strip()
        if not proc or not command:
            return
        try:
            if command == "stop":
                self._stop()
            else:
                proc.send(command)
            self.command.delete(0, "end")
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showerror("Command failed", str(exc), parent=self)

    def _append(self, ident, line):
        lines = self.logs.setdefault(ident, [])
        first = not lines
        lines.append(line)
        if len(lines) > 5000:
            del lines[:len(lines) - 5000]
        if ident == self.selected:
            self.console.configure(state="normal")
            if first:
                self.console.delete("1.0", "end")
            self.console.insert("end", line)
            if int(self.console.index("end-1c").split(".")[0]) > 6000:
                self.console.delete("1.0", "1000.0")
            self.console.see("end")
            self.console.configure(state="disabled")

    def _poll(self):
        for _ in range(300):
            try:
                ident, kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "line":
                self._append(ident, value)
                proc = self.active.get(ident)
                if proc and not proc.ready and "Done (" in value:
                    proc.ready = True
                    if self.tree.exists(ident):
                        self.tree.set(ident, "status", self._status(ident))
                    if ident == self.selected:
                        self._display()
            elif kind == "exit":
                self.active.pop(ident, None)
                self._append(ident, f"\n--- Server exited (code {value}) ---\n")
                self._refresh()
        self.after(100, self._poll)

    def _clear(self):
        if self.selected:
            self.logs[self.selected] = []
            self._display()

    def _folder(self):
        p = self.current()
        if p:
            import os
            try:
                os.startfile(p.folder)
            except OSError as exc:
                messagebox.showerror("Open folder failed", str(exc), parent=self)

    def _help(self):
        messagebox.showinfo("Connection help",
            "On this PC, join using localhost.\n\nOn your home network, use this PC's IPv4 address. "
            "Run ipconfig in PowerShell and look for IPv4 Address under the active adapter. "
            "If the server uses a custom port, append :port to the address.", parent=self)

    def _close(self):
        if self.active:
            messagebox.showinfo("Servers still open", "Stop all running servers before closing BlockConsole.", parent=self)
            return
        self.destroy()


def main():
    App().mainloop()

