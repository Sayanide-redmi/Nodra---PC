<div align="center">
  <a href="https://sayanide-redmi.github.io/Nodra---PC/"><img src="docs/assets/readme-banner.svg" alt="Nodra — Your servers. Your infrastructure. Your control." width="100%"></a>
  <br><br>
  <a href="https://raw.githubusercontent.com/Sayanide-redmi/Nodra---PC/main/releases/Nodra.exe"><img src="docs/assets/download-badge.svg" alt="Download Nodra for Windows" width="332"></a>
  <br>
  <strong>One file. No Python install. Your server folders stay on your PC.</strong>
  <br><br>
  <a href="https://sayanide-redmi.github.io/Nodra---PC/">Visit the full Nodra website</a>
  &nbsp; · &nbsp;
  <a href="#getting-started">Getting started</a>
  &nbsp; · &nbsp;
  <a href="#build-from-source">Build from source</a>
</div>

---

<p align="center"><strong>Nodra</strong> is a desktop control panel for running and managing Minecraft Java servers on your own PC.</p>

## Run your server from one workspace

<table>
  <tr>
    <td width="50%"><h3>🖥️ Server control</h3><p>Create or import server profiles, start and stop processes, and follow live console output.</p></td>
    <td width="50%"><h3>📁 File management</h3><p>Browse folders, edit text files, upload files, create archives, and move deletions into Nodra trash.</p></td>
  </tr>
  <tr>
    <td><h3>🧩 Mods and plugins</h3><p>Discover compatible projects, install versions, and queue enable or disable changes until shutdown.</p></td>
    <td><h3>⚙️ Settings and data</h3><p>Edit server properties, MOTD and icon presets, choose a theme, and inspect SQLite or MySQL/MariaDB databases.</p></td>
  </tr>
  <tr>
    <td colspan="2"><h3>🌐 Velocity and tunnels</h3><p>Create a Velocity proxy, securely route Paper backends through modern forwarding, and manage a Playit relay agent from the dashboard.</p></td>
  </tr>
</table>

## Getting started

1. Download <a href="https://raw.githubusercontent.com/Sayanide-redmi/Nodra---PC/main/releases/Nodra.exe"><strong>Nodra for Windows</strong></a>.
2. Run `Nodra.exe`. Python and the desktop dependencies are included.
3. Choose **Create server** or **Import folder** and select your server on the **Servers** page.
4. Configure it, press **Start** on the dashboard, and join using the address shown there.

### Velocity and private public access

Nodra can create a **Velocity** proxy profile and route a stopped **Paper** backend through Velocity modern forwarding. It backs up the affected config files, puts the Paper backend on `127.0.0.1`, and keeps the proxy listener on loopback.

For players outside your home network, the Dashboard includes an optional **Playit** tunnel agent. Download and launch the signed agent, finish its account claim, then create a Minecraft Java TCP tunnel in Playit with the local endpoint shown by Nodra and **Proxy Protocol: None**. Paste the assigned public hostname into Nodra and enable **Start Playit automatically when this server starts**. Players can then join through the relay address without needing your router to forward the Minecraft port.

Playit is a third-party relay, not a service hosted by Nodra. You create and manage the tunnel in your Playit account; Nodra downloads the official Windows agent, checks its published SHA-256 digest, and manages starting it. The relay hostname hides your home address from players using that route, while Playit itself still sees the connection source. Velocity's automatic backend setup currently targets Paper; Fabric and Forge backends need their compatible forwarding mods configured separately.

## Build from source

On Windows, install **Python 3.12**, open this folder, and run:

```bat
build_nodra.bat
```

The script installs the build requirements, creates the Nodra icon and splash assets, and packages a one-file executable with PyInstaller. It writes the result to `dist\Nodra.exe`; if that file is open, it writes `dist\Nodra-update.exe` instead.

For development, install `requirements.txt` and start the app with `python run.py`.

## Project map

| Path | Contents |
| --- | --- |
| `blockconsole/` | Desktop interface and server-management modules |
| `tests/` | Automated project tests |
| `docs/` | GitHub Pages landing page and README artwork |
| `releases/Nodra.exe` | Current Windows x64 download |
| `build_nodra.bat` | Repeatable Windows packaging script |

<details>
  <summary><strong>More about Nodra</strong></summary>
  <br>
  <ul>
    <li>Nodra means <em>Network Operations &amp; Deployment Runtime Administration</em>.</li>
    <li>Server folders and worlds are not packed into the executable.</li>
    <li>The current executable is built for Windows x64.</li>
    <li>This repository does not include a license yet. Choose one before presenting the source as open source.</li>
    <li>The Android preview is maintained separately from this PC repository.</li>
  </ul>
</details>

<hr>
<div align="center"><sub>Your servers. Your infrastructure. Your control.</sub></div>
