# mlabesss Computer Use

Your AI agent gets its own mouse and keyboard for Windows apps. You keep yours.

It clicks, types and scrolls in the app you name while you carry on working in another one. Your cursor doesn't move and your window stays in front. Made for Claude Code and Codex, and it works from any command line.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/demo-still.png">
  <img width="100%" src="docs/demo.webp" alt="Two app windows side by side. A blue pointer named claude fills in a shopping list while an orange pointer named codex switches on settings in a music player.">
</picture>

*Two agents, two apps, at the same time. Each has its own pointer and colour, so you can see who is doing what.*

[Install](#install) · [Commands](#commands) · [Safety](#safety) · [How it works](#how-it-works) · [Reference](REFERENCE.md)

## Install

You need Windows 10 or 11 and [Python](https://www.python.org/downloads/windows/) 3.11 or newer (64 bit). No admin rights.

```powershell
git clone https://github.com/aywalh/mlabesss-computer-use
cd mlabesss-computer-use
powershell -ExecutionPolicy Bypass -File install.ps1
```

This sets up a Python environment inside the folder and adds the skill to Claude Code and Codex if they are on your PC. Keep the folder where it is: the skill links to it.

Then start a new chat and ask for something:

> Open the settings in my music player and turn on crossfade.

To remove it, run the same command with `-Uninstall` at the end.

## Commands

The agent reads [SKILL.md](SKILL.md) and knows these on its own. You can also type them yourself:

```powershell
$PY = ".venv\Scripts\python.exe"; $VUI = "mlabesss-computer-use.py"

& $PY $VUI look --title "Player"
& $PY $VUI set "Crossfade" on
& $PY $VUI type "Lemons" --into "New item" --enter
& $PY $VUI release
```

| Command | What it does |
|---|---|
| `look` | Lists what is on screen as text: buttons, fields, switches and their state |
| `click "Label"` | Clicks by label. `dclick`, `rclick` and `hover` work the same way |
| `type "text" --into "Field"` | Types and checks that the text arrived |
| `set "Label" on` | Switches something on or off, and leaves it alone if it already is |
| `scroll to "Label"` | Scrolls until it is visible |
| `key ctrl+s`, `drag`, `wait "text"` | Keys, dragging, waiting |
| `shot out.png` | Takes a picture of the app |
| `release` | Gives the app back to you |

Join steps with `then` to do them in one go:

```powershell
& $PY $VUI click "Settings" then type "sound" --into "Search" then set "Crossfade" on --title "Player"
```

After each command the agent is told what changed on screen. If a label doesn't exist, it gets the closest ones instead of a guess. That keeps it from clicking blindly, and it rarely needs a screenshot.

It can also [record an app and measure its animations](REFERENCE.md#recording-and-animation-timing).

## Safety

- **Stop everything:** press **Ctrl+Alt+F12** while a glow is visible. Every app is yours again, and nothing continues until you allow it.
- An agent can do in an app whatever you can do there. Watch it when it matters.
- **Keep it away from online games with anti-cheat.** It adds code to the app it operates, and that can get you banned.
- Password fields are never read. The tool itself sends nothing over the internet. Your agent does see the text and pictures it asks for.

## How it works

A small [Frida](https://frida.re) script inside the app answers its questions about mouse, keys and focus. Clicks and keys arrive as normal window messages. Labels come from Windows UI Automation, the same interface screen readers use.

Chrome, Edge and other current Chromium browsers block this. Electron apps work. Games and apps without labels are used by screenshot and position. More in the [reference](REFERENCE.md#limits).

## Test it

```powershell
.venv\Scripts\python.exe selftest\selftest.py
```

Builds a small test app and checks every feature on it, in 64 and 32 bit. Takes about a minute and needs a 1920x1080 screen.

## License

[MIT](LICENSE), made by [aywalh](https://github.com/aywalh). Frida and Pillow are installed separately and have their own licenses.
