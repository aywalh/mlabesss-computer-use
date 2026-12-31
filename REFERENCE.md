# Reference

The short guide is [SKILL.md](SKILL.md). This file has the details. In the examples `$PY` is `.venv/Scripts/python.exe` and `$VUI` is `mlabesss-computer-use.py`. `$PY $VUI help` prints every command.

## Which window

`--hwnd H`, `--pid N`, `--proc name` or `--title "text"`. Without `--hwnd` the largest matching visible window is used. The plain commands remember the last window, so later calls need no target.

```
$PY $VUI windows --proc App      every visible window: hwnd, title, position, size; * = default pick
```

`--hwnd A,B` or `--pid N,M` address several windows in `shot`, `do`, `claim` and `release`.

## Looking

- `look [text]` and `inspect` list the labelled controls as text. `inspect` also takes `--filter text`, `--all` (unnamed, scrolled away and covered ones too) and `--json`. Password fields are never read.
- `shot out.png` saves a picture. `--scale 0.5` and `--crop x,y,w,h` keep it small; the output says how to convert coordinates back. When another window covers the app, the app's own content is taken instead, so nothing foreign gets into the picture. `--pw` always does it that way.
- `do ... --shot out.png` acts and takes the picture in one call.

Coordinates are pixels inside the window, title bar included, and the same everywhere.

## JSON steps

`do` performs a list of steps, inline or from a file. The plain commands are built on it.

```
$PY $VUI do '[["click",420,180],["type","hello"],["key","enter"]]' --proc App
```

| Step | Meaning |
|---|---|
| `["move",x,y,ms]` | Glide to a point; without ms it jumps |
| `["click",x,y]`, `dclick`, `rclick`, `mclick` | Left, double, right, middle click. Last argument optional: `"ctrl"`, `"shift"`, `"ctrl+shift"` |
| `["down"]`, `["up"]` | Hold or let go of the left button; with `move` in between it drags |
| `["wheel",n]`, `["hwheel",n]` | Scroll n notches; positive is down or right |
| `["key","ctrl+t"]` | Key combination |
| `["type","text"]` | Text of any length; it is read back and the step fails if it did not arrive |
| `["clicktext","Label",n,how]` | Click by label; `n` = which match (0 = the only one), `how` = `left`, `right`, `double` or `hover` |
| `["set","Label","on"]` | Bring a switch into that state |
| `["scrollto","Label"]` | Scroll until the label is visible |
| `["clickuntil",x,y,"text",ms]` | Click again until a window or label with that text appears |
| `["waitfor","text",ms]`, `["waitidle",ms]` | Wait for a window or label, or until the picture stands still |
| `["file","C:\\full\\path"]` | Fill in and confirm an open Windows file dialog, right after the click that opens it |
| `["leave"]`, `["wait",ms]` | Take the mouse out of the window; pause |

`do` reports the changed area, new windows and confirmed text. Exit code 1 and `FAILED` mean that a step did not work and the later ones were skipped. The virtual mouse stays where it is until the next command or `release`.

## Starting and placing apps

```
$PY $VUI start "C:\path\App.exe" --cwd "C:\path" --size 1400x860
$PY $VUI place --proc App --at 0,0 --size 950x1000
$PY $VUI stop --proc App                                   closes it politely
```

By default windows on every monitor can be used. To keep agents on one monitor, write its corners into `monitor.txt` next to the script, for example `1920,0,3840,1080`, or set `VUI_MON`. Windows outside are then refused.

## Recording and animation timing

```
$PY $VUI run scenario.json --proc App --dur 2 --out vui-out/test
$PY $VUI analyze vui-out/test 220 140 1380 270
```

`run` plays the steps and records about 45 pictures per second as `NNN_TTTTms.png`, plus `steps.txt` with the time of every action. `analyze` tells when a region starts and stops changing, so an animation can be measured to about one frame (20 to 25 ms). Templates are in `scenarios/`. If a window moves over the app during a recording, all pictures are thrown away.

## Several agents and apps

Each Claude Code or Codex session gets its own name, colour, pointer and glow. `--agent NAME` or `VUI_AGENT` sets the name, `--task "two words"` the text below it. One app belongs to one agent at a time; others get "busy". It is free again after `release` or 60 seconds without an action.

```
$PY $VUI agents                               who uses which app right now
$PY $VUI claim --hwnd A,B --task "compare"    reserve apps
$PY $VUI pointer off --all                    hide the pointers until the next action
```

One small background process draws pointer and glow for all agents. It ends one second after the last app was given back; after that nothing of the tool is running. Pointer and glow are separate windows that let clicks through and do not show up in screenshots. `VUI_DEMO=1` makes them visible for screen recorders.

## Emergency stop

`panic`, or Ctrl+Alt+F12 while a glow is visible, hands every app back at once. After that every action is refused until `resume`. An agent runs `resume` only when the user agrees.

If an app does not confirm that it is free again, `panic` and `release` say so and end with exit code 1.

## Updates

```
$PY $VUI update          install the newest release
$PY $VUI update check    only ask which one is the newest
$PY $VUI update off      no daily look any more (`on` brings it back)
```

Only published releases are installed, never unfinished work from the repository. Packages are checked against the hashes in `requirements.txt`. The new version then has to pass `check` on this PC; if it fails, the old one is put back. Files you changed yourself stop the update instead of being overwritten. It needs the folder from `git clone`.

Once a day, after a `release`, a separate process opens the address of the newest release on GitHub. It sends the name of this tool and nothing else, and it never installs anything.

## How it works

After every action the tool watches the app instead of waiting a fixed time: it is done when the picture stands still and the labels have changed. If nothing changes, it moves the virtual mouse onto the same spot once, because browsers on a busy PC sometimes hold back the finished picture until the next input. An app that is still computing gets up to 2.5 seconds, one that rests about 0.6.


A small [Frida](https://frida.re) script in the target app answers its questions about mouse position, pressed keys and focus. The input itself arrives as normal window messages. The real cursor, keyboard and foreground window stay with the user. Labels come from Windows UI Automation; in Chromium and Electron apps the tool also asks the page what is really on top at a point, so it does not click through a dialog.

The hooks are installed once and stay idle after `release`. Restarting the app removes them.

## Limits

- Chrome, Edge and other current Chromium browsers block added code. Use browser tools for web pages. Electron apps work.
- Apps running as administrator need an administrator terminal.
- Packaged Store apps may start through a helper process; find the real window with `windows`.
- Games and apps that draw everything themselves have no labels. Use `shot` and coordinates.
- Anti-cheat software can treat this as tampering. Keep away from such games.

## Self-test

```
$PY selftest/selftest.py 64
$PY selftest/selftest.py 32
$PY selftest/updatetest.py
```

Builds a small test app with the C# compiler that comes with Windows and checks every feature against it. Needs a 1920x1080 screen. Run both after every change.
