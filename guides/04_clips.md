# 4. The clips

## One chat for everything
The voices stay the same only inside ONE chat. Open one new chat in Muse and make every clip there. Never spread the shots over several chats.

## Send the messages in this order
The folders are in `prompts/3_clips/`. Each has `prompt.txt` and its pictures.
1. `message_00_characters`: the sheets. Wait for "ready".
2. `message_01`: attach all pictures, paste the prompt, send. Wait until ALL clips of this message are finished.
3. `message_02`, and so on.

Keep the file names (`S04.jpg`): the prompt refers to them. Do not add wishes of your own.

## What the tool can do
- At most **6 clips per message** and 8 attached pictures. The prompts already respect this.
- There is a limit per hour and per week. If it is reached: tell the user, wait or let them log in to another account. In the NEW chat send `message_00_characters` first and use the same voice text. Then run `prompts` again: only the missing clips are listed.
- Never press Escape while it works: that stops the batch.
- In Muse, attaching the reference shot as a video (`ref/shots/S04.mp4`) sometimes works and helps with difficult movement. If it is refused, use the text only.

## Another video tool
It must accept a first frame and make speech. Use `prompts/3_clips/one_by_one/S04.txt` with `S04.jpg` as the first frame, and `S04_last.jpg` as the last frame if it exists. Set the length from the text, the same shape as the plan, sound on, music off. If it has no voices, make the voices with a voice tool: one fixed voice per character.

## Save and file
Save each clip, rename it to its shot id (`S04.mp4`), put it into `inbox/`, run `collect`. Names like `...shot4_....mp4` are understood too. If a name says nothing, open the video, see which shot it is, then: `python3 pixar.py collect --set S04=inbox/abc.mp4`. Never guess.

## `check clips`
It listens to every clip and measures it: right words, last word not cut off, no hidden cut, starts from its own frame, camera, voice.
Then LOOK at `clips/compare_N.jpg` (rows: reference first and last, then our clip first, middle, last) and watch the clips you are unsure about.

| problem | what to say in the same chat |
|---|---|
| wrong or missing words | "Shot S04 again. She says exactly: '...'. Nothing else." |
| last word cut off | "Shot S04 again, 2 seconds longer. The line ends one second before the end." |
| wrong person speaks | "Only MIA speaks. RYAN keeps his mouth closed." |
| the camera moves | "Shot S04 again. The camera is fixed on a tripod. No zoom, no movement." |
| a cut inside | "Shot S04 again as one continuous shot without any cut." |
| another voice | "Use exactly the voice MIA has in shot S01." |
| the face changes | "Keep the face, hair and clothes from the first frame until the end." |
| hands melt | give the hands less to do, or let them hold one thing |
| music inside | "No music at all. Only the sounds of the room." |

Make only the broken shot again, and change only the sentence that caused it. After three failures make the action simpler, or use another first frame.

Small things that do NOT need a new clip: silence at the start or end, slow speech, long pauses, a slow drift of the camera, colours. The edit takes care of them.
