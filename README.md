# mlabesss Computer Use

<p>
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/run-top-still.webp">
  <img align="top" width="100%" src="docs/run-top.webp" alt="Yellow, green and blue mouse pointers with eyes hop down a staircase of keys that spell mlabesss.">
</picture>
<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 1279px)" srcset="docs/run-small-still.webp">
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/run-still.webp">
  <source media="(max-width: 1279px)" srcset="docs/run-small.webp">
  <img align="right" width="400" src="docs/run.webp" alt="The pointers run on down the page: they slide down a loading bar, ride a switch until it turns green, take a loading ring like a big wheel, sneak past behind a window, bounce off a red button and dive into a pool, where a white pointer with sunglasses floats in a swim ring.">
</picture>
</p>

Your AI agent gets its own mouse and keyboard for Windows apps. Yours stays free.

For Claude Code, Codex and any command line. Free and open source.

**[Install](#install)** · [All commands](#all-commands) · [Reference](REFERENCE.md)

### It clicks by name

No guessing where a button is. The agent reads what is on screen as text and says what it wants:

```powershell
look --title "Player"
click "Settings"
type "Lemons" --into "New item"
set "Crossfade" on
scroll to "Weekly summary"
```

`set` leaves a switch alone if it is on already. `type` checks that the text arrived.

<br>

### It waits its turn

Apps take a moment. After each step the tool waits until the app has reacted, then tells the agent what changed:

```
'Crossfade' is now on
new on screen:
  text    328,364  'Coffee beans'
  button  718,147  'Add'
```

If a label doesn't exist, the agent gets the closest ones. It rarely needs a screenshot.

<br>

### It works behind your window

The agent works in the app you name, even when other windows cover it. Your cursor doesn't move and your window stays in front, so you just keep typing.

Several agents can work at once, each in its own app. Every one has its own pointer, colour and glow, so you see who is doing what.

<br><br>

### One button stops them all

Press **Ctrl+Alt+F12** while a glow is visible. Every app is yours again, and nothing continues until you allow it.

An agent can do in an app whatever you can do there. Watch it when it matters.

Password fields are never read. The tool sends nothing about you over the internet; once a day it asks GitHub whether there is a new version, and `update off` stops even that. Your agent does see the text and pictures it asks for.

**Keep it away from online games with anti-cheat.** It adds code to the app it operates, and that can get you banned.

<br>

### And you?

You have the afternoon off.

<br clear="all">

## See it for real

Two agents, two apps, at the same time. Nothing here is drawn, this is a recording.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/demo-still.png">
  <img width="100%" src="docs/demo.webp" alt="Two app windows. A blue pointer named claude fills in a shopping list while an orange pointer named codex switches on settings in a music player.">
</picture>

## All commands

| Command | What it does |
|---|---|
| `look` | Lists buttons, fields and switches with their state |
| `click "Label"` | Clicks. `dclick`, `rclick` and `hover` work the same way |
| `type "text" --into "Field"` | Types and checks the result. `--clear` empties the field first, `--enter` confirms |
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

<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 1279px)" srcset="docs/low-small-still.webp">
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/low-still.webp">
  <source media="(max-width: 1279px)" srcset="docs/low-small.webp">
  <img align="right" width="400" src="docs/low.webp" alt="The run goes on: pointers jump out of a folder, bounce on two chat bubbles, ride a slider down and land on a check box that turns green.">
</picture>

### Install

You need Windows 10 or 11 and [Python](https://www.python.org/downloads/windows/) 3.11 or newer (64 bit). No admin rights.

```powershell
git clone https://github.com/aywalh/mlabesss-computer-use
cd mlabesss-computer-use
powershell -ExecutionPolicy Bypass -File install.ps1
```

This adds the skill to Claude Code and Codex if they are on your PC. Keep the folder where it is, the skill links to it.

When a new version is out, your agent tells you. Say yes, or run it yourself:

```powershell
.venv\Scripts\python.exe mlabesss-computer-use.py update
```

If the new version doesn't work on your PC, the old one comes back by itself.

To remove it, run the `install.ps1` command again with `-Uninstall` at the end.

### Ask for something

Start a new chat and say what you want:

> Open the settings in my music player and turn on crossfade.

### How it works

A small [Frida](https://frida.re) script inside the app answers its questions about mouse, keys and focus. Clicks and keys arrive as normal window messages. Labels come from Windows UI Automation, the same interface screen readers use.

Electron apps work. Chrome, Edge and other current Chromium browsers block it. Games and apps without labels are used by screenshot and position. [All limits](REFERENCE.md#limits)

### Check it on your PC

This builds a small test app and tries every feature on it:

```powershell
.venv\Scripts\python.exe selftest\selftest.py
```

<p>
<br clear="all">
<picture>
  <source media="(prefers-reduced-motion: reduce) and (max-width: 1279px)" srcset="docs/end-small-still.webp">
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/end-still.webp">
  <source media="(max-width: 1279px)" srcset="docs/end-small.webp">
  <img align="top" width="100%" src="docs/end.webp" alt="The pointers run along keys that spell aywalh and click a red mouse at the end of the cord.">
</picture>
</p>

<p align="center">Made by <a href="https://github.com/aywalh"><b>aywalh</b></a><br><a href="https://github.com/aywalh/mlabesss-computer-use/issues">Report a bug</a> · <a href="CHANGELOG.md">What's new</a> · <a href="LICENSE">MIT License</a></p>
