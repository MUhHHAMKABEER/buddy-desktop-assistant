# Voice Assistant

Push-to-talk dictation and voice commands for this laptop. It runs fully on the
processor (no graphics card needed) and nothing you say is sent online.

## Start

Double-click **Start Voice Assistant.cmd**. Wait for three rising beeps ("Ready").
Closing that window stops the assistant.

## Use

| Hold this | Speak, then let go | What happens |
|---|---|---|
| **Right Alt** | "Hey, I'll send the report tonight." | The words are typed where your cursor is |
| **Right Ctrl** | "Open Chrome" | Runs the command |

Beeps: high = listening, low = got it, two quick = command done, long low = didn't understand.
Holding for less than 0.3 s, or pressing another key while holding (e.g. Right Ctrl+C), is ignored.

### Commands you can say

- **Open** an app or site: "open chrome", "open whatsapp", "open youtube", "open gmail",
  "open file explorer", "open downloads", "open settings", "open github dot com",
  or any installed app by its Start-menu name ("open vlc").
- **Search**: "search for OSI model", "google weather in Rawalpindi",
  "search youtube for lofi beats", "play coke studio on youtube".
- **Sound / media**: "volume up", "volume down", "mute", "pause", "play", "next song", "previous song".
- **Windows**: "show desktop", "take a screenshot", "close this window", "switch window",
  "new tab", "lock my laptop".
- **Type**: "type see you at 5" types that text.
- **Folders**: "create a folder named Projects", "make a new folder called Notes in documents"
  (Desktop unless you say documents or downloads; an existing folder is left as it is).

Add your own apps and websites in `config.json` under `apps` and `sites`.

## Settings (`config.json`)

- `dictation_model` / `command_model`: `tiny.en` (fastest), `base.en` (more accurate).
  `small.en` was measured at ~11 s per sentence on this laptop: too slow.
- `dictation_key` / `command_key`: `right_alt`, `right_ctrl`, `right_shift`, `f7`–`f10`, `scroll_lock`, `pause`.
- `beeps`: `true` / `false`.

`assistant.log` records times and commands, never the text you dictate.

## Test the command parser

```
.venv\Scripts\python.exe test_commands.py
```

## Buddy - the desktop robot (buddy.py)

Double-click **Start Buddy.cmd**. A tiny 2D robot stands in the bottom-right corner.

- Say **"Buddy"** and then your task, e.g. "Buddy, open YouTube", "Buddy, what time is it?".
  You can say it in one breath or pause after the name.
- Or **click** him to wake him up. **Drag** him to move him. **Right-click** for Listen / Sleep / Quit.
- He answers out loud (Windows voice) and in a speech bubble, with a face + hand gesture
  and a sound for every move: wave hello, hand to ear when listening, hand on chin when
  thinking, arms up when done, slumped when something fails.
- Right Alt (dictation) and Right Ctrl (command) still work while he runs.
- Extra things he understands: time, date, battery, "who are you", "what can you do",
  "tell me a joke", "thank you", "go to sleep", hello / how are you (he then listens again).

Settings in config.json: `wake_words`, `voice` ("Microsoft David Desktop" or "Microsoft Zira Desktop"),
`voice_rate`, `voice_pitch` (higher = smaller robot), `voice_robot` (0 = plain, 0.6 = very metallic), `speak_replies`, `sounds`, `buddy_cursor_times` (height compared with your mouse arrow), `mic_gate`, `mic_gate_max`.
On standby he stands completely still, his face shows the time and he holds a little screen with your battery level (⚡ while charging).
Only one of Buddy / the plain voice assistant can run at a time.
The name is heard by Vosk (models/vosk-model-small-en-us-0.15, offline).
His pictures are drawn from robot-character/make_sheet.py by robot-character/make_sprites.py.

**Conversation:** after each answer he listens for 7 more seconds (`follow_up_seconds`), so you can ask the
next thing without saying his name. He remembers the last message (memory.json): "what did I say?",
"what did you say?", "do it again", "open it" (the folder he just made), "on YouTube" (your last search).

