# ASCII Eyes

A real-time Python & Pygame ASCII video player that transforms videos into animated ASCII art — featuring an edge-guided line-art draw-in intro, automatic black-bar cropping, full-color and warm-monochrome modes, and an included blinking eyes demo (`lady_eyes.mp4`).

## Features

- **Edge-Guided Line-Art Intro (`INTRO = 4.5s`):** Uses Sobel contour detection so high-contrast edges (eyebrows, eyelashes, eyelids, and facial contours) sketch in first like live ASCII line art before shaded fills appear.
- **Full-Color & Classic Monochrome Modes:** Quantized RGB glyph caching (`GlyphBank`) keeps colored ASCII fast and vibrant while letting you switch live to warm ivory monochrome (`INK = (240, 220, 205)` on `BG = (5, 5, 16)`).
- **Automatic Black-Bar Cropping:** Samples frames (`find_box`) to crop letterbox/pillarbox black bars and matches row count to the active monospace font's character aspect ratio.
- **Stable Contrast & Blackout Protection:** Computes a fixed global contrast range (`2nd`–`98th` percentile) blended with mild CLAHE local contrast so shaded eyes stay readable without per-frame flicker, and optionally holds the previous frame across black flashes (`HIDE_BLACKOUTS = True`).
- **Ready-to-Run Sample:** Includes `lady_eyes.mp4` as a built-in fallback if `1000105898.mp4` (or a CLI video path) is not supplied.

## Installation

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

## Usage

Run the default blinking eyes animation:

```bash
python ascii_video.py
```

Or pass any video file (`.mp4`, `.mov`, `.avi`, `.mkv`, `.webm`, `.m4v`):

```bash
python ascii_video.py path/to/video.mp4
```

On Windows, you can also double-click `run.bat` after creating `.venv`.

## Controls

| Key | Action |
| --- | --- |
| `Space` | Pause / Resume playback |
| `C` | Toggle Color ASCII / Classic Monochrome |
| `R` | Replay the line-art intro and video |
| `O` | Open a file picker to load another video |
| `ESC` | Quit |

## Project Structure

- `ascii_video.py` — Video decoding, Sobel reveal mapping, cached glyph renderer, and Pygame loop
- `lady_eyes.mp4` — Included blinking eyes sample video
- `requirements.txt` — Python dependencies (`pygame`, `opencv-python`, `numpy`)
- `run.bat` — Windows quick launcher using `.venv`
