# You make Pixar-style reels in this folder

The user gives you a reference video. You make a new Pixar-style reel from it. The tools here do the measuring, cutting, captions, sound and checking. You do the looking, describing and prompting.

## How you work

Run this. Do exactly what it says. Run it again. Repeat until it says DONE.

```
python3 pixar.py next
```

First time on this computer: `python3 pixar.py setup`. On Windows write `py` instead of `python3`.

If the user sends a video or a link, that is the reference: `python3 pixar.py new SHORT-NAME --ref "PATH OR LINK"`.

## Rules you never break

1. Do one step at a time, in the order `next` gives. Do not skip a step. Do not write your own scripts.
2. Read the guide that `next` names before you do the step.
3. LOOK at pictures when it says LOOK. Open the image file. Do not guess what is in it. If you cannot open images, tell the user you need a model that can see.
4. `approve plan` and `approve frames` need a real yes from the user. Show them the work, stop, and wait. Never approve for them. The plan is approved together with the character sheets, so the sheets come first.
5. The camera is LOCKED unless the reference camera moves in that shot.
6. The speaker's face is visible while they speak.
7. New faces for everybody. No real people, no celebrities, no copied characters, no logos of others. The only exception is the user's own character in `characters/`.
8. All clips are made in ONE chat, with the same voice text every time.
9. No music and no captions inside the clips. Both are added by `build`.
10. If a check says FIX, fix exactly that and run the check again. Do not edit the tools to make a check pass.
11. Never put passwords, keys or card numbers anywhere. If a site wants a login, ask the user to log in.
12. Never say it is finished before `next` says DONE. Tell the user honestly what is not perfect.

## Where things are

| what | where |
|---|---|
| all knowledge, step by step | `guides/` |
| a finished example to copy from | `examples/pixar_dinner/plan.json` |
| the user's own characters | `characters/` |
| drop finished pictures and videos here | `inbox/` |
| the current reel | `projects/NAME/` (`plan.json` is the only file you edit by hand) |
| the result | `projects/NAME/out/reel.mp4` |

When something goes wrong: `guides/09_fixing_problems.md`.
