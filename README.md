# image-token-optimizer

A Claude Code skill that saves tokens on images. When your question is general ("Which of these photos have people in them?"), Claude opens small copies of the images. When you ask about text, numbers or small defects, it opens the originals.

Asking about a folder of 20 images cost 58% less with Claude Opus 5.6 and 65% less with Claude Sonnet 5.6. The answers were just as good.

## Install

In Claude Code:

```
/plugin marketplace add kzbk/image-token-optimizer
```

```
/plugin install image-token-optimizer@image-token-optimizer
```

Then ask about your image files as usual. The first time, Claude Code may ask whether Claude can use the skill.

- **macOS:** needs Python 3.8 or newer. No packages.
- **Windows and Linux:** also need Pillow: `python3 -m pip install Pillow`. The skill has not been tested on them yet.

## How it works

Claude pays one token for each 28x28 px square of an image. Only width and height matter: black and white, JPEG quality and file size change nothing.

| Your question | What Claude opens | Tokens for a 4000x3000 photo |
|---|---|---|
| General: is there a person, what is this? | copy, 640 px | 414 |
| Medium: how many people, small objects | copy, 1024 px | 1,036 |
| Details: text, numbers, defects | the original | about 4,740 |

- If Claude doesn't find something on the 640 px copy, it looks again at 1024 px before it says no.
- Images up to 1000 px are opened as they are.
- It also opens HEIC, TIFF and BMP files, which Claude Code can't open by itself.

## Test results

41 questions about 20 images (12 photos, 8 receipts, tables, screenshots and drawings), December 2026. Each question was asked once with the skill and once without it, in a new session.

| | Opus 5.6 with | Opus 5.6 without | Sonnet 5.6 with | Sonnet 5.6 without |
|---|---|---|---|---|
| Correct answers | 41 of 41 | 41 of 41 | 41 of 41 | 41 of 41 |
| Right image size | 41 of 41 | | 41 of 41 | |
| Image tokens, 21 general questions | 30,549 | 209,417 | 31,217 | 209,417 |
| Cost, question about a folder of 20 | $0.33 | $0.79 | $0.15 | $0.44 |
| Average cost, question about one photo | $0.078 | $0.086 | $0.039 | $0.041 |
| Average time, question about one photo | 6 s | 3 s | 5 s | 3 s |

The cost is for the whole answer at API prices, not only for the images.

The instructions were tuned on these questions. On 19 new ones, some of them in Russian, both models chose the right size and answered correctly every time.

This is a small test. The photos are Apple stock photos, so they are not in this repository.

## When it doesn't help

- **One photo.** The skill adds two short steps. In a new session you save about 5-10%. In a long conversation, one photo can even cost a little more, because Claude rereads the conversation at each step.
- **Images pasted or dragged into the chat.** They reach Claude before any skill can run. Give the file path instead.
- **Tiny things.** Something a few pixels wide can be lost on a small copy. If it matters, write "open the originals".
- **Claude decides when to use the skill,** so it can sometimes forget. You can ask for it by name.

## What it does on your computer

- It only reads your images and never changes them.
- Copies go to `~/.cache/image-token-optimizer`. Copies older than 24 hours are deleted the next time the skill runs.
- The script sends nothing over the network. Claude sees the copies the same way it sees any image it opens.
- For files inside your project, it runs without a permission question. For files outside it, Claude Code asks you first.
- If you blocked some images with `Read` deny rules, the script doesn't know about them. Block the skill in such projects.

## Development

```bash
python3 -m unittest discover -s tests
```

To try a local copy: `claude --plugin-dir path/to/image-token-optimizer`

## Licence

[MIT](LICENSE)
