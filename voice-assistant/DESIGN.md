# Buddy's notch: design rules

Fonts, colours and sizes at a glance: `STYLE.md`.

Buddy is a black notch at the top centre of the screen. No character, no body: two eyes and text.
Reference: Nixi (heynixi.app, seen 2027-01-01) and Apple's Dynamic Island (one shape that grows and shrinks).

## Principles
- One shape. It grows only as much as the words need, then goes back to small.
- Calm at rest. Nothing moves except a blink.
- It never takes keyboard focus. Clicks outside the black shape go to the app underneath.

## Shape
- Pure black `#000000`, flush with the top edge of the screen. No border, no shadow (a shadow would swallow clicks).
- Small concave "ears" (radius 12) flare into the top edge. Bottom corners: 18 when small, 26 when open.
- Sizes below are logical pixels, multiplied by the Windows display scale.

## Colour
| Use | Value |
| --- | --- |
| Notch | `#000000` |
| Inner card (tile) | black with a line of 1 pixel, `#3A3A3A` |
| Button / chip, hover, pressed | `#1A1A1A`, `#262626`, `#121212`, flat |
| Main text | `#FFFFFF` |
| Eyes | `#166950`, the green of the user's desktop picture (3.2:1 on black, the darkest that stays clear), flat |
| Second text | `#B2B2B2` |
| "Yes" button | `#2563EB` with white text |
| Battery: charging, low, very low | the green of the eyes, `#F2B84B`, `#F26B5E` |

