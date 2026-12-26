# Pixar Studio

Give it a reference video. Get back a new Pixar-style reel with the same story beats, framing, pace, captions and sound style.

It works with any AI assistant that can run commands and look at pictures: Claude Code, Codex, Gemini CLI, Cursor and others. All the knowledge is in this folder, so the AI does not have to know anything beforehand.

## Set up a new computer (once)

1. Install [Python 3.12](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads).
2. Get this folder (`git clone`, or copy it).
3. In the folder, run:

```bash
python3 pixar.py setup
```

On Windows write `py` instead of `python3`. FFmpeg is added by itself if it is missing. Optional: `setup --rife` adds the motion smoother (430 MB).

## Make a reel

Open the folder in your AI assistant and say:

> Make a reel from this reference: /path/to/video.mp4

That is all. The AI runs `python3 pixar.py next` and follows it. It stops twice to ask you:

1. **The plan:** the story, the shots and the characters.
2. **The first pictures:** one for every shot, before video credits are used.

The finished reel is in `projects/NAME/out/reel.mp4`.

## What you still need

| for | what | why |
|---|---|---|
| pictures | ChatGPT or Muse, logged in | the character sheets and first frames |
| video | Muse, logged in (or another image-to-video tool with voices) | the clips and the voices |
| the song | a song file, or the music from the reference | |
| Instagram links (optional) | an Apify key in a file called `.env`: `APIFY_TOKEN=...` | without it, download the reel yourself and give the file |

If the AI can control a browser, it does the picture and video steps itself. If not, it prepares one folder per message with the text and the pictures. You paste them, then drop the results into `inbox/`.

## What is automatic and what is not

- **Automatic and checked:** shot detection, camera movement, transcript, prompts, file sorting, wrong words, wrong shot, cuts inside a clip, silences, pace, captions, colour look, room tone, sound effects, music level, loudness, final test.
- **Depends on the image and video tools:** faces, hands and acting. A clip can come out wrong. The checks find most of that and the AI makes the clip again.

## What is inside

```
pixar.py       the one command
AGENTS.md      instructions for the AI (Claude, Codex, Gemini, Cursor ... all read this)
guides/        everything we learned, one guide per step
examples/      a complete finished plan
characters/    your own characters
tools/         the scripts
assets/        fonts (Montserrat, SIL Open Font License), our own sound effects, the face detector (YuNet, MIT)
```

Make new characters from the reference, write your own lines, and use a famous song only in normal posts, not in paid ads.
