# For You 💌 — ASCII love animation in Python

A ~22-second animation drawn entirely with text characters:

1. An envelope with **FOR YOU** and a heart seal fades in
2. A big cursor clicks the heart, and the letter **burns away** with embers
3. A **tulip bouquet sprouts from the ashes**, grows, and blooms under light rays
4. *"here's another gift"*: a gift box appears, the **bow unties**, the walls fall open
5. Confetti bursts and a **teddy bear holding "I LOVE YOU"** appears

Everything is locked to a character grid: shapes fade, scramble and burn in place instead of flying around, which keeps it smooth.

## Run it

```bash
pip install -r requirements.txt
python for_you.py
```

Click (or press Space) to open. Click again at the end to replay.

| Option | What it does |
|---|---|
| `--to Ana` | Name on the start screen |
| `--scene flowers` / `--scene teddy` | Play only one part (default: `both`) |
| `--auto` | Start immediately without "click to open" |
| `--glow 0` | Turn off the glow for the crispest characters (default `0.45`) |
| `--size 720x1280` | Window size (default: fits your screen, 9:16) |
| `--msg "..."` / `--msg2 "..."` | Optional captions under the flowers / teddy |
| `--mid "..."` | Text between the two scenes |

Keys: **F** fullscreen, **Esc** quit.

## Record a video (for Reels / TikTok)

Renders every frame at **1080×1920, 30 fps** off-screen, so it's sharp and never lags:

```bash
python for_you.py --record frames --seconds 23
ffmpeg -framerate 30 -i frames/frame_%05d.png -pix_fmt yuv420p reel.mp4
```

## How it works

- The screen is a fixed grid of character cells (2:1 cells, bold monospace font).
- Each frame, the scenes write a character, colour and brightness into the grid, and pygame draws only the lit cells, plus a soft glow pass.
- The tulips are drawn procedurally: 6 tepals per flower (3 inner, 3 outer) that open from a closed egg, are dark at the base with a lighter rim, and show their shading through the brightness ramp ` .:-=+*%&8$@`.
- The teddy is built from layered ellipses, each lit from the top-left, so the parts look rounded.
- numpy does all the per-cell maths, so it runs in real time.

## Credits

Inspired by ASCII animation videos by **@buildmeri** (the "Special Letter" and "Teddy" concepts) and the ASCII tulip reel by **@999.2006.01.19**. All code here was written from scratch.
