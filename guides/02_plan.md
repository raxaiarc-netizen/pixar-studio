# 2. Study the reference and write plan.json

`study` has already measured the cuts, the camera, the words and the sound. You add what only eyes can see.

## Look, in this order
1. Open every `ref/sheet_N.jpg`. Each column is one shot: first moment, middle, last moment. The label has the shot id, the time and the camera.
2. Read `ref/STUDY.md`: length, camera and words of every shot.
3. Say the story in one sentence. If you cannot, look again.
4. For each shot open `ref/shots/S07_first.jpg`, `_mid.jpg`, `_last.jpg`. Ask five questions:
   - **Who** is in the picture, and who only as a blurred shoulder?
   - **How close** is the camera, and from where?
   - Where do they **look**? (left, right, down, into the camera)
   - What **moves** between first and last?
   - What must be **readable** (a price, a message)?

Ignore the captions and logos printed over the reference. They are not part of the scene.

## Fill in plan.json from top to bottom

**title, story, changes.** One sentence each. `changes` says what is different from the reference.

**sets.** One entry per place. Describe it once, with at least 12 words: the place, time of day, main objects, colours, light. This text goes into every frame of that place, so the light stays the same.

**characters.** Names in CAPITALS. For each one:
- `role`: who they are in the story
- `look`: hair, eyes, face, skin, build and one special mark. The same TYPE as in the reference, but a DIFFERENT person: change the hair, the beard, add glasses or freckles
- `outfit`: clothes, shoes, jewellery, things they carry. Tasteful and right for the scene
- `voice`: age, tone, mood, accent, and "always the same voice". Never change this text later
- `expressions`: the four faces the story needs
- `ref_shot`: the shot where this type of person is easiest to see

*The user's own character:* if they say "me" or "my character", use `"ME": {"library": "me", "voice": "..."}`. The sheet in `characters/me/` is used and never redesigned. If that folder is not there, ask the user for their character sheet and save it as `characters/me/sheet.jpg`.

**shots.** For each one:

| field | what to write |
|---|---|
| `type` | `dialogue` someone speaks. `reaction` a face without words. `insert` a close-up of a thing. `montage` a short happy or fast picture with music. `card` a black title. `cta` the last line to the viewer |
| `framing` | distance + angle + where people are. See the words below |
| `first_frame` | the very first moment, frozen: pose, eyes, face, hands, props. Speaking has not started |
| `action` | what happens, in order, with small clear movements. One or two actions, not five |
| `lines` | who, how (the feeling), say (the exact words) |
| `camera` | already filled in from the reference. See below |
| `ending` | only if the shot ends in a very different picture (STUDY.md marks these): she throws herself on her back, the box is open |
| `last_frame` | almost always empty. See below |
| `sound` | sounds of the scene only, like "restaurant murmur, a chair scrapes". Never music |
| `frame_text` | text that must be readable IN the picture, with its exact spelling |
| `sfx` | at most one sound effect, only on a story moment. See guide 7 |

**Framing words:** wide shot, medium shot (waist up), close-up (face), extreme close-up (eyes or mouth), over-the-shoulder (a blurred shoulder in front), top-down, low angle, point of view.

## The camera: locked or moving?
We measured 135 shots of successful Pixar reels: **120 were completely locked (89 %)**. The acting moves, the camera does not.

| use | when |
|---|---|
| `locked` | the normal case. Always for: two people talking, jokes, things that must be read, phone and laptop screens, top-down shots, time-lapse, the last line to the viewer |
| `slow push-in` | only if the reference does it. One emotional face, or one detail that changes the story |
| `push-in`, `pull-out` | only if the reference does it. A reveal: we discover how big or how bad it is |
| `pan`, `tilt` | only if the reference does it. The camera follows someone who stands up or walks |

- `study` measured the camera. Keep what it says. If the plan moves a camera that is locked in the reference, `check` refuses it unless you write a `camera_reason`.
- "fast move" in STUDY.md means the camera whips from one picture to another. Make two shots from it, like S09 and S09B, each with `"ref": "S09"`.
- Never ask for handheld or shake.

## First frame and last frame
- **Every shot has a first frame.** It fixes the face, the set, the light and the framing. This is why shots match.
- **A last frame only if the shot must END in an exact picture:** a box lands open with the watch visible, a door is fully open, two people have changed places, a screen has turned green. Describe only what is different.
- No last frame for talking, small reactions or walking. It makes the movement stiff.
- Some video tools cannot use a last frame. Then the text in `action` has to say how the shot ends.

## Lines
- One or two short lines per shot. At most 24 words: a clip is 10 s at most. Longer: split into S14A and S14B.
- New wording, same meaning. "I post every single day!" can become "Three hundred videos this year!" `check` refuses copied lines.
- A sentence is never broken over two clips.
- Same length as in the reference, or the lips run out of time.
- Write words as they are SPOKEN. Mark what the caption SHOWS: `{$40|forty dollars}`, `{MYSITE.COM|my site dot com}`.
- The speaker is in `characters` of that shot, with a visible face. A voice from outside the picture: `"offscreen": true`. Use that rarely.
- The speech recognition can be wrong. Compare with the captions in the pictures.

## The product and the call to action
Change only the product moment. Show the product as part of the story (the friend shows a phone), not as an advert. End with one line into the camera: "Comment WORD and I'll send you the link." If the reference has no such ending, ask the user if they want one. It gets a new shot at the end with `"ref": ""`.

## An original story instead of a remake
Still use a reference for look and pace. Ask the user one question at a time: main character, what people do not take seriously, who doubts them, the worst moment, how it turns, the win, how the doubters find out, the tone. Then: hook (0-5 s), doubt, low point, work (fast), win, payoff. One line of the doubter is answered at the end.

## Before you go on
`python3 pixar.py check plan` must say OK. A complete finished plan: `examples/pixar_dinner/plan.json`.
