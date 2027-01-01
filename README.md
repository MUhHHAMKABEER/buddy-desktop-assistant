# Buddy - a voice assistant in a notch at the top of your Windows screen

![Buddy's notch](notch.png)

Buddy is a small black notch at the top of the screen, with two eyes, the time, and a ring for battery and Wi-Fi. Say
**"Hey Buddy"** and tell him what you need. He answers out loud, keeps listening for your next question, and stops when you
talk over him. It runs on an ordinary laptop with no graphics card.

## What he can do

| Say | He does |
|---|---|
| "What's going on?" | Looks at every open window and tells you what is happening in each |
| "Check my latest screenshot", "open the screenshot folder" | Finds your folders and newest files anywhere on the laptop |
| "Open my profile on GitHub", "my LinkedIn messages" | Opens your own pages on websites |
| "Open Chrome and search for lofi", "volume up", "dark mode on" | Opens apps, searches, controls the PC |
| "Remind me in ten minutes to drink water", "add milk to my list" | Timers, reminders, lists, notes, habits |
| "What did I ask you yesterday?", "what does my project document say about ..." | Remembers, with a search that stays on the laptop |
| "Check my WhatsApp", "what internet am I on", "my IP address" | Reads it from the laptop itself |
| "What is the photo sorter session working on?" | Knows your Claude Code sessions, and can message them after you say yes |
| "What's on my screen?", "what am I holding?" | Looks at the screen or through the camera, only when asked |
| "Repeat what you said", "change your voice" | Says it again, or swaps voice |
| "Stop", "no no no" | Stops and listens |
| "Bye", "leave me alone" | Goes silent at once, until you call him |

Small extras appear only when needed: volume, brightness and mute on the left edge, your Claude plan usage on the right edge,
and a circle beside the notch that takes you back to the last window.

## Set up

1. Install [uv](https://docs.astral.sh/uv/).
2. `powershell -ExecutionPolicy Bypass -File setup.ps1`
3. Optional, for questions and everything that needs understanding: put a [Groq](https://console.groq.com) API key in
   `voice-assistant\.env`.
4. Double-click `voice-assistant\Start Buddy.cmd`.
5. Optional: run `voice-assistant\autostart.ps1` to start him when you sign in.

The natural voices are separate models that are not in this repository. Without them he uses the Windows voice. The camera
name in `config.json` (`camera`) may need changing to yours.

All commands and settings are in the [guide](voice-assistant/GUIDE.md), the look in [DESIGN.md](voice-assistant/DESIGN.md).

## Privacy

Hearing his name, finding folders and files, reading WhatsApp and the memory database all stay on your PC. With a Groq key:

- **Commands** send their recording, their words, and the names of your open windows and Claude sessions. Private windows are left out.
- **Questions** also send the last few questions and answers, and the few best matches from his memory.
- **"What's going on", "what's on my screen", "check my latest screenshot" and the camera** send one picture, only when you ask.
- **Cursor tasks** send the task, the open apps and the names of the buttons in the active window.

He clicks only in an app you named, pointed at, or that he opened for the task. Cursor tasks stop on **Esc** or when you move the
mouse. He points at, but does not press, buttons that send, delete, pay or publish. These are simple guard rails, not a
guarantee: watch him while he works.

## Built with

[faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Vosk](https://alphacephei.com/vosk/), Pillow, Win32 and Groq. The
earlier desktop figure is still in `robot-character`.
