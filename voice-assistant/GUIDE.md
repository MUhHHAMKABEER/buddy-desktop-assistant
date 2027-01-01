# Voice Assistant

Push-to-talk dictation and voice commands for this laptop. It runs on the processor (no graphics card needed).
Dictation stays on this laptop. Buddy's commands and questions use Groq online: see **What goes online** below.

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
- **Folders**: "create a folder named PLAN", "make a new folder called Notes in documents"
  (Desktop unless you say documents or downloads; an existing folder is left as it is).

Add your own apps and websites in `config.json` under `apps` and `sites`.

## Settings (`config.json`)

- `dictation_model` / `command_model`: `tiny.en` (fastest), `base.en` (more accurate).
  `small.en` was measured at ~11 s per sentence on this laptop: too slow.
- `dictation_key` / `command_key`: `right_alt`, `right_ctrl`, `right_shift`, `f7`–`f10`, `scroll_lock`, `pause`.
- `beeps`: `true` / `false`.

`assistant.log` records times and commands, never the text you dictate.

## Tests

```
.venv\Scripts\python.exe test_commands.py
.venv\Scripts\python.exe test_features.py
.venv\Scripts\python.exe test_simple.py
.venv\Scripts\python.exe test_listening.py 1
.venv\Scripts\python.exe test_listening.py 2
```

The last two play made-up speech into the listening code: whole sentences are kept, and he stops after five seconds.

## Buddy - the notch (buddy.py)

Double-click **Start Buddy.cmd**. A black notch with two eyes sits at the top centre of your screen. At rest it shows
the time, and a ring with your battery level, Wi-Fi and its strength (the four dots). It grows when he listens, works, answers or asks, and the time and the ring stay in the corners.
**Click the ring to change the Wi-Fi** (or say "change the Wi-Fi"): Windows' own list of networks opens. The design rules are in DESIGN.md.

- Say **"Buddy"** and then your task, e.g. "Buddy, open YouTube", "Buddy, what time is it?".
  You can say it in one breath or pause after the name.
- **Click** the notch to talk, or click an answer to close it. **Rest the mouse** on it for the microphone, sleep and
  quick buttons. Hold the **left Ctrl key** for all of these while he is small, because:
- He **makes way for your mouse**: the notch opens around the arrow and your click reaches what is underneath. Lists and
  yes/no questions stay whole so you can press them. "Stop moving away from my mouse" / "get out of my way" switch it.
- **Right-click** for Listen / Sleep / Quit.
- When he asks something, say yes or no, or click **Yes** / **Not now**.
- Right Alt (dictation) and Right Ctrl (command) still work while he runs.
- Extra things he understands: time, date, battery, "who are you", "what can you do",
  "tell me a joke", "thank you", "go to sleep", hello / how are you (he then listens again).
- He hides while a full-screen app is up and has nothing to say. While he works, clicks pass through the notch.

Settings in config.json: `wake_words`, `voice_name` (peter, anna, alan, george or windows), `voice_speed`, `voice_room` (the light room
sound, 0 = none), `listen_seconds`, `language`, `speak_replies`, `sounds`, `eyes` (white, blue, green, yellow, orange, pink,
purple), `mic_gate`, `mic_gate_max`.
Only one of Buddy / the plain voice assistant can run at a time.
The name is heard by Vosk (models/vosk-model-small-en-us-0.15, offline).

**Conversation:** after each answer he listens again, so you can ask the next thing without saying his name. If he hears no
words for 5 seconds (`listen_seconds`) he stops listening; noise does not count as words. After that, say "Buddy". He remembers the last message (memory.json): "what did I say?",
"what did you say?", "do it again", "open it" (the folder he just made), "on YouTube" (your last search).

**General questions:** anything that isn't a command goes to a Groq model ("who was Alan Turing", "explain TCP").
The question text and the last four questions and answers are sent to Groq; audio and dictation are not.
The key is read from `groq_env_file` (or the GROQ_API_KEY variable). Set `ai_answers` to false to stay offline.

The notch shows what he heard ("You: ..."). In the listen-again seconds he only acts on commands and on
sentences that sound like questions; anything else is shown as ignored.

**Timers and reminders:** "set a timer for 5 minutes", "remind me in half an hour to drink water",
"remind me at 5 pm to call Ali", "how long is left?", "cancel my timers". They survive a restart, but only
ring while Buddy is running.
**Folders:** "open my PLAN folder" (looks on the Desktop, in Documents and Downloads).

**Your screen:** "what's on my screen?", "look at my screen and explain the error". Only when you ask, he takes a
picture of the screen you are working on and sends it to Groq to be read. It is not saved. Close anything private
first, or set `screen_look` to false to turn this off.
**Two screens:** "move to the next screen", "go to the other screen", "come back" (to the main one).

