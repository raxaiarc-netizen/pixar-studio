# 3. Character sheets and frames

`python3 pixar.py prompts` writes one folder per picture. Each folder has `prompt.txt` and the pictures to attach, numbered in order. Send both together. Do not shorten the prompt.

## Order
1. **Character sheets** (`prompts/1_sheets/`), one per character. A sheet has a close-up, full front, full back and four expressions on plain grey.
2. Show the sheets and the shot list to the user. Wait for the yes.
3. **Frames** (`prompts/2_frames/`), one per shot. Run `prompts` again after the sheets are filed: now they are attached.
4. Frames named `S04_last` are last frames. Make them after `S04`, because `S04` is attached to them.

## Which tool
ChatGPT holds faces and sets best. Muse is as good if ChatGPT refuses or has reached its limit: at most **4 pictures per message**, or it silently skips some. Use one tool for all frames of a reel.

## With a browser you control
- Use the browser where the user is logged in. If there is a login page, ask the user to log in. Never type a password.
- ChatGPT: a new chat for each picture. Clear the text box first. Attach, wait until all pictures show, then paste the prompt and send. Not more than 5 chats at once.
- Wait until the picture is finished. Then open it and download the **full-size** file. A preview is too small, and `check` refuses it.
- Rename it to the character name or shot id (`MIA.png`, `S04.png`) and put it into `inbox/`.

## Without a browser
Tell the user which folders are ready. They paste `prompt.txt`, attach the pictures, and put the results into `inbox/`. Give them the list of file names.

## Judge every picture: `check frames`, then LOOK at `frames/compare_N.jpg`
Top is the reference, bottom is ours.

| look at | wrong if |
|---|---|
| framing | closer, wider, or from another side than the reference |
| face | not the person from the sheet: other hair, age, beard, glasses |
| outfit | other clothes than on the sheet (unless the plan says so) |
| eyes | they look to the wrong side. In a conversation one looks left, the other right |
| hands | not five fingers, melted, holding nothing |
| text | one wrong letter or number |
| light | darker than the reference. Dark frames become mud in the video |
| screen | if an app comes later, the phone screen must be plain white and big enough |
| style | looks like a photo, or like a different cartoon |

## Repair
- Make only the broken picture again. In the same chat, say what is wrong and what stays: "Same picture. Only change: his left hand has six fingers. Give it five. Keep everything else."
- After two failed repairs start a new chat with the full prompt.
- "Upload the image you want me to edit": answer "No upload needed. Create this image now from the description above."
- Refused: make the scene simpler and more neutral. If it is refused again, set `"no_frame": true` on that shot. The video tool then invents the first frame from the text.
- Real text inside pictures: ask for few words, in quotes, exactly spelled.
