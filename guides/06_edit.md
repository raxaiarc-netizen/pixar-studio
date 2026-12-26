# 6. The edit

`cut` makes the cut list. `build` renders it. The numbers come from the reels the user approved.

## What `cut` does by itself
- Starts each line 0.12 s before the first word and ends 0.15 s after the last word.
- Plays pauses longer than 0.34 s inside a line at 2.6x. Nobody notices, and there is no jump.
- Speaks 1.08x to 1.22x, chosen so the shot is as long as in the reference. The voice stays natural.
- Silent shots: the same length as the reference, 0.8 to 1.9 s, taken where the most movement is. At least 1.2 s if there is text to read.
- Montage shots: 0.7 to 1.05 s, their own sound 10 dB down.
- The last line to the viewer is almost not sped up and has a little air after it.
- Never slows anything down, never repeats frames.

## Change one shot (in plan.json, on that shot)
| the user says | write |
|---|---|
| this line is too fast / too slow | `"speed": 1.05` (speech: 1.0 to 1.22) |
| leave the pause, it is a joke | `"keep_pauses": true` |
| show it longer | `"seconds": 1.8` (silent shots) |
| use another part of the clip | `"trim": [1.2, 3.4]` (seconds in the clip) |
| the important moment is at 2.1 s | `"action_at": 2.1` |
| closer on the face | `"zoom": 1.15, "zoom_at": [0.5, 0.35]` (from left, from top; at most 1.35) |
| this voice is too quiet | `"gain": 3` |
| remove this shot | `"skip": true` |

Then `cut`, `build`, `qa`. Only changed pieces are rendered again. `build --draft` makes a quick version without the look.

If a word is cut off, never "fix" it with a trim that is even shorter. Give it more room: `"trim"` with a later end.

## Captions
White, glowing, CAPITALS, Montserrat Bold, one line. Every word fades in as it is spoken.
- **They stay in ONE place: the exact middle of the picture. Also over faces.** The user asked for this. Do not move them around.
- 2 to 5 words and at most 26 letters per line, made from the lines in the plan. No captions on a black card.
- Another fixed height for the whole reel: `"captions": {"y": 0.62}`. For one shot: `"caption_y": 0.8`.
- Only if the user asks that faces stay free: `"captions": {"y": 0.5, "move_off_faces": true}`.

## The frame
Square pictures sit in a black 1080x1920 frame. Vertical references fill the frame. The plan has the right `layout` from the study.

## An app on a phone or laptop
1. The first frame and the clip show the device with a **plain white screen**, big and facing us.
2. Put real screenshots of the app into the project folder `screens/`.
3. On the shot: `"screen": [[0, "screens/home.png"], [2.1, "screens/upload.png"]]`. The number is the second in the clip. Change the picture when the word is said.
4. `python3 pixar.py screens`, then look at `screens/check_1.jpg`.

Keep it short: 2 to 4 s. The user does not like a screen recording pasted over the picture. If the app cannot be read, add a `"zoom"` toward the device.

## Smoother movement (optional)
`python3 pixar.py smooth` doubles the frames of the clips before the build. Needs `setup --rife` once. Good for fast movement. Skip it if it fails.