**Cursor tasks:** "use the cursor to open Notepad and write a shopping list", "control my cursor and search YouTube
for lofi", "click on Settings". Buddy's own black pointer shows where he is going, then your mouse clicks there.
Stop him with **Esc**, or by moving your mouse. He points at but never presses buttons that send,
delete, pay, publish or install, and does not type into password boxes or terminals. The names of the buttons in
your active window are sent to Groq to choose each step. Set `cursor_control` to false to turn it off.

**Misheard words:** unless a sentence is a simple control (volume, lock, "type ..."), its text goes to Groq to repair words that
were misheard, using the meaning. Add names and terms you use to `my_words` in config.json. Set `fix_hearing`
to false to turn this off. Dictation is never sent.

**Camera:** "what do you see on the camera", "what am I holding", "how do I look". He takes one photo, sends it to
Groq to describe it, and does not save it. Set `camera_look` to false to turn this off.

**Files:** "open the holiday part 1 video from downloads", "play the latest video", "open the project report pdf".
Only videos, pictures, music and documents are opened by voice, never programs.

**Better hearing (off by default):** set `cloud_speech` to true to have your spoken commands turned into text by
Groq's Whisper. The recording of each command is then sent to Groq.

**Cutting him off:** say "no no no", "stop stop" or "Buddy, stop" while he is talking or working. He stops and
listens. With speakers, say it loudly enough to be heard over his voice.

**Conversation:** after every answer he keeps listening, so you can ask the next question without his name, as many as you
like. He stops after 5 seconds of quiet (`listen_seconds`), or when you say "that's all". Two stray noises are forgiven.

**Voice:** two natural voices that run on this laptop, so replies are not sent anywhere: **Peter** (default) and **Anna**.
"Change your voice" swaps between them, and "use the Anna voice" picks one. He remembers your choice. They are made by
Pocket TTS (Kyutai) in `models/pocket`; the small program closes with Buddy. If it can't run, the older Alan voice takes
over. "Use the Alan voice", "use the George voice" and "use the Windows voice" still work. Alan's voice file is not licensed
for commercial use. Anna comes from the VCTK recordings (CC BY 4.0: name them if you publish her voice).

**Screen timeout:** "change the screen time to ten minutes", "keep my screen on for half an hour", "never turn off
the screen".

**Start with Windows:** run `autostart.ps1` once; `autostart.ps1 -Remove` turns it off. It makes a sign-in task, so he starts
the moment you sign in instead of waiting for the Startup folder.

**What is going on:** "what's going on" looks at every open window at that moment and tells you what is in each. "What is the
photo sorter working on" finds the Claude session of that name, also when misheard.

**Talking over him:** just start speaking; he fades out and listens. "Stop" or "no no no" works too. "Repeat what you said" says
the last answer again, also one you cut off. Louder or softer: `voice_volume` in `config.json` (1 = as made).

**This laptop:** "what internet am I connected to", "what is my IP address", "how much Claude usage is left".

**Folders and files:** "open the screenshot folder", "check my latest screenshot", "open the last thing I downloaded", "open C drive".
Every folder is known by name, and a file is opened only when the name clearly matches. "Check" also tells you what is in it: a
picture is sent to Groq to be described, a document to be summarised. "Open" and "show" send nothing.

**Your own pages:** "open my profile on GitHub", "my LinkedIn messages", "my YouTube history", "my Amazon orders". Where a site needs
your user name, say it once: "my Instagram username is ...". It is kept in `~/.buddy/accounts.json`.

**Silence:** "bye", "leave me alone", "shut up", "that's all": he stops at once, answers nothing and says nothing on his own until
you call him. Reminders you set yourself still come.

**Where he may click:** only in an app you named, one you point at ("click ...", "this page"), or one he opened for the task. Claude is
never touched unless you say so.

**WhatsApp:** "check my WhatsApp", "any new messages on WhatsApp". He reads the chat list from the WhatsApp window with Windows'
own offline text reader. Nothing is opened, sent or written down. Names in Urdu letters can't be read.

**Memory:** "what did I ask you yesterday", "what were my previous messages", "what does my project document say about ...".
Kept in `~/.buddy/recall.db` on this laptop: your questions and his answers, your notes and lists, your Claude sessions, and the
documents in Desktop, Documents and Downloads (txt, md, docx, pptx, pdf; other files by name). Searched by exact words and by
likeness together (hybrid search). Files that look like passwords, keys or bank papers are skipped. Delete the file to forget
everything; `read_documents` false keeps documents out.

