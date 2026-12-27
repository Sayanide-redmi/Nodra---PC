<div align="center">
  <img src="assets/nodra-mark.png" width="112" alt="Nodra logo" />
  <h1>Nodra</h1>
  <p><strong>Your servers. Your infrastructure. Your control.</strong></p>
  <p>Network Operations &amp; Deployment Runtime Administration</p>
  <p>
    <a href="releases/Nodra.exe"><strong>⬇ Download Nodra for Windows</strong></a>
    &nbsp; · &nbsp;
    <a href="https://sayanide-redmi.github.io/Nodra---PC/">Nodra website</a>
    &nbsp; · &nbsp;
    <a href="#getting-started">Getting started</a>
    &nbsp; · &nbsp;
    <a href="#build-from-source">Build from source</a>
  </p>
</div>

---

<p align="center">A desktop control panel for running and managing Minecraft Java servers on your own PC.</p>

## What Nodra does

<table>
  <tr>
    <td width="50%"><strong>🖥️ Server control</strong><br />Import existing server folders, create profiles, start or stop processes, and watch live console output.</td>
    <td width="50%"><strong>📁 File management</strong><br />Browse server folders, edit text files, create folders, archive items, and move deleted files to Nodra trash.</td>
  </tr>
  <tr>
    <td><strong>🧩 Mods and plugins</strong><br />Find compatible projects through Modrinth or CurseForge, manage installed JARs, and apply enable or disable changes after shutdown.</td>
    <td><strong>⚙️ Server settings</strong><br />Edit common properties, MOTD and icon presets, appearance themes, and inspect SQLite or MySQL/MariaDB databases.</td>
  </tr>
</table>

## Getting started

1. Download <a href="releases/Nodra.exe"><strong>Nodra for Windows</strong></a>.
2. Run `Nodra.exe`. The packaged app includes Python and its desktop dependencies; Python does not need to be installed separately.
3. Choose **Create server** or **Import folder**, then select a server on the **Servers** page.
4. Configure the server, press **Start** on the dashboard, and join with the address shown there.

Nodra manages local server folders and processes. For other people to join from outside your home network, your router and network must allow the server connection; Nodra does not provide a hosted relay or hide your public IP.

## Build from source

Windows build prerequisites: **Python 3.12** and an internet connection for installing build dependencies.

```bat
build_nodra.bat
```

The script creates a local virtual environment, generates the Nodra icon and splash assets, and packages a one-file Windows executable with PyInstaller. The result is written to `dist\Nodra.exe`. If that file is currently open, the script writes `dist\Nodra-update.exe` instead.

To run the Python app during development, install `requirements.txt` and run `python run.py`.

## Project layout

- `blockconsole/` — desktop UI, server management, files, content browser, databases, and theme code
- `tests/` — automated project tests
- `releases/Nodra.exe` — packaged Windows download and stable path for a future website download link
- `build_nodra.bat` — repeatable Windows packaging command

## Notes

- Nodra is a local desktop manager. Server files and profile data stay on the PC; the executable does not contain your server worlds.
- The included executable is a Windows x64 build.
- This repository does not include a `LICENSE` yet. Choose one before presenting the source as open source.
- Android work is maintained separately and is not part of this PC repository folder.

<div align="center"><sub>Made for people who want to keep their servers in their own hands.</sub></div>
