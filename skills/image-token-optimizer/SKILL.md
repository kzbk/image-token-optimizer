---
name: image-token-optimizer
description: Use before opening any image file with Read, even a single photo or screenshot, when the question is general. Examples - is there a person, what is shown, what color or mood it has, what kind of document or chart it is, how many people there are, which photos in a folder have a car, describe or sort these images. Opens smaller copies, which saves up to 90% of the image tokens. Skip it and open the original directly only when the question is about text, numbers, small defects or other fine detail. Not for images pasted into the chat.
license: MIT
compatibility: Needs Python 3.8+, and Pillow on Windows and Linux
allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/shrink.py" --project-only *) Read(~/.cache/image-token-optimizer/**)
---

# Image token optimizer

An image costs one token for each 28x28 px square, so a phone photo costs about 4,700 tokens and a 640 px copy about 400. Choose the size from the question, before you open the file.

## 1. Choose the size

| The question needs | Size |
|---|---|
| The main subject or the scene: is there a person, what is this, indoors or outdoors, which photos show a dog | `--max 640` |
| Counting, small or faraway things, page layout | `--max 1024` |
| Reading text or numbers, small defects, exact positions, comparing fine detail | Open the original |

If you can't tell, take the bigger size. For several images, choose one size for all of them.

## 2. Make the copies

Run it from the project folder. Put all the images in one command, or name a folder to take every image in it:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/shrink.py" --project-only --max 640 "photos/a.jpg" "photos/b.jpg"
```

Write the command exactly like this, with full paths and nothing else in it. Braces, variables or a second command make Claude Code ask the user for permission.

It prints one line for each image. Open all the paths with Read, in one message:

- `COPY <path>`: the smaller copy. Its name starts with the name of the original.
- `ORIGINAL <path>`: open the original. The reason follows. If it says the file is outside the project, run the command again without `--project-only`; the user may be asked to allow it.

Read can't open HEIC, TIFF or BMP files. When such a file needs full detail, use `--max 2576` to get a copy that it can open. On Windows, use `python` if `python3` is missing.

## 3. Check before you answer

- **"No" or "not sure" on a 640 px copy is not an answer yet.** Small and faraway things disappear first. Look once more at `--max 1024`, only at the images where something could be hidden. Then answer, and say that something tiny could still be missed.
- **You see something unclear in one place:** cut it out of the original instead of opening all of it. Give left, top, right and bottom in percent of the image, with a little space around the part:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/shrink.py" --project-only --max 1568 --crop 50,0,100,40 "photos/a.jpg"
```

Never read text, numbers or measurements from a 640 px copy. Give the user the name of the original file, not of the copy. End with a message that holds the complete answer.
