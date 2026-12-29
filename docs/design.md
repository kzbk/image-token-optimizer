# Design: image-token-optimizer

Approved by the owner on 2026-12-29. Lines marked (added) were settled while building.

## Goal

Claude spends fewer tokens on images when the question does not need small details.
For people who use Claude Code with image files, above all with many at once.

## Behaviour

Claude reads the question, then picks a size.

| Question | Longest side | Tokens for a 4:3 photo |
|---|---|---|
| General: is there a person, what is this? | 640 px | 414 |
| Medium: how many people, small objects | 1024 px | 1,036 |
| Details: text, numbers, defects | original, or only the needed part | up to about 4,700 |

- If the small copy gives "no" or "not sure", check again at 1024 px.
- If the kind of question is unclear, take the bigger size.
- Images up to 1000 px are opened as they are.
- The original file never changes. If shrinking fails, open the original.
- (added) Long, narrow images keep a short side of at least 200 px.
- (added) Files inside the project need no permission prompt. For files outside it, Claude Code asks as usual.
- (added) Text and number questions don't load the skill at all: Claude opens the original directly. Loading it added about 14% to the cost of such a question.
- (added) A folder can be given instead of a list of images.
- (added) HEIC, TIFF and BMP always get a copy, because Claude Code can't open them.
- (added) Copies go to `~/.cache/image-token-optimizer` and are deleted after 24 hours.

## Out of scope

- Images pasted into the chat: a skill cannot replace them.
- Shrinking every image automatically.

## Approaches considered

1. **Skill only (chosen).** Claude decides from the question. Simple. Claude may forget to use it.
2. **Skill plus a hook** that shrinks every image file before Claude opens it. More reliable, harder to build, close to the existing fewer-pixels plugin.

## Test

About 20 images and 40 questions, half general and half about details, with and without the skill.
Pass: the right size at least 9 times out of 10, and no more wrong answers than with the originals.

Result on 2026-12-29: passed on Opus 5.6 and Sonnet 5.6. Numbers are in the README.
