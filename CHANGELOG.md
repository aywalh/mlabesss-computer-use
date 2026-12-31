# Changelog

## 1.1.0

- Much faster. The tool watches whether the app is still working instead of waiting a fixed time, and reads the screen less often.
- Tells the truth in Electron apps on a busy PC: a click that worked is no longer reported as "nothing changed".
- Pointer and glow come from one small process instead of several. It ends one second after the last `release`, then nothing of the tool is running.
- `update` installs the newest release and goes back to the old one if something is wrong with it. Once a day the tool looks whether there is one; `update off` stops that. From 1.0.0 you get here once with `git pull`; after that `update` does it.
- The emergency stop and `release` check that the app really is free again, and say so if not.
- `scroll to` finds entries in small lists and jumps to them directly where the app allows it.
- Long text is confirmed as long as it keeps arriving, also in web pages that report their focus late.

## 1.0.0

First version: plain commands with `then`, clicking by label, checked typing and switches, pointer and glow per agent, several apps at once, recordings with animation timing, emergency stop, installer for Claude Code and Codex.
