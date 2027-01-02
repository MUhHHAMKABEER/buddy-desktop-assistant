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
- **Search**: "search for OSI model", "google weather in Multan",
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
.venv\Scripts\python.exe test_cards.py
.venv\Scripts\python.exe test_mouse.py
.venv\Scripts\python.exe test_wifi.py
.venv\Scripts\python.exe test_more.py
.venv\Scripts\python.exe test_voice.py
.venv\Scripts\python.exe test_daily.py
.venv\Scripts\python.exe test_lower.py
.venv\Scripts\python.exe test_listening.py 1
.venv\Scripts\python.exe test_listening.py 2
.venv\Scripts\python.exe test_listening.py 3
.venv\Scripts\python.exe test_listening.py 4
```

The last four play made-up speech into the listening code: whole sentences are kept (1), he stops after five seconds (2), slow and
fast speech (3), and his name at any moment (4).

## Buddy - the notch (buddy.py)

Double-click **Start Buddy.cmd**. A black notch with two eyes sits at the top centre of your screen. At rest it shows
the time, and a ring with your battery level, Wi-Fi and its strength (the four dots). It grows when he listens, works, answers or asks, and the time and the ring stay in the corners.
**Click the ring to change the Wi-Fi** (or say "change the Wi-Fi"): Windows' own list of networks opens. The design rules are in DESIGN.md.

- Say **"Buddy"** and then your task, e.g. "Buddy, open YouTube", "Buddy, what time is it?".
  You can say it in one breath or pause after the name. No "hey" needed, and it works at any moment: while he talks, thinks or works.
- **Slow or fast:** he waits longer when you speak slowly or stop in the middle of a sentence, and answers sooner when you speak fast.
- **Click** the notch to talk, or click an answer to close it. **Rest the mouse** on it for the microphone, sleep and
  quick buttons. Hold the **left Ctrl key** for all of these while he is small, because:
- He **makes way for your mouse**: the notch opens around the arrow and your click reaches what is underneath. Lists and
  yes/no questions stay whole so you can press them. "Stop moving away from my mouse" / "get out of my way" switch it.
- **Right-click** for Listen / Sleep / Quit.
- When he asks something, say yes or no, or click **Yes** / **Not now**.
- Right Alt (dictation) and Right Ctrl (command) still work while he runs.
- Extra things he understands: time, date, battery, "who are you", "what can you do",
  "tell me a joke", "thank you", "go to sleep", hello / how are you (he then listens again).
- **Drag** him to any edge or corner and let go: strands reach for it and pull him over. On the left and right he becomes a standing strip; in the open he floats.
  After 60 minutes (`home_after` in config.json) without being used he goes back to the top by himself. "Stick to the left side", "attach to the bottom right corner", "back to the top". Code: `goo.py`, test: `test_places.py`.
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
A timer has a card: 5, 10 or 20 minutes, pause, Stop. "Show my timer", "pause the timer", "resume the timer", "add five minutes to the timer",
"stop the timer" (your reminders stay). Afterwards the small notch keeps the countdown.

**Activity:** "show my activity", "how active was I today", "what's my energy". How long the laptop was on today comes from Windows' own record
(`powercfg`), energy is the laptop's battery. He also tells it: how long, the longest stretch, compared with your usual day, the battery. Sleep, heart rate and stress say "coming soon" until something measures them.

**Cards and your mouse:** what is only to read lets the mouse through to what is behind it; buttons and rows take the click. "Close it", the Close button or
the small x close a card (a timer goes on).

**Moving signs:** no internet, downloading ("what is downloading?"), searching, sending, reading, looking at a picture. Downloads are seen from the
unfinished files in Downloads, Desktop and Documents, so he knows how much has arrived, not how much is left.

**Show him once:** say "watch me" ("watch me do the monthly report"), do the job once, then click him or say "done". Next time: "do the monthly report". Also "what jobs do you know", "show me the steps of ...", "forget the ... job".
- He remembers **which** button in **which** program, never the place on the screen, so moved windows don't matter. Today's date in what you typed becomes the date of the day he does it.
- He never keeps a password: for every box Windows is asked first, and if it can't say, nothing is kept and that step is yours. What you type in a terminal isn't kept either.
- Buttons that send, delete, pay, publish and so on he points at; you press them and he goes on. What he can't find he doesn't guess: he asks you to click it. Esc, your mouse or a click on him stops him.
- The jobs are in `jobs.json` on this laptop (with what you typed), never online. At most 80 steps. Dragging things and programs that don't tell Windows their buttons' names (some games and drawing programs) he can't repeat; those steps are yours.

**Your contacts:** "learn my contacts" reads a contacts file (`.vcf` from an iPhone, `.csv` from Google) in Downloads, Desktop or Documents. After that "message Ali on WhatsApp that I'm late" opens exactly that chat in the WhatsApp app with the words typed, and he asks before sending. A name he heard wrongly is compared by sound; if it isn't clear he asks who, once. Also "what is Ali's number", "show my contacts", "forget my contacts". Kept in `contacts.json` on this laptop, never online.

**Names he always mishears:** `misheard` in `mine.json`. Example: what "PLAN" sounds like, and ordinary words ("normal") that only mean it right before words like "LMS".

**The control panel:** move the mouse to the left end of the notch and click the circle that comes out (or say "open the notch"). Tabs at the top: Control, Activity,
Money, Prayers, Clock, To do, Network, Unlocks, News. Control has the song or video with its cover: pause, 10 seconds back or on, and a line you can click or pull to any place. Beside it your
next seven days, below your shelf and newest screenshots. Drop any file on the notch and it stays on the shelf until you take it off with the cross in its corner. The cross never deletes a file, only takes it off the notch. Hold the left button on a file and pull it into a chat or a folder; a click opens it. It closes when the mouse leaves.
Resting the mouse on the eyes never opens him: you look through him, as long as you like. Also by voice: "skip forward 30 seconds", "rewind", "go to 12:30", "go to the
middle of the video", "restart the video". "Show my week" reads your week out. The week knows your timetable, deadlines and reminders; real meetings and the Join button
need the calendar link in `.env`. New songs, screenshots and downloads peek out for a few seconds. Switch off with `"open_notch": false`.

**Lock:** "lock my screen", "lock it", "lock it in five minutes", "don't lock it".

**His size:** he takes the same share of every screen, so he is larger on a large one. `"fit_screen": false` in config.json keeps one size.

**What you copied:** the last 30 things (text, links, pictures, files), newest first. "Show my clipboard" or the clipboard circle in the control panel; a click copies one again.
"Paste the second one", "paste the last link I copied", "find what I copied about the budget", "clear my clipboard", "stop keeping what I copy". Only in memory: never in a file,
the log or online, and gone after a restart. Left out: what password managers mark, and what looks like a password, key or card number (a guess, so not every one).

**World clock:** "What time is it in London?", "when it's 5 PM in New York, what time is it here?", "time difference with Dubai". "Show my clocks" or the Clock tab shows up to six
cities; "add Tokyo to my clocks", "remove Dubai from my clocks", or the cross. Zones and summer time come from Windows itself, so it works offline. The timer is in the same tab.

**Network speed:** "network speed" or the Network tab shows what goes through the internet right now and how much today, read from Windows; nothing is sent for that. "How fast is my
internet?" or "Test speed" measures the line itself: ten seconds of empty data to and from Cloudflare's public speed test, at most about 120 MB. "How much data did I use today?"

**Who used the laptop:** each time the laptop is unlocked or signed in to, he takes one photo with the camera. "Who used my laptop?" or the Unlocks tab shows them,
and once a day he says how often it was unlocked the day before. The photos stay in `.buddy/visits` in your user folder, never go online and are deleted after 7 days.
"Remember my face" (sit in front of the camera for a few seconds) lets him tell you from others: the photos and the daily sentence then say who it was. "That was Ali" while the
photos are open names somebody else, "forget my face" removes it. Only numbers made from the face are kept, in the same folder. It is a good guess, not a lock.
"Stop taking photos when I unlock" and "turn off the camera" switch it off, "delete the unlock photos" removes them. Off for good: `"unlock_photos": false`.
If other people use the laptop, tell them about it.

**Mirror:** "show me the mirror". The camera picture stays on this laptop and is never saved.

**Marked text:** mark words with the mouse and ask "what does this mean", "explain this" or any question about "the selected text". "What did I copy" works too.
The marked words go to the same online model as your other questions, only when you ask; what looks like a password is not sent.

**Bluetooth:** when something connects, the notch shows for a moment what it is (earbuds, headphones, mouse, keyboard, phone, speaker) and
its battery, if it tells Windows. Earbuds and headphones are told apart by their name; if the name doesn't say, he asks once. "What's
connected?", "how much battery do my earbuds have?", "these are headphones". Off: `"show_bluetooth": false`. Code: `paired.py`.

**Right Ctrl:** 5 presses in 6 seconds (or 8 in 25) with nothing said: he says once that it is annoying and ignores the key until it was left alone for 20 seconds, the next time 60. His name still works. Shortcuts like Right Ctrl + C don't count.

**Versions:** every update has a name and a number: "Milestone, version 3.1.0" (`versions.py`). First number: a new body; second: a new ability; third: something got better.
"Which version are you", "show me all your versions".

**What's new:** after he was changed he tells you once what is new, and only that: what you have been shown never comes back with the next news. "What's new" repeats it for a day,
then it is "nothing new"; "what can you do now" shows the older things too (`whatsnew.py`: a new thing gets the next number).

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

**Talking over him:** just start speaking; he trails off within about half a second and listens. "Stop" or "no no no" works too. "Repeat what you said" says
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

**WhatsApp:** "check my WhatsApp", "any new messages on WhatsApp". He says which chats have something new, never what it says. Read from the WhatsApp window with Windows'
own offline text reader. Nothing is opened, sent or written down. Names in Urdu letters can't be read.

**Memory:** "what did I ask you yesterday", "what were my previous messages", "what does my project document say about ...".
Kept in `~/.buddy/recall.db` on this laptop: your questions and his answers, your notes and lists, your Claude sessions, and the
documents in Desktop, Documents and Downloads (txt, md, docx, pptx, pdf; other files by name). Searched by exact words and by
likeness together (hybrid search). Files that look like passwords, keys or bank papers are skipped. Delete the file to forget
everything; `read_documents` false keeps documents out.

**The other notches:** *right edge*: how much of your Claude plan is left, when the mouse comes near; rest on it for both limits.
It asks the official `claude` command, which must be signed in once (`claude auth login`). *Left edge*: volume, brightness,
mute, microphone, camera, airplane mode and the lock keys, only when they change: ten blocks that fill up, or a tile with the sign. *Circle beside the notch*: the window you
were in before; move near it, one click goes back. Off switches: `side_notch`, `left_notch`, `recent_app`.
While Buddy runs, Windows' own pop-up for these stays away: he carries out the volume keys himself and hides the little window the moment
it appears. Nothing in Windows is changed; without him it is back.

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

## From your iPhone
Say "Buddy, connect my phone" and point the iPhone's camera at the picture. Then press the white button on the phone and say
what to do: it happens on the laptop, and the answer is shown and spoken on the phone. The laptop shows it too but stays silent.

- **From anywhere:** needs the free Tailscale app on the laptop and the iPhone, signed in to the same account. It is a private,
  encrypted link between your own devices; nothing is opened to the internet.
- **Who can use it:** only a phone that has the code from the picture. "Disconnect my phone" makes a new code, so every phone is out.
- **"Hey Siri, Ask Buddy":** the steps are in the page's settings (three dots). Private answers are never given to Siri.
- **The laptop must be awake.** It stays awake on the charger, and sleeps after 3 minutes on battery. While it is locked he can
  answer, but not click or type.
- Off switch: `"phone": false` in config.json. Design rules: `remote/DESIGN.md`. Tests: `test_phone.py`.

## WhatsApp: only how many, and from whom
Every 30 minutes Buddy says how many WhatsApp messages came in and from whom ("You got 5 WhatsApp messages: 3 from Ali, 2 from Uni
Group"). Nothing came in: he says nothing. What a message says is never read out, shown, kept or sent. "Tell me about my messages every
hour" changes how often, "stop telling me about my messages" and "tell me about my messages" switch it. He waits while you are in a
call, dictating, focusing or away. Counted from the notifications Windows shows, so WhatsApp must be running with its notifications on.

## Two screens
"Move Chrome to the other screen", "come to this screen", "appear on both screens", "duplicate my display". Where each screen stands
(left, right, above, below) comes from Windows' display settings. Code: `displays.py`. Tests: `test_displays.py`, `test_both.py`.

## Follows your face
With two screens, turn your head to the other one and he comes over about a second later. "Stop following my face" turns this and
the camera off, "follow my face" turns it on again, "which screen am I looking at?" tells you what he sees. He goes by where your head
points, not by your eyes alone. The camera is shared, so Zoom or WhatsApp can use it at the same time. Pictures stay in memory and are
never saved or sent. Also `follow_face` in `config.json`. Face finder: YuNet (MIT, `models/yunet`). Who it is: SFace (`models/sface/face_recognition_sface_2021dec.onnx`, 37 MB, from OpenCV on Hugging Face); without that file he only takes the photos.

## Tabs in Chrome, Edge and Brave
- "Open the YouTube tab I already have open": goes to it. If there are several he shows a small numbered picture of each and asks which:
  say "two", "the second one", words from its name, "more" or "cancel", or click one.
- "Show my tabs", "how many YouTube tabs do I have", "next tab", "tab 3", "the last tab".
- "Close this tab", "close the GitHub tab", "close the other tabs" (asks first), "reopen the closed tab", "undo".
- "Search for cats on the same tab" stays in the tab you have; "no, on the same tab" afterwards moves it there.
- Private windows are left out. Pictures stay in memory.

## His humour
Answers come first and stay true; a short dry line may follow. Jokes, hellos and thank-yous change every time. He doesn't joke when you are
sad, in a hurry or annoyed, about health or money trouble, or when something failed.
- "Tell me a joke", "another one", "that wasn't funny".
- "No more jokes" / "be more serious", "fewer jokes", "be funny again". He remembers it (`humour` in config.json: 0, 1 or 2). The lines are in `humor.py`.

## Everyday life
- **Prayer times** ("prayer times", "when is Maghrib"): worked out on the laptop (18 degrees, Hanafi Asr; within a minute of published times). Told 10 minutes before (only shown) and when it is time;
  what plays is paused for 3 minutes. Ishraq, Chasht and Awwabin are in the list too, and only shown when their time begins. "Stop prayer reminders". "I'm in Lahore" changes the city.
- **Alarm** ("wake me at 5 every day", "cancel the alarm"): rings until you answer: any words after his name, or the card. "Five more minutes". Rings three rounds of 15 minutes.
  The laptop must be plugged in with the lid open: on battery Windows puts it to sleep.
- **Money** ("I spent 500 on food and 200 on petrol", "show my spending", "how much did I spend on food this week", "my budget is 5000 a week", "remove the last expense"):
  he asks every evening at 21:30 (`money_time` in config.json). "Stop asking about money". The list is in `mine.json`.
- **Packing** ("I'm going to Lahore tomorrow", "show my packing list", "I'm leaving"): a list to tick, with the weather of that day (open-meteo.com; only the city's position is sent. Free for non-commercial use).
- **You** ("who am I", "when are my exams"): `mine.json`, "me". Your name and birthday are never sent to the AI.
- **What he couldn't do** ("what couldn't you do?"): noted in `missed.json`, without messages or anything private. After a week he plans each one again with the code he has by then, drops what works,
  writes the rest to `missed.md` and asks whether to send it to the Claude chat that builds him (`report_to` in mine.json).
Code: `daily.py`, and `prayer.py`, `alarm.py`, `money.py`, `trip.py`, `aboutme.py`, `missed.py`.

## Only your voice
"Learn my voice" (or "only listen to me"): read the six sentences on the card, about a minute. After that he ignores what other people and videos say: it is
not understood, not sent anywhere, and doesn't interrupt him. Very short answers ("yes") are too short to tell and are let through.
Clicking him and the keys always work, for anyone. "Listen to everyone" switches it off, "forget my voice" deletes it, "do you know my voice" tells you.
What is kept is `voice.json`: 256 numbers for each sentence, no recording. It is for comfort, not a lock: a good imitation or a recording of you gets through.
Model: [WeSpeaker](https://github.com/wenet-e2e/wespeaker) ResNet34-LM trained on VoxCeleb, CC BY 4.0, 26.5 MB, from the sherpa-onnx releases, in
`models/speaker/` (`voiceprint.py`, `yourvoice.py`).

## Where you left off
"Continue where I left off", "open everything from last night", "open my lab work from yesterday". He opens the apps, folders, documents and browser
tabs (at most 12) you had open and that aren't open now. Every two minutes he writes the **names** of what is open to `leftoff.json` on this laptop;
private windows never. The address of a tab is looked up in the browser's own history when you ask, and not stored.
"Stop remembering what I have open" deletes the file and switches it off.

## Deadlines and timetable
- "My lab is due on Friday at 5", "I have a quiz on Tuesday at 10", "what's due?", "when is my lab due?", "I finished the lab", "remove the lab deadline".
  He reminds you three days before, the evening before, on the day, and two hours before when you gave a time.
- "I have a class on Monday at 9", "I have classes from Monday to Friday at 8:30", "no class tomorrow", "show my timetable".
  He tells you 15 minutes before.
- After 12:30 at night with something on in the morning, or after 2:00, he tells you to sleep: twice a night at most. After two hours without a pause he
  tells you to take a break (`break_after_minutes`). "Stop telling me to sleep" switches both off, "look after me" on.
- "Remind me on Friday at 5 to call Ali" now means Friday (without a time: 9 AM).

## When he mishears you
"No, I meant show my activity": he does it, and from then on takes the wrong words for the right ones. Learned at once when the two sound alike, otherwise
when you have corrected it twice. Numbers, opposites (up, down) and messages are never learned. "Show what I taught you", "forget that".
Kept in `mine.json` (`learn.py`, `leftoff.py`, `duedates.py`, `more.py`).

## When the internet is gone
After 5 seconds without a connection (15 when connected but nothing comes through) he tells you, shows the Wi-Fi networks that are here, and asks which one
you want. He does this without internet. `tell_offline` in config.json switches it off; `call_me` in memory.json is the name he uses for you.
- "Pixel 9", "the second one", "the strongest one", or click a row.
- "Refresh", "wait ten seconds and refresh".
- "Wait for Pixel 9", "when Pixel 9 appears, connect to it": he looks every few seconds for three minutes and joins it.
- "Never mind".
He only joins networks Windows already knows the password of. For others he opens Windows' own list and you type it there (`wifi.py`, `internet.py`).

## When a video or music plays
While you two talk, every other program is turned down to 5% and comes back afterwards, so a video isn't taken for you (`lower.py`; `lower_others` in
config.json switches it off). A program in a call is left alone. If he is stopped in the middle, the next start puts the volumes back. After he starts a
video or song for you, he doesn't listen for a follow-up: say his name.

## When another app uses the microphone
While dictation, a call or a recording has any microphone open, he isn't there: his name, "no no no" and claps do nothing, he stops talking, and his
eyes are closed. He is back within about a second after it is closed. Clicking him or holding his key still works, because that is you asking on purpose.

## His voice
"Change your voice" goes between Peter (male) and Anna (female). "Use the female voice", "talk like a man", "we had a female voice" pick one.

## What he knows about this laptop
Your folders and projects, your GitHub repositories, the installed apps, the hardware, and which of these is his own code. Looked up
again every 30 minutes and kept in memory only. Only the few pieces that fit your question go to Groq with it.
Code: `know.py`. Tests: `test_know.py`.

## The colours of your video
While a video plays in a window you can see (YouTube and other sites in a browser), the edge of the notch glows in two quiet
colours of that video; the notch itself stays black. Paused, closed or covered: no glow. "Turn off the video colours" and "match the video colours"
switch it. He looks at the window about once a second, very small; the picture is never saved or sent anywhere.
Off switch: `"video_colours": false`. Code: `ambient.py`. Tests: `test_ambient.py`.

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
