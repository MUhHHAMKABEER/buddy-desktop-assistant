# Buddy's notch: design rules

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
| Inner card | `#141519` |
| Button / chip, hover, pressed | `#26272B`, `#34363C`, `#1F2023` |
| Main text, eyes | `#FFFFFF` |
| Second text | `#A9ABB2` |
| "Yes" button | `#2563EB` with white text |
| Battery: fine, low, very low | `#5BD97A`, `#F2B84B`, `#F26B5E` |

`eyes` in config.json: white, blue, green, yellow, orange, pink or purple.

## Type and icons
- Segoe UI. Message 14, second line 12, chips and time 12 (semibold for buttons and time).
- Icons come from Segoe Fluent Icons (microphone, moon, lightning bolt). No emoji.
- Status ring (reference: the user's picture), 28 tall. Battery: two arcs filled clockwise from the lower left, its number in
  the gap at the top. Middle: Wi-Fi (or cable, or no connection). Below: four dots for signal strength. White on black, unlit
  parts `#3A3C42`. Only the ring changes colour: green while charging, `#F26B5E` at 20% or less.

## Views
| View | When | Size | Contents |
| --- | --- | --- | --- |
| Rest | asleep or idle | as wide as needed x 36, both sides equal | left: time (and what is running). Middle: eyes. Right: status ring. No date, volume, microphone or notifications |
| Line | listening, thinking, a one-line answer | 460 x 36 | corners; eyes, words, sound bars (listening, speaking) or dots (working) |
| Card | a longer answer | 460 x as needed (10 lines at most) | eyes pill, what you said, answer |
| Ask | a yes/no question | 460 x as needed | card plus "Not now" and "Yes" |
| Panel | mouse resting on the small notch with Left Ctrl held | 460 x 150 | corners; microphone, sleep, "Ready", four quick buttons |

- The status ring is the Wi-Fi button: the notch never opens under the mouse there, the ring's unlit parts brighten, and a click
  opens Windows' own list of networks. Resting on it does not open the panel.
- Corners: every view keeps the time at the top left and the status ring at the top right, in the same place as at rest.
  Card, Ask and Sheet have a 30 tall strip for them above the card. A list stays open while he listens; the sound bars are
  then in the middle of the strip.

## Eyes
Two capsules. Blink now and then when awake. Closed lines when asleep. Taller while listening.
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
  It applies to Rest, Line, Level and Card. Views with something to press (Ask, Sheet, Panel, Teleprompter) stay whole.
  Holding Left Ctrl keeps the notch whole, so it can be hovered, clicked and dragged.
- If Windows animations are off, the shape changes size at once and only the fade remains.

## Behaviour
- Always on top. No taskbar button.
- While he is working, clicks pass through the notch so his own clicks land on the app. Esc stops him.
- Hidden while a full-screen app is up and he has nothing to say.
- "Move to the next screen" moves him to the top centre of that screen.
- Left-click: listen (or stop a running task). Right-click: Listen, Sleep, Quit Buddy.

## Added views (reference: Nixi's states for lists, timers, music, teleprompter)
| View | When | Size | Contents |
| --- | --- | --- | --- |
| Live rest | something is running | grows to fit, both sides equal | countdown, stopwatch, recording dot or song on the left; eyes; battery |
| Sheet | a list, notes, the shelf, the clipboard of results | 460 x as needed (8 rows) | title, rows you can click, small buttons below |
| Level | volume, brightness or charger changed | 460 x 36, 1.6 s | name, bar, number |
| Teleprompter | reading a script | 620 x 190 | large scrolling text; resting the mouse pauses it, a click closes it |
| Day board | "show my day" | whole screen, `#0B0C0F` at 94% | clock, to-dos, reminders, habits, notes, open apps |
| Hologram | "hologram mode" | 960 x 600, see-through | a turning wire globe with your open windows around it |

- Music in the panel: song name, previous / play / next, Lyrics.
- Drag the notch down to float it anywhere (rounded pill, no ears). Drag it back to the top edge to dock it.
- Glass style: the same shape at 82% opacity. Extras for the face: glasses, monocle, bow tie. Nothing else changes.
- Small line icons only from Segoe Fluent Icons. Recording is the only red mark (`#F26B5E`).

## The last app (reference: a black circle with a white line gear, apart from the notch)
- A circle of its own, 36 across, 8 to the right of the top notch: the window you were in before this one, as a 19 white
  line icon on black (no tile, no colour). Windows' own line icon where there is one, otherwise the outline of the logo.
- Hidden. Slides out from under the notch's end and grows when the mouse comes within 60 of it; goes back beyond 85.
- One click goes back to that window. Chip grey under the mouse, 6% smaller while pressed.
- The notch itself opens a circle of 1.5 pointer heights for the mouse; its ring corner never does.
- Sound bars: four, one for each range of pitch in the real voice (yours while he listens, his while he talks). Flat in silence.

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

## Left notch (reference: a phone's black tab with a tall volume bar, or a coloured sign and its name)
- Grows out of the left edge, centred up and down, only when something changes; gone 1.6 s after the last change.
  25 wide. Hollow 14, corner 15.
- Volume and brightness: bar 15 x 118, radius 6, #3A3A3C with a white fill from below that glides; the sign at its foot,
  dark on the white part and white on the dark part. No number.
- Switches (sound, microphone, camera, airplane mode, Caps Lock, Num Lock): the state it is now in as a 15 sign in the middle, the
  other state dimmed below it; the name beside the tab, Segoe UI Bold 13, white capitals with a soft dark edge so it reads on any background.
- Colour says which switch: off for sound and microphone red #FF453A, microphone on green #30D158, camera off purple #BF5AF2,
  airplane mode orange #FF9F0A, Caps Lock cyan #40C8E0, Num Lock indigo #7D7AFF. Back to normal is light grey.
- Never takes the mouse. Also shown over full-screen video, where the volume matters most.
