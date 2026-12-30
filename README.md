# Buddy - a tiny desktop robot assistant for Windows

![Buddy, the lantern-keeper](robot-character/sprites/keeper/awake.png)

Buddy is a little hooded lantern-keeper who stands in the bottom-right corner of your screen, with the time inside
his hood and your battery level on his lantern. Say **"Hey Buddy"** and tell him what
you need. He answers out loud in a small robot voice. It runs on an ordinary laptop with no graphics card.

## What he can do

| Say | He does |
|---|---|
| "Open Chrome and open a new tab" | Opens or switches to apps, one step after another |
| "Open the holiday part 1 video from downloads" | Opens your videos, photos and documents |
| "Search YouTube for lofi", "volume up", "take a screenshot" | Searches and controls the PC |
| "Change the screen time to ten minutes" | Sets how long the screen stays on |
| "Create a folder named Notes" | Makes folders |
| "Remind me in ten minutes to drink water" | Timers and reminders |
| "Who was Alan Turing?" | Answers general questions |
| "What's on my screen?", "What am I holding?" | Looks at your screen or through your camera |
| "Use the cursor to open Notepad and write a list" | Works the mouse and keyboard with his own pointer |
| "What apps are open?", "Move to the next screen" | Knows what is running and hops monitors |
| "I love you", "Tell me a joke" | Reacts with emotions: heart eyes, laughing, blushing and more |
| "No no no" | Stops what he is doing and listens |
| "Tell the website session to run the tests" | Types it into that Claude session, sends it when you say yes |
| "Brief me" | Date, battery, reminders, and calendar and unread mail if you connect them |
| "Undo that" | Reverses the last change |

He also asks before risky or unclear actions, hops onto an auto-hiding taskbar, and speaks up about low battery,
breaks, meetings and finished Claude Code sessions.

After each answer he listens a few seconds for the next question, and his bubble shows what he heard.

## Set up

1. Install [uv](https://docs.astral.sh/uv/).
2. `powershell -ExecutionPolicy Bypass -File setup.ps1`
3. Optional, for questions, screen and cursor features: put a [Groq](https://console.groq.com) API key in
   `voice-assistant\.env`.
4. Double-click `voice-assistant\Start Buddy.cmd`.
5. Optional: run `voice-assistant\autostart.ps1` to start him with Windows.

The camera name in `config.json` (`camera`) may need changing to yours.

All commands and settings are in the [guide](voice-assistant/GUIDE.md).

## Privacy

Hearing the name runs on your PC. With a Groq key:

- **Questions** send their text and the last few questions and answers.
- **Misheard-word repair** (`fix_hearing`, on) sends the text of what you say after waking him, unless it is a
  simple control. This can include people talking nearby.
- **"What's on my screen" / camera** send one picture, only when you ask.
- **Cursor tasks** send the task, the open apps and the names of the buttons in the active window.
- **Natural voice** (`natural_voice`, on) sends the text of his replies, once you accept the voice model's terms.
- **Better hearing** (`cloud_speech`, on) sends the recording of each command. Hearing the name stays local.

Cursor tasks stop on **Esc** or when you move the mouse. Buddy points at, but does not press, buttons that send,
delete, pay or publish. These are simple guard rails, not a guarantee: watch him while he works.

## Built with

[faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Vosk](https://alphacephei.com/vosk/), Windows speech,
Tkinter and Groq.
