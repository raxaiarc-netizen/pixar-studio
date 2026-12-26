# 7. Sound and music

Order of importance: **the voice, then the music, then the sounds.** Every word must be understood on a phone.

## Music
Choose the mode in plan.json:
| mode | when |
|---|---|
| `"under_all"` | the reference has music from start to end |
| `"bed_then_song"` | quiet music under the talking, and the song starts big on the title card ("1 YEAR LATER") or on `"song_at": "S23"` |
| `"none"` | the user wants none |

Open `ref/STUDY.md`: "music alone at seconds" shows where the song plays without voices.

**Which song?** Ask the user for the file. Or take it from the reference, from a part where nobody speaks: `python3 pixar.py music reference --from 44.1 --to 50.6`. A short piece is looped so that nobody hears it. If you have a song file: `python3 pixar.py music song.mp3 --start 27.6`, where `--start` is the best part. Check that it really is the right song: search results are often a different one.
An instrumental version for under the voices is even better: save it as `music/bed.wav`.
Famous songs are fine in a normal post, not in a paid ad. Say this to the user once.

**How loud?** Set by `build`, measured against the voice:
| moment | level |
|---|---|
| someone speaks | 13 dB under the voice |
| short gap between lines | 9 dB under |
| nobody speaks: montage, card, after the last word | almost as loud as the voice (1 dB under) |
| `bed_then_song`, before the song | 12 dB under |
| `bed_then_song`, the song starts | 5 dB OVER the voice, and 7 dB under it while someone speaks |

It goes down fast and comes back slowly, so it never pumps. It fades out in the last half second.
| the user says | write in `"music"` |
|---|---|
| music louder | `"under_voice_db": -10, "between_lines_db": -6` |
| music quieter | `"under_voice_db": -16, "between_lines_db": -12` |
| the ending louder | `"alone_db": 2` |
| no music in this shot | on the shot: `"music_db": "off"` (good just before a joke or a shock) |

## Voices
They come from the clips. All lines are brought to the same loudness. Never replace a voice in the middle of a reel.

## Room sound
Made from the quiet moments of our own clips, one per place, very soft. It hides the cuts. Nothing to do.

## Sound effects
Few and exact: about one every 8 to 10 s, only when the story has a moment. Never a whoosh on every cut.
On the shot: `"sfx": [{"name": "ding", "at": "cut"}]`. `at` is `"cut"` (first picture) or the second in the clip. Look for the exact frame.

| name | for |
|---|---|
| `boom` | bad news, a shock |
| `hit` | a hard fact, a price |
| `ding`, `success` | a message, money, it worked |
| `sad_blip` | no likes, it failed |
| `beep` | card terminal, machine |
| `tap`, `click`, `shutter` | finger, mouse, camera |
| `pop` | something appears |
| `paper`, `splash`, `whoosh`, `riser` | paper, water, something fast, tension before a reveal |

Louder or quieter: `"under": 7` is loud, `"under": 14` is quiet. Your own sound: put a file into the project folder `sfx/` and use its file name as `name`.
The clip's own sound (a chair, a splash) is usually the best effect.

## Loudness
The reel ends at -14 LUFS with peaks under -1 dB, the level of Instagram, TikTok and YouTube. `qa` measures it.
