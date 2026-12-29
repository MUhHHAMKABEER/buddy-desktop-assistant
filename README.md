# Buddy - a tiny desktop robot assistant for Windows

![Buddy from all sides](robot-character/robot_turnaround.png)

Buddy stands in the bottom-right corner of your screen and shows the time. Say **"Hey Buddy"** and tell him what
you need. He answers out loud in a small robot voice. It runs on an ordinary laptop with no graphics card.

## What he can do

| Say | He does |
|---|---|
| "Open YouTube", "open my Projects folder" | Opens apps, websites and folders |
| "Search Google for ...", "volume up", "take a screenshot" | Searches and controls the PC |
| "Create a folder named Notes" | Makes folders |
| "Remind me in ten minutes to drink water" | Timers and reminders |
| "Who was Alan Turing?" | Answers general questions |
| "What's on my screen?" | Looks at your screen and tells you |
| "Use the cursor to open Notepad and write a list" | Works the mouse and keyboard with his own pointer |
| "Move to the next screen" | Hops to your other monitor |

After each answer he listens a few seconds for the next question, and his bubble shows what he heard.

## Set up

1. Install [uv](https://docs.astral.sh/uv/).
2. `powershell -ExecutionPolicy Bypass -File setup.ps1`
3. Optional, for questions, screen and cursor features: put a [Groq](https://console.groq.com) API key in
   `voice-assistant\.env`.
4. Double-click `voice-assistant\Start Buddy.cmd`.

All commands and settings are in the [guide](voice-assistant/GUIDE.md).

## Privacy

Hearing the name, speech recognition and the voice all run on your PC. With a Groq key:

- **Questions** send their text and the last few questions and answers.
- **"What's on my screen"** sends a picture of the active screen, only when you ask.
- **Cursor tasks** send the task and the names of the buttons in the active window.

Cursor tasks stop on **Esc** or when you move the mouse. Buddy points at, but does not press, buttons that send,
delete, pay or publish. These are simple guard rails, not a guarantee: watch him while he works.

## Built with

[faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Vosk](https://alphacephei.com/vosk/), Windows speech,
Tkinter and Groq.
