# 9. When something goes wrong

| what you see | what to do |
|---|---|
| "not set up yet", a package is missing | `python3 pixar.py setup`, then `doctor` |
| setup fails with "no matching distribution" | the Python is too new or too old. Install Python 3.12, delete the folder `.venv`, run setup again |
| an Instagram link does not load | ask the user for the video file. Do not try other ways |
| plan.json is not valid JSON | go to the line it names. Usually a comma is missing or too many, or a `"` inside a text needs `\"` |
| the words in STUDY.md are wrong | correct them in plan.json. Compare with the captions in the pictures |
| a cut was missed, two pictures in one shot | make two shots with the same `"ref"`, like S09 and S09B |
| one shot was split into two | keep one, and add `"also_ref": ["S09"]` to it |
| the frame has the wrong shape | ask for the shape again in the first sentence. Never stretch a picture |
| a file was not recognized | rename it to `S04.mp4`, or `collect --set S04=FILE` |
| `check` says wrong words, but it sounds right | listen yourself. If it is right, write `{"S04": "words"}` into `accepted.json` in the project folder |
| the white screen was not found | make the clip again: plain bright white screen, big, always in view |
| a line is cut off in the reel | `"trim": [start, later end]` on that shot |
| the reel is too long | raise `"speed"` on slow lines (at most 1.22), shorten lines, then `cut` again |
| a voice is too quiet or too loud | `"gain": 3` or `"gain": -3` on that shot |
| QA: not heard some words | listen to that shot in the reel. If it is clear, the ear was wrong: numbers and names are often misheard |
| QA: frozen or black | another part of the clip: `"trim"` |
| the approval is gone | you changed the plan or a picture after the yes. Show the change to the user and ask again |
| it still fails after three tries | stop. Tell the user what you tried and what the message says |

`python3 pixar.py status` shows where the project is. Old versions are never deleted: `frames/old`, `clips/old`, `out/reel_old1.mp4`.
Do not change files in `tools/`.