No grain, no texture: every surface is one flat colour (the user's wish, 2 January 2027).

`eyes` in config.json: white, blue, green, yellow, orange, pink or purple.

## Type and icons
- Segoe UI. Message 14, second line 12, chips and time 12 (semibold for buttons and time).
- Icons come from Segoe Fluent Icons (microphone, moon, lightning bolt). No emoji.
- Status ring (reference: the user's picture), 28 tall. Battery: two arcs filled clockwise from the lower left, its number in
  the gap at the top. Middle: Wi-Fi (or cable, or no connection). Below: four dots for signal strength. White on black, unlit
  parts `#3A3A3A`. Only the ring changes colour: green while charging, `#F26B5E` at 20% or less.

## Views
| View | When | Size | Contents |
| --- | --- | --- | --- |
| Rest | asleep or idle | as wide as needed x 36, both sides equal | left: time (and what is running). Middle: eyes. Right: status ring. No date, volume, microphone or notifications |
| Link | 2.6 s, when something connects by Bluetooth | as at rest | left: what it is (earbuds are drawn, the rest are Fluent signs), eyes, right: its battery as a ring of 25 with the number, green with grain, red at 20% or less; a tick while the battery is unknown. No time, no status ring |
| Line | listening, thinking, a one-line answer | 460 x 36 | corners; eyes, words, sound bars (listening, speaking) or dots (working) |
| Card | a longer answer | 460 x as needed (10 lines at most) | eyes pill, what you said, answer |
| Ask | a yes/no question | 460 x as needed | card plus "Not now" and "Yes" |
| Panel | a click on the circle on his left, or hovering with Left Ctrl held | 560 x as needed | see The control panel |
| Peek | something new: a song 4 s, a screenshot or a download 7 s, something that starts within 5 minutes 20 s | 400 x 66 | its picture, name 16, one grey line 11, eyes, what you can do with it |

- The status ring is the Wi-Fi button: the notch never opens under the mouse there, the ring's unlit parts brighten, and a click
  opens Windows' own list of networks. Resting on it does not open the panel.
- Corners: every view keeps the time at the top left and the status ring at the top right, in the same place as at rest.
  Card, Ask and Sheet have a 30 tall strip for them above the card. A list stays open while he listens; the sound bars are
  then in the middle of the strip.

## Eyes
Two soft squares, 10 x 10 with corners of 3, flat green (the user's choice). Blink now and then when awake. Closed lines when asleep. Taller while listening.
Glance side to side while thinking. Happy arcs when pleased, low and slanted when sad, round when surprised,
hearts when thanked.

## Motion
- The shape morphs with a spring (settles in about 300 ms, very slight overshoot). It can be interrupted mid-way.
- New words fade in (140 ms) once the shape has room for them. Nothing scales from zero.
- Hover opens the panel after 300 ms and closes 300 ms after the mouse leaves.
- Making way: a circle half a pointer-height in radius travels with the mouse. Where it touches the notch, the notch opens
  like liquid: a smooth rounded edge (a smooth-minimum blend, no hard bite), and words near the edge fade to black before
  they reach it. The opening grows and closes with the same spring, and follows the pointer with about 30 ms of give.
  The circle sits on the middle of the arrow, with the tip inside it. Clicks pass through at once.
  It applies to everything he shows: what is only there to read never blocks the mouse. Only buttons and rows you can press do: towards one the
  opening gets smaller, and on it (5 around it) the notch is whole and takes the click. The Panel and the Teleprompter stay whole.
  A card without a Close button has a round x, 22 across, left of the ring.
  Holding Left Ctrl keeps the notch whole, so it can be hovered, clicked and dragged.
- If Windows animations are off, the shape changes size at once and only the fade remains.

## Behaviour
- Always on top. No taskbar button.
- While he is working, clicks pass through the notch so his own clicks land on the app. Esc stops him.
- Hidden while a full-screen app is up and he has nothing to say.
- "Move to the next screen" moves him to the top centre of that screen.
- "Appear on both screens": the same notch at the top centre of each. The one on the mouse's screen takes the clicks.
- A number that changes (timer, volume, battery) is redrawn in place. Only a different view fades in.
- Left-click: listen (or stop a running task). Right-click: Listen, Sleep, Quit Buddy.

## Added views (reference: Nixi's states for lists, timers, music, teleprompter)
| View | When | Size | Contents |
| --- | --- | --- | --- |
| Live rest | something is running | grows to fit, both sides equal | countdown, stopwatch or recording dot on the left; eyes; battery |
| Song or video | something plays | as small as at rest | as always: time, eyes, battery. No line under the eyes (the user's wish); how far it is stands in the control panel |
| Song or video, new | its first 4 s | up to 104 of name | note sign and name in place of the time; eyes; battery. Never wider than that, then small again |
| Sheet | a list, notes, the shelf, the clipboard of results | 460 x as needed (8 rows) | title, rows you can click, small buttons below |
| Level | volume, brightness or charger changed | 460 x 36, 1.6 s | name, bar, number |
| Teleprompter | reading a script | 620 x 190 | large scrolling text; resting the mouse pauses it, a click closes it |
| Day board | "show my day" | whole screen, `#0B0C0F` at 94% | clock, to-dos, reminders, habits, notes, open apps |
| Hologram | "hologram mode" | 960 x 600, see-through | a turning wire globe with your open windows around it |

- Music in the panel: song name, previous / play / next, Lyrics.
- Drag the notch anywhere. Near an edge or a corner he takes hold of it (see "Liquid"); in the open he floats (rounded pill, no ears).
- Glass style: the same shape at 82% opacity. Extras for the face: glasses, monocle, bow tie. Nothing else changes.
- Small line icons only from Segoe Fluent Icons. Recording is the only red mark (`#F26B5E`).

### Pictures to choose from (tabs)
- A Sheet with tiles instead of rows: 176 x 99 pictures, 10 apart, 3 across (2 for 1, 2 or 4), at most 6 at once, then "More". Never the whole screen.
- Number in a blue pill at the top left of each picture, the same number he accepts by voice. One line with the name below.
- No picture: the name in large letters on the chip colour. Mouse over: a 3 wide white ring. Pressed: blue ring.

## Things to read
Never a block of text. One thought, one place; the eye must find the next one without reading.
- **What's new / how to:** to take in at a glance, always the same size, never longer with more news. Tiles on black as in Activity. The newest thing gets
  one wide tile: its sign on a black disc 44, a small blue "New", its name (17 semibold), one sentence (12 grey) and one button. Under it at most four small tiles,
  two beside each other: sign, name (13 semibold), one short line (11 grey), a small arrow. A whole small tile is the button. Only what is new since the last showing; more than five: pages, "More 1 of 2" at the top right.
- **No card is higher than the screen.** One that would be is made smaller as a whole until it fits with 12 to spare.
- **Lists to read** (summaries, sessions, results): a grey dot for each point, its lines hang under its first word, 9 between points, 20 from line to line.
  A line that ends with a colon is a heading: semibold, no dot.
- **Long answers** (more than 3 lines): each sentence starts on a new line, 7 between them.

## Networks (the internet is gone)
A Sheet: title 16, one grey line under it (what he waits for, or how to answer). Rows of 46: a round number (blue when Windows knows the password, grey
when not), the name 14 semibold, "Password saved" / "Needs the password" 12 grey, Wi-Fi sign with its strength at the right. Known ones first, then the
strongest; at most 6. Buttons: Refresh, Close.

## Loaders (references: two sheets from Pinterest, white line loaders on black tiles, and loaders made of dots)
Our own drawings, in `loaders.py`. White on black, one shape each, 20 pictures a second, a round of 1.2 to 2 s. A loader only moves while that
thing is really happening; when it ends, it is gone. With Windows animations off it stands still.

| Loader | Looks like | When |
| --- | --- | --- |
| wifi | a dot, then three waves one after the other, then they fade | no internet, or connected without internet; waiting for a slow connection |
| download | an arrow falls onto a line, again and again | a browser is saving a file. Beside it: how much has arrived. Gone when it stops growing |
| search | a magnifying glass going round | finding, searching, researching |
| send | an envelope with speed lines | writing or sending a message |
| read | a book turning a page | reading files, notes, sessions |
| picture | two photos, the front one tilting | looking at the screen or through the camera |
| scan | a field of dots, a bright column passing | working on the laptop with the cursor |
| think | a wave of dots | everything else he is busy with |

- Busy: 24 x 20 at the right of the line, where the three dots were. Running at rest: 16 beside the clock.
- A connection lost or found, and a finished download: one line for 3 s, no sound.

## Dot numbers (reference: the activity picture)
Digits of 5 x 7 round dots. Dot 0.84 of the step. White; `#3A3A3A` when there is nothing to show (two dashes).

## Activity (reference: dark tiles with dot numbers)
460 wide. Strip with the eyes in the middle, then black tiles with a thin line, radius 18, 8 apart: Activity, Sleep time / Heart rate (full width) / Stress, Energy.
Each: name 16, one grey line 11, dot number (step 5), a black pill with sign and unit, a small graph over the day, its ends named in 10.
- Only measured things get a number. Activity: how long the laptop was on and awake today (Windows' own record), against the same hour on earlier days.
  Energy: the laptop's battery. Sleep, heart rate and stress show two dashes and "coming soon" until something measures them.

## The control panel (same letters and tiles as Activity)
Opens with a click on a circle on his left: the twin of the last-app circle on his right (26 across, hidden until the mouse is within 60, three sliders as its sign).
The middle of the notch never opens under the mouse, however long it rests there: it is for looking through. The ring stays the Wi-Fi button, one click.
560 wide, always whole. Strip: time, microphone, sleep, mirror, clipboard, eyes, ring. Under it the tabs: Control, Activity, Money, Prayers, Clock, To do, Network, Unlocks, News. Words in
semibold 12 grey, 28 high; the chosen one black on white. Every tab shows the same card he shows when asked, without a word. It opens on Control.
It closes 300 ms after the mouse has left, never while a button is held. A double click on the circle presses nothing under it.
Control:
- Song (left): cover 94, name 16, who 11, a line for how far it is with both times in 10, then back / 10 s back / pause / 10 s on / next, lyrics. What the
  player doesn't allow isn't there. The line: under the mouse 5 thick with a round 12 grip; a click or a pull jumps there, on letting go.
  Nothing plays: "Ready" and four quick buttons.
- Week (right, 214): month 16, the chosen day's name 11, seven days from today, numbers in dots (step 1.5), the chosen one black on a white circle, a small dot
  under days that have something. Below it the next thing of that day with its time; "Join" in green from 15 minutes before, only for Meet, Zoom, Teams and Webex links.
- Shelf (3) and Screenshots (4). The shelf is always there; empty it says "Drop files here". "All" or "+2" opens the whole shelf in the panel: 4 in a row, 64 high,
  names under them, a cross of 16 in the top right corner of every file and screenshot takes it off (never deletes it; white under the mouse). Dropped back on him: "That's already here.". Click opens, pulling takes the file along. A program is never started, only shown in its folder.

## Unlocks
The frame of the Prayers card: the chosen day and its first and last time, how often in dots, under it the last seven days to choose from. Below, a second tile with
that day's photos: 4 in a row, 84 high, corners 10, cut to the face with its shoulders, the time under each in 11. At most 8; then the last one is dark with "+4" and opens
the folder. No picture: a chip with the reason ("camera covered"). A photo can be dragged out like a screenshot.

Once he knows faces, the name stands before the time: "You, 8:10 PM", "Ali, 9:02 PM", "Unknown, 9:40 PM". Too long a line is not cut: names are first names.

## Size (he follows the screen)
Every size in this file is for the laptop: 1920x1080 at 150 %, which is 1280x720 of these units. On another screen all of it grows or shrinks together, so he takes the same
share of every screen: factor = the smaller of width/1280 and height/720, kept between 0.85 and 2 times the laptop's. Tabs at the sides, the circles and the cards go with him.
What belongs to the mouse pointer (the opening he makes for it, the drawn pointer) keeps the pointer's own size. A jump changes his size on the way, in one movement; after
a drag he grows or shrinks with his usual spring; the copy on the other screen has that screen's size. `"fit_screen": false` in config.json keeps one size.

## What you copied (from the circle with the clipboard in the strip, or "show my clipboard")
One tile as wide as the card, "Copied" 16, a hint 11, Clear and More at the right. Seven rows of 44 to a page: its number 11 grey in the middle of the first 36, a small picture
(at most 52 x 32, radius 5) when it is one, the thing itself on one line 13, under it "from Chrome, 4 min ago" 11 grey, a cross of 16. The row under the mouse has a flat ground,
radius 12. A click copies it again and says so for a moment. It belongs to Control in the row of tabs. Nothing of it is written down anywhere.

## World clock (same tiles as Activity; the tab "Clock")
A half tile for each city, two in a row, six at most: its name, "today, 5 h behind", the time in dots, sun (6 AM to 6 PM there) or moon with AM/PM in the pill, a cross of 16 at
the top right that takes it off. The bars are the day there in half hours: gone at 0.4, now the full height. An odd number leaves a half tile that says how to add one.
Under them a strip of 62 for the timer: 5, 10 or 20 minutes, or the time left in dots (step 4) with Pause and Stop. A timer set by voice still shows its own card.

## Network speed (same tiles as Activity)
Two half tiles, Download and Upload: the speed right now in dots (the mean of three seconds), KB/s or MB/s in the pill, the last minute as 60 bars. Below, a wide tile:
today's data in dots with down and up under the name, a thin line, then the last real test in words ("13 down, 6.9 up, 160 ms") and one chip, "Test speed". While it
measures, the words say which part, and the chip is gone. New numbers once a second, without motion.

## How he stops talking
Never with a hard edge. You start talking, or call his name: he goes on with his word for 0.55 s while he gets quieter, on a smooth curve, to nothing.
"Stop", "bye" or a click: the same in 0.22 s. Nothing new is said in that time.

## Peek
Left the picture (46 high), then name and grey line, eyes, right one button (copy, Join) or the moving bars of a song. Waits while the mouse is on it.
Never over listening, answers, questions or a full-screen app.

## Mirror
444 x 250, radius 18, the camera the other way round. The picture is never kept or sent; the camera goes off as soon as the card closes, at the latest after 2 minutes.
If all is black he says that the camera's cover may be closed.

## Money (same tiles as Activity)
460 wide, strip with the eyes in the middle, black tiles with a thin line, radius 18, 8 apart. Today / This week, This month (full width), Where it went (full width).
- Number in dots (step 5), pill with the coin sign and "Rs". From 100,000 on in thousands, the pill says "k Rs". Nothing noted: two dashes.
- This week: seven bars, Monday to Sunday. This month: one bar for each day. The tallest bar is the dearest day; no colours, no good or bad.
- Where it went: at most four kinds, dearest first: name 13, a white bar on `#1A1A1A`, 6 thick, round ends, the amount at the right in 12. A chip "Add" under it.

## Prayer times
One tile, full width: the next prayer in 16, "in 25 min, Multan" grey 11, its time in dots, pill with the clock sign and AM or PM.
Under it five columns, name 11 grey, time 13 white; the next one on `#1A1A1A`, radius 10.
Under a thin line three more columns, the optional ones: Ishraq, Chasht, Awwabin, with "after sunrise", "before noon", "after Maghrib" grey 10.

## Alarm
A plain card: title "Wake up", the time as a row, two chips: "I'm awake", "5 more minutes". Stays until answered. No red, no blinking.

## Timer (reference: black card, blue panel with a cyan ring)
400 wide. Strip with the eyes, three chips (5, 10, 20 min; the one in use `#1B4F6B` with `#14DDF7` words), then on black: "Timer" or its name 13 grey,
dot numbers (step 6), Stop. At the right a black tile with a thin line, radius 22: ring `#14DDF7` on `#163D52`, 11 thick, round ends, as long as the time that is left,
from the top; a black disc with pause or play. Shown for 20 s when a timer is set, on "show my timer", and as long as the mouse is on it.
Afterwards the small notch keeps the countdown with a small ring. The x closes the card; the timer goes on.

## The last app (reference: a black circle with a white line gear, apart from the notch)
- A circle of its own, 26 across, on the middle line of the notch at rest (5 free above and below, so it never hangs lower), 8 to the right of the top notch: the window you were in before this one, as a 14 white
  line icon on black (no tile, no colour). Windows' own line icon where there is one, otherwise the outline of the logo.
- Hidden. Slides out from under the notch's end and grows when the mouse comes within 60 of it; goes back beyond 85.
- One click goes back to that window. Chip grey under the mouse, 6% smaller while pressed.
- The notch itself opens a circle of 1.5 pointer heights for the mouse; its ring corner never does.
- Sound bars: four, one for each range of pitch in the real voice (yours while he listens, his while he talks). Flat in silence.

## Liquid: holding on to an edge (references: "Venom Button" by Aleksei Budilov on Pinterest, black drops that merge; DNEG and Image Engine on how the symbiote takes hold)
What the references do, and what is taken from it. Only the behaviour of the liquid: no face, teeth, tongue, logo or name of the character.
- **It reaches first.** Thin strands leave the body one after the other (30 to 60 ms apart), each bent its own way, thick at the root, a small bead at the tip.
- **It grips.** A tip that touches spreads into a small foot and stays on that spot while the body moves on.
- **It pulls itself over.** The body follows its strands, they get thicker as they get shorter, and a neck joins body and edge before they meet.
- **It lets go late.** Pulled away, strands get longer and thinner and snap one by one; both ends spring back.

Rules
- One liquid: body, strands and edge are one shape, joined with soft curves everywhere (distances blended with a smooth minimum). Never a seam, never a straight joint.
- To another screen: 0.34 s back (84 px away from it, 23 px down, pressed together by 16%, the strands still hold), then they snap and he shoots across with a tail (0.34 to 0.56 s, fast start), 46 px below the edge there; the strands reach up and pull him in. About 1.3 s in all. His size goes over smoothly from one screen's scale to the other's during the flight. Without animations he is simply there.
- Black like the notch. While it is liquid there is a thin wet light on the upper left rim (`#8C93A3` at 45%), gone when it is still.
- In the hand he is exactly under the mouse; only his surface lags and wobbles.
- Strands reach out from 96 px; let go within 84 px of an edge and he takes it. Two edges within reach: the corner. On the top edge, within 90 px of the middle: the middle.
- Landing: a spring with one small overshoot, over in about 500 ms. The feet run out along the edge and come back (350 ms). At the end the shape is exactly the still one: no jump.
- Works from any moment: caught again in mid air, he is in the hand at once.
- "Show animations" off in Windows: he is simply there, no strands.

Where he sits, and how he looks there
- **Top**: as always. **Bottom**: the same, standing on the edge; cards grow upwards. When the hidden taskbar comes out he steps up on it.
- **Left and right**: a standing strip, 64 px wide: eyes, the time in two lines, what is running, the status ring. Cards and lines open sideways out of the edge.
- **Corners**: flat on both edges, one round corner, a hollow curve at each end.
- The circle with your last app goes where there is room: beside him, or below the standing strip. Side and left notch move out of his way.
- After 60 minutes (`home_after`) away from the top middle, and only while nobody uses him, he sinks into the edge and comes out at the top middle. "Back to the top" does it at once.

## Motion of everything that comes out of an edge
- One spring: about 0.25 s out with a trace of overshoot, 0.2 s back with none. It grows in both directions, like liquid;
  what is on it fades in once it is a third open and fades out first. Hollow and corner are touching circles: no sharp point anywhere.

## Side notch (reference: black tab with coloured usage rings)
- Hidden. Slides out of the right edge, centred up and down, when the mouse comes within 80 of it; goes back beyond 105.
- Black, 29 wide and 92 high with its curves, hollow 16, corner 17. Ring 21 across, line 2.5, track #2B2D33, starting at 12 o'clock; the service's
  sign in white in the middle (11); below it how much is LEFT of the limit that will stop you first, Segoe UI Semibold 10.
- Rest the mouse on it for 0.45 s: a card of 190 opens to the left with both limits and when they start again.
- This is the one place with strong colour. It means something: green #22C97A from 50% left, yellow #E9E02F from 20%,
  orange-red #F0532D below.
- Never a guessed number. Not known: empty ring and a dash. Claude command line signed out: the same, and a "Sign in" button in the card.
- Clicks go through to what is underneath, except on that button. Never over a full-screen app.

## Left notch ("Blocks", chosen by the user on 2 January 2027; references: a level of blocks and a phone's side tab on Pinterest)
- Grows out of the left edge, centred up and down, only when something changes; gone 1.6 s after the last change.
  62 wide, 220 high for a level, 156 for a switch (it glides from one to the other). Hollow 14, corner 18. Black.
- Volume and brightness: the number 17 semibold, ten blocks 36 x 8.4 (radius 3, 3 apart), white on `#242426`, the sign 14 at the foot.
- Coming in: the blocks rise one after the other, 18 ms apart, 160 ms each. Changing: the white glides, the block at the top fills from the left, the
  number counts along. Already at 0 or 100: one small knock of 4.
- Switches (sound, microphone, camera, airplane mode, Caps Lock, Num Lock): a tile of 40, radius 11, in the very middle with the sign 18; under it the
  name 10 semibold and "on" or "off" 10. On: the colour rises in the tile. Off: it runs out. The tile comes in from 80 % with a trace of spring.
- Colours: sound, microphone and camera on green `#2FA37A`; sound and microphone off `#F26B5E`; the locks and airplane mode on white; everything else dark `#242426`.
- Less motion in Windows: it is simply there. Never takes the mouse. Also shown over full-screen video, where the volume matters most.
- Windows' own pop-up for the same things is hidden the moment it appears (osd.py). Nothing in Windows is changed: without Buddy it is back.

## Video colours (reference: the user's picture of a black notch with a red glowing edge)
- While a video plays in a window you can see, the edge of the top notch glows: a line of 2 just inside its outline, the hollow curves
  included, and its light on the screen around it, strong close by, gone after 26. The notch itself stays black, and so do cards behind their words.
  Never a line along the edge of the screen. No video, paused or out of sight: no glow.
- At most two colours, the video's own main ones; one when it has no more. They pass into each other through a soft grey, so no third colour appears.
- The same scene keeps the same colours; they change when the picture does.
- The picture is looked at about once a second, very small, in memory only. Only the part that moves (the video), not the page.
- Quiet, never neon and never a rainbow: a colour keeps its hue but is at most 46% pure and never fully bright; its light is at most two thirds strong. Greys are left out, unless all of it is grey.
- A grey film stays grey. No hue is ever invented or swapped for a prettier one.
- Motion: colours glide to new ones in about a second, never a jump or a flash, and wander round the edge very slowly (50 s). In and out: 0.8 s.
  Windows animations off: colours still glide, nothing wanders.
- The light is never clickable and goes away where the mouse opens the notch.
- Only the top notch. The side notches keep their black, because colour there already means something.
