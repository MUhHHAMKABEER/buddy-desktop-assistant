# Buddy's look: fonts, colours, sizes

Look here first, before drawing anything new. `DESIGN.md` says how each view behaves; this file says what everything is made of.
`test_style.py` checks that the values below are the ones in the code.
The pattern for every new card is **Activity** ("show my activity"): dark tiles on black, thin letters, numbers made of dots.

## Fonts
| For | Font | Size | Colour |
| --- | --- | --- | --- |
| Name of a tile, title of a peek | Segoe UI, regular (`segoeui.ttf`) | 16 | white |
| The line under it, notes | Segoe UI, regular | 11 | grey `#B2B2B2` |
| Small marks: ends of a graph, times of a song, days of the week | Segoe UI, regular | 10 | grey `#B2B2B2` |
| An entry in a list on a tile | Segoe UI, regular | 13 | white |
| Words on a button or chip, the clock | Segoe UI Semibold (`seguisb.ttf`) | 12 | white |
| His message, an answer | Segoe UI, regular | 14 | white |
| Numbers that count | dots, 5 x 7 for each digit (`loaders.number`) | step 5 on a tile, 6 on the timer, 1.5 in the week | white, `#3A3A3A` when there is nothing |
| Signs | Segoe Fluent Icons (`SegoeIcons.ttf`) | 13 on a button, 18 on a tile | white |

No bold titles on tiles, no other font, no emoji. In the code: `home.faces(P)` gives the first, second, third and the button font.

## Colours
| Name in the code | Value | For |
| --- | --- | --- |
| `BLACK` | `#000000` | the notch itself |
| `CARD` | `#010101` | tiles: black like the notch |
| `TILE_RIM` | `#3A3A3A` | the thin line around a tile, 1 pixel |
| `CHIP` | `#1A1A1A` | buttons and chips, flat |
| `HOVER` | `#262626` | a button under the mouse |
| `PRESSED` | `#121212` | a button held down |
| `WHITE` | `#FFFFFF` | main text, signs, bars |
| `SECOND` | `#B2B2B2` | second text |
| `TRACK` | `#3A3A3A` | unlit parts, empty bars, missing numbers |
| `GREEN` | `#166950` | the eyes, the charging curve, "Join"; flat |
| `LOW` | `#F2B84B` | battery getting low |
| `CRITICAL` | `#F26B5E` | battery at 20% or less |
| `BLUE` | `#2563EB` | the "Yes" button only |
| `DEEP` | `#1B4F6B` | the chosen minutes of the timer |
| `CYAN` | `#14DDF7` | the timer's ring |

The green comes from the user's desktop picture. No bluish greys, no bright colours side by side, no rainbow.
A playing video lights only the edge: at most two calm colours of it that meet through a soft grey.

## No texture
The user chose "only black" and soft-square eyes on 2 January 2027, after saying no to charcoal, and to forest, midnight, espresso, plum and wine tiles.
Every surface is one flat colour. The fine grain of version 3.2.3 was taken out at the user's wish: never bring it back.

## Sizes (times the Windows display scale)
| What | Size |
| --- | --- |
| Notch at rest | as wide as needed x 36 |
| Cards | 460 wide; the open notch 560 |
| Peek | 400 x 66 |
| Tile | radius 18, 8 apart (6 in the open notch), 12 to 14 inside |
| Button | 28 to 30 high, round ends |
| Picture | radius 9 to 10 |
| Corners of the notch | 18 small, 26 open |

## Motion
Springs for the shape (settles in about 300 ms, very little overshoot); new words fade in over 140 ms. Nothing moves without a reason.
With Windows' animations off only the fade is left.

## Words
Short and plain. No title for the user. The time stays at the top left and the status ring at the top right of every view.