**General questions:** anything that isn't a command goes to a Groq model ("who was Alan Turing", "explain TCP").
The question text and the last four questions and answers are sent to Groq; audio and dictation are not.
The key is read from `groq_env_file` (or the GROQ_API_KEY variable). Set `ai_answers` to false to stay offline.

His bubble shows what he heard ("You: ..."). In the listen-again seconds he only acts on commands and on
sentences that sound like questions; anything else is shown as ignored.

**Timers and reminders:** "set a timer for 5 minutes", "remind me in half an hour to drink water",
"remind me at 5 pm to call Ali", "how long is left?", "cancel my timers". They survive a restart, but only
ring while Buddy is running.
**Folders:** "open my Projects folder" (looks on the Desktop, in Documents and Downloads).

**Your screen:** "what's on my screen?", "look at my screen and explain the error". Only when you ask, he takes a
picture of the screen you are working on and sends it to Groq to be read. It is not saved. Close anything private
first, or set `screen_look` to false to turn this off.
**Two screens:** "move to the next screen", "go to the other screen", "come back" (to the main one).

**Cursor tasks:** "use the cursor to open Notepad and write a shopping list", "control my cursor and search YouTube
for lofi", "click on Settings". Buddy's own orange pointer shows where he is going, then your mouse clicks there.
Stop him with **Esc**, by moving your mouse, or by clicking him. He points at but never presses buttons that send,
delete, pay, publish or install, and does not type into password boxes or terminals. The names of the buttons in
your active window are sent to Groq to choose each step. Set `cursor_control` to false to turn it off.

**Misheard words:** unless a sentence is a simple control (volume, lock, "type ..."), its text goes to Groq to repair words that
were misheard, using the meaning. Add names and terms you use to `my_words` in config.json. Set `fix_hearing`
to false to turn this off. Dictation is never sent.

**Camera:** "what do you see on the camera", "what am I holding", "how do I look". He takes one photo, sends it to
Groq to describe it, and does not save it. Set `camera_look` to false to turn this off.

**Look:** `look` in config.json is `keeper` (hooded lantern-keeper, time in the hood, battery on the lantern) or
`robot`.

**Files:** "open the holiday part 1 video from downloads", "play the latest video", "open the project report pdf".
Only videos, pictures, music and documents are opened by voice, never programs.

**Better hearing (off by default):** set `cloud_speech` to true to have your spoken commands turned into text by
Groq's Whisper. The recording of each command is then sent to Groq.

**Cutting him off:** say "no no no", "stop stop" or "Buddy, stop" while he is talking or working. He stops and
listens. With speakers, say it loudly enough to be heard over his voice.

**Natural voice:** with `natural_voice` on, replies are spoken by Groq's Orpheus (the reply text is sent to Groq).
Accept the model's terms once in the Groq console; until then, or when the free limit is used up, the Windows voice
is used.

**Screen timeout:** "change the screen time to ten minutes", "keep my screen on for half an hour", "never turn off
the screen".

**Start with Windows:** run `autostart.ps1` once; `autostart.ps1 -Remove` turns it off.

**Asks first:** before closing a window, before a screen timeout that looks odd, and when he isn't sure what he
heard. Answer "yes" or "no". **Undo:** "undo that" reverses a screen timeout, new folder (if still empty), reminder,
volume, mute, typing or new tab.

**Speaking up:** low or full battery, a break reminder after two hours, meetings ten minutes ahead, and Claude Code
sessions that finish or ask a question. "Be quiet" / "you can talk again". He stays silent in full-screen apps.

**Morning briefing:** the first time you use the laptop between 5 and 12, or say "brief me". For calendar and mail,
fill in `voice-assistant/.env`:

    CALENDAR_ICS_URL=    Google Calendar > calendar settings > Secret address in iCal format
    GMAIL_ADDRESS=
    GMAIL_APP_PASSWORD=  an app password from your Google account

Mail and calendar text is kept out of the log and memory, and is spoken by the Windows voice on this PC.

**Messaging a Claude session:** "tell the website session to run the tests". He types it into that session in the
Claude app, reads it back and sends it only when you say "yes".