**The other notches:** *right edge*: how much of your Claude plan is left, when the mouse comes near; rest on it for both limits.
It asks the official `claude` command, which must be signed in once (`claude auth login`). *Left edge*: volume, brightness,
mute, microphone, camera, airplane mode and the lock keys, only when they change. *Circle beside the notch*: the window you
were in before; move near it, one click goes back. Off switches: `side_notch`, `left_notch`, `recent_app`.
While Buddy runs he carries out the volume keys himself, so Windows' own volume pop-up stays away.

**Asks first:** before closing a window, before a screen timeout that looks odd, and when he isn't sure what he
heard. Answer "yes" or "no". **Undo:** "undo that" reverses a screen timeout, new folder (if still empty), reminder,
volume, mute, typing or new tab.

**Speaking up:** low or full battery, a break reminder after two hours, meetings ten minutes ahead, and Claude Code
sessions that finish or ask a question. While another app is using the microphone he only shows it, without speaking. "Be quiet" / "you can talk again". He stays silent in full-screen apps.

**Morning briefing:** the first time you use the laptop between 5 and 12, or say "brief me". For calendar and mail,
fill in `voice-assistant/.env`:

    CALENDAR_ICS_URL=    Google Calendar > calendar settings > Secret address in iCal format
    GMAIL_ADDRESS=
    GMAIL_APP_PASSWORD=  an app password from your Google account

Mail and calendar text is kept out of the log and memory, and is spoken on this PC.

**Claude sessions:** "what is happening in Claude right now", "status of my sessions", "is the story session done". He reads
the session records on this laptop, lists every recent session and says which are working, finished or waiting for you.
Click one to open it. He never answers Claude's permission questions for you.

**Messaging a Claude session:** "tell the website session to run the tests". He types it into that session in the
Claude app, reads it back and sends it only when you say "yes".

**Say it any way:** commands are worked out from their meaning (planner.py), including mixed Roman Urdu: opening
apps, sites and files, searching, playing videos, creating folders and files, VS Code, typing and key presses,
settings, Claude sessions, and WhatsApp messages (through WhatsApp Web in Chrome, sent only after you say "yes").
Only your words go to Groq for this. He never deletes or buys anything.

## Everything else he can do

- **Lists and notes:** "add milk to my list", "show my list", "tick off milk", "note: the wifi is slow", "new habit reading",
  "I did reading", "show my day".
- **Time and focus:** "start the stopwatch", "focus for 25 minutes", "keep the laptop awake", "remind me to drink water
  every 60 minutes".
- **Remembering:** "remember that my bus is at 8", "what do you know about me", "forget that my bus". He refuses passwords,
  PINs and card numbers.
- **Your own shortcuts:** "when I say work time, open VS Code and Chrome", "when I dictate my address, write ...".
- **Writing:** "write a short message to my teacher", "fix the grammar", "make this shorter", "translate this to Urdu",
  "summarise this", "read this aloud" (the last five use the text you selected). Dictation drops "um", repeated words and
  "scratch that".
- **Screen help:** "circle something" and ask about it, "where is the save button", "guide me: change my wallpaper",
  "put Chrome on the left and Notepad on the right", "dark mode on", "volume 40", "brightness 60".
- **Music:** the song shows on the notch; "what is this song", "show lyrics".
- **Folders:** "list all the folders on my desktop", "what's in my downloads", "how many PDFs are in my documents", "what's in
  the PLAN folder". Then "open the second one", "and the files?" or click a name. This works without the internet.
- **Files:** "find file report", "tidy my downloads" (asks first, and "undo" puts them back), drop files on the notch.
- **Recording:** "record this", "take meeting notes", "stop recording". It hears the microphone only, not the other people
  in headphones.
- **Research:** "research the latest Python version" gives an answer with its sources.
- **Commands that only look:** "what's my IP address", "how much disk space is free". He shows the command and asks first.
- **Others:** teleprompter (reads what you copied), interview practice, "silent mode on", "wear glasses", "glass look", "hide from
  recordings", "hologram mode", "your name is ...", "listen in Urdu", "keep listening" (or press Right Ctrl twice).
  Waking by two claps is off until you say "turn on clapping".

Lists, notes and facts are kept in `mine.json` on this laptop.

## What goes online

- **Groq:** the recording of each command (`cloud_speech`), its words, your questions, and only when you ask: text you
  selected, files to summarise, research topics, screen pictures, circled pictures, camera photos, and meeting words (he asks first).
- **lrclib.net:** the song and artist name, only while lyrics are on.
- With each request that needs thinking, the names of your open windows and Claude sessions go along, so he knows what you mean.
  Private windows (incognito, password managers, banking) never do. "What's going on" sends one picture of the open windows,
  without WhatsApp. Questions about your past or your files send the few best matching pieces. Keys, passwords and mail
  addresses are taken out first. WhatsApp messages are never sent.
- Dictation is never sent. The free Groq plan has limits; when they run out he says so and only simple commands work.
