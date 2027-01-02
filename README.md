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
| "Watch me" | Learns a boring job by watching you do it once; next time you only say its name. Passwords are never kept |
| "Move to the other screen", "stick to the left side" | Jumps across or holds on to an edge, like a drop of black liquid |
| "Message Ali that I'm late" | Opens that chat in WhatsApp with the words typed, and asks before sending (after "learn my contacts") |
| "Which YouTube tabs do I have open?", "open the second one" | Shows your browser tabs with pictures and numbers |
| "Continue where I left off" | Brings back the apps, folders and pages you had open |
| "When is the next prayer?", "I spent 500 on lunch", "wake me at 5" | Prayer times, money, an alarm, packing lists, deadlines |
| "Open the notch", "show my week" | The song with its cover, your next seven days, your shelf and newest screenshots. Pull a file out into any app |
| Click the circle beside him | The control panel: song, week, files, activity, money, prayers, clock and timer, to-do list, network, unlocks and news, each in a tab |
| "Skip forward 30 seconds", "go to 2:30" | Moves in the video or song that plays |
| "Lock it", "lock it in five minutes" | Locks the laptop, now or later |
| "Who used my laptop?" | One camera photo each time it is unlocked, kept 7 days on the laptop. Off until you switch it on |
| "Remember my face", "that was Ali" | Then the unlock photos say who it was. Only numbers made from a face are kept, on the laptop. A guess, not a lock |
| "Network speed", "how fast is my internet?" | What goes through the internet right now, how much today, and a real test when you ask |
| "What time is it in London?", "when it's 5 PM in New York, what time is it here?" | World clock: times, differences, up to six cities on a card. Works offline |
| "Show my clipboard", "paste the second one", "find the link I copied from Chrome" | The last 30 things you copied. In memory only; password managers and likely passwords are left out |
| "What does this mean?" | Explains the words you marked with the mouse, or copied |
| "Show me the mirror", "what is connected?" | A quick look at yourself; your Bluetooth devices and their battery |
| "What's new?", "version history" | Every update has a name and a number |
| "Bye", "leave me alone" | Goes silent at once, until you call him |

Small extras appear only when needed: volume, brightness and switches as blocks on the left edge (Windows' own pop-up stays away), your Claude plan usage on the right edge,
and a circle beside the notch that takes you back to the last window.

## Set up

1. Install [uv](https://docs.astral.sh/uv/).
2. `powershell -ExecutionPolicy Bypass -File setup.ps1`
3. Optional, for questions and everything that needs understanding: put a [Groq](https://console.groq.com) API key in
   `voice-assistant\.env`.
4. Double-click `voice-assistant\Start Buddy.cmd`.
5. Optional: run `voice-assistant\autostart.ps1` to start him when you sign in.

The natural voices, the face finder (YuNet) and the model that tells your voice from others (WeSpeaker) are separate downloads that are
not in this repository. Without them he uses the Windows voice, doesn't follow your head, and listens to everyone. Following your head
from screen to screen keeps the camera on, so it is off here: `follow_face` in `config.json`. Photos at every unlock are off too: `unlock_photos`. Tell the people who use your laptop before you switch them on. The camera
name in `config.json` (`camera`) may need changing to yours.

All commands and settings are in the [guide](voice-assistant/GUIDE.md), the look in [DESIGN.md](voice-assistant/DESIGN.md),
fonts and colours in [STYLE.md](voice-assistant/STYLE.md).

## Privacy

Hearing his name, finding folders and files, your contacts, the jobs he learned, your voice, camera pictures for following your head, and
the memory database, and the mirror all stay on your PC. WhatsApp messages are only counted, never read out. With a Groq key:

- **Commands** send their recording, their words, and the names of your open windows and Claude sessions. Private windows are left out.
- **Questions** also send the last few questions and answers, and the few best matches from his memory.
- **"What's going on", "what's on my screen", "check my latest screenshot" and the camera** send one picture, only when you ask.
- **Questions about marked or copied text** send those words, only when you ask; what looks like a password is not sent.
- **A speed test** loads and sends empty data at Cloudflare's public speed test, only when you ask (no key needed).
- **Cursor tasks** send the task, the open apps and the names of the buttons in the active window.

He clicks only in an app you named, pointed at, or that he opened for the task. Cursor tasks stop on **Esc** or when you move the
mouse. He points at, but does not press, buttons that send, delete, pay or publish. These are simple guard rails, not a
guarantee: watch him while he works.

## Built with

[faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Vosk](https://alphacephei.com/vosk/), Pillow, Win32 and Groq. Optional models:
[YuNet](https://github.com/opencv/opencv_zoo) (MIT), [SFace](https://huggingface.co/opencv/face_recognition_sface) (Apache 2.0) and [WeSpeaker](https://github.com/wenet-e2e/wespeaker) ResNet34-LM (CC BY 4.0). The
earlier desktop figure is still in `robot-character`.
