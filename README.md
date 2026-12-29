<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/hero.png">
  <img width="100%" src="docs/hero.webp" alt="Three clay mouse pointers with eyes jump across big keys that spell mlabesss.">
</picture>

# mlabesss Computer Use

Your AI agent gets its own mouse and keyboard for Windows apps.

For Claude Code, Codex and any command line. Free and open source.

**[Install](#install)** · [Commands](#it-clicks-by-name) · [Safety](#one-button-stops-them-all) · [Reference](REFERENCE.md)

<br>

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/yours.png">
  <img width="100%" src="docs/yours.webp" alt="A white mouse pointer with sunglasses floats in a swim ring.">
</picture>

## Yours stays free

The agent works in the app you name. Your cursor doesn't move and your window stays in front, so you just carry on.

Every agent has its own pointer and colour. This is a real recording, two agents in two apps at the same time:

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/demo-still.png">
  <img width="100%" src="docs/demo.webp" alt="Two app windows. A blue pointer named claude fills in a shopping list while an orange pointer named codex switches on settings in a music player.">
</picture>

<br>

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/switches.png">
  <img width="100%" src="docs/switches.webp" alt="An orange pointer rides the knob of a big switch until it turns green, then jumps to the next one.">
</picture>

## It clicks by name

No guessing where a button is. The agent reads what is on screen as text and says what it wants:

```powershell
look --title "Player"                      # what is on screen
click "Settings"                           # click it by its label
type "Lemons" --into "New item" --enter    # type, and check that it arrived
set "Crossfade" on                         # leaves it alone if it is on already
scroll to "Weekly summary"
```

After each step it is told what changed. If a label doesn't exist, it gets the closest ones. It rarely needs a screenshot.

<details>
<summary><b>All commands</b></summary>

<br>

| Command | What it does |
|---|---|
| `look` | Lists buttons, fields and switches with their state |
| `click "Label"` | Clicks. `dclick`, `rclick` and `hover` work the same way |
| `type "text" --into "Field"` | Types and checks the result. `--clear` empties the field first |
| `set "Label" on` | Switches something on or off |
| `scroll down 5`, `scroll to "Label"` | Scrolls |
| `key ctrl+s`, `drag`, `wait "text"` | Keys, dragging, waiting |
| `shot out.png` | Takes a picture of the app |
| `release` | Gives the app back to you |

Join steps with `then` to do them in one go. To type them yourself, put the Python and the script in front:

```powershell
$PY = ".venv\Scripts\python.exe"; $VUI = "mlabesss-computer-use.py"
& $PY $VUI click "Settings" then type "sound" --into "Search" then set "Crossfade" on --title "Player"
```

It can also [record an app and measure its animations](REFERENCE.md#recording-and-animation-timing).

</details>

<br>

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/stop.png">
  <img width="100%" src="docs/stop.png" alt="The white pointer jumps on a big red button and all the coloured pointers fall over.">
</picture>

## One button stops them all

Press **Ctrl+Alt+F12** while a glow is visible. Every app is yours again, and nothing continues until you allow it.

- An agent can do in an app whatever you can do there. Watch it when it matters.
- **Keep it away from online games with anti-cheat.** It adds code to the app it operates, and that can get you banned.
- Password fields are never read.
- The tool itself sends nothing over the internet. Your agent does see the text and pictures it asks for.

## Install

You need Windows 10 or 11 and [Python](https://www.python.org/downloads/windows/) 3.11 or newer (64 bit). No admin rights.

```powershell
git clone https://github.com/aywalh/mlabesss-computer-use
cd mlabesss-computer-use
powershell -ExecutionPolicy Bypass -File install.ps1
```

This adds the skill to Claude Code and Codex if they are on your PC. Keep the folder where it is, the skill links to it.

Then start a new chat and ask for something:

> Open the settings in my music player and turn on crossfade.

To remove it, run the last command again with `-Uninstall` at the end.

## How it works

A small [Frida](https://frida.re) script inside the app answers its questions about mouse, keys and focus. Clicks and keys arrive as normal window messages. Labels come from Windows UI Automation, the same interface screen readers use.

Electron apps work. Chrome, Edge and other current Chromium browsers block it. Games and apps without labels are used by screenshot and position. [All limits](REFERENCE.md#limits)

Want to check it on your PC? `.venv\Scripts\python.exe selftest\selftest.py` builds a small test app and tries every feature on it.

<br>

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/crew.png">
  <img width="100%" src="docs/crew.png" alt="Five pointers in a row do the wave.">
</picture>

[Report a bug](https://github.com/aywalh/mlabesss-computer-use/issues) · [What's new](CHANGELOG.md) · [MIT License](LICENSE) · Made by [aywalh](https://github.com/aywalh)
