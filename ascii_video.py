import sys
from pathlib import Path
import cv2
import numpy as np
import pygame

# ---------- SETTINGS ----------
VIDEO = "1000105898.mp4"       # default video filename (or pass a path via CLI)
DEMO_VIDEO = "lady_eyes.mp4"   # fallback blinking lady's eyes video
COLS = 160                     # ASCII characters per row
FONT_SIZE = 10
BG = (5, 5, 16)                # deep navy-black background
INK = (240, 220, 205)          # warm ivory ink for monochrome mode
COLOR_MODE = True              # True: full-color ASCII, False: warm monochrome (toggle with C)
COLOR_STEP = 12                # RGB quantization step for fast glyph caching
INTRO = 4.5                    # seconds for the line-art draw-in reveal
RAMP = " .,:;-=+*#%@"          # dark -> bright
HIDE_BLACKOUTS = True          # hold last frame during black flashes
LOOP_VIDEO = True              # loop playback when finished
# ------------------------------

VIDEO_EXTS = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v")


def bring_to_front():
    """Ensure the pygame window is visible and brought to the foreground on Windows."""
    try:
        if sys.platform == "win32":
            import ctypes

            hwnd = pygame.display.get_wm_info().get("window")
            if hwnd:
                user32 = ctypes.windll.user32
                user32.ShowWindow(hwnd, 5)  # SW_SHOW
                user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def pick_video_dialog() -> Path | None:
    """Open a native file picker to select a video file."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        root.lift()
        root.focus_force()
        selected = filedialog.askopenfilename(
            parent=root,
            title="Select a video for ASCII playback",
            filetypes=[("Video files", "*.mp4 *.mov *.avi *.mkv *.webm *.m4v"), ("All files", "*.*")],
        )
        root.destroy()
        return Path(selected) if selected else None
    except Exception:
        return None


def resolve_video_path(default_name: str) -> Path:
    if len(sys.argv) > 1:
        p = Path(sys.argv[1]).expanduser()
        if p.is_file():
            return p
        raise FileNotFoundError(f"Video not found: {p}")

    script_dir = Path(__file__).resolve().parent
    for candidate in (script_dir / default_name, Path(default_name)):
        if candidate.is_file():
            return candidate

    for file in sorted(script_dir.iterdir()):
        if file.is_file() and file.suffix.lower() in VIDEO_EXTS and file.name != DEMO_VIDEO:
            return file

    demo = script_dir / DEMO_VIDEO
    if demo.is_file():
        return demo

    picked = pick_video_dialog()
    if picked and picked.is_file():
        return picked

    raise FileNotFoundError(
        f"Could not find '{default_name}'. Place a video next to {Path(__file__).name} "
        f"or pass a path: python {Path(__file__).name} path/to/video.mp4"
    )


def show_status(screen: pygame.Surface, font: pygame.font.Font, message: str, progress: float | None = None):
    """Draw a centered loading indicator with an optional progress bar."""
    pygame.event.pump()
    screen.fill(BG)
    cx, cy = screen.get_width() // 2, screen.get_height() // 2
    text_surf = font.render(message, True, INK, BG)
    screen.blit(text_surf, text_surf.get_rect(center=(cx, cy - 12)))

    if progress is not None:
        bar_w = min(320, max(160, screen.get_width() // 2))
        bar_h = 6
        x0, y0 = cx - bar_w // 2, cy + 16
        pygame.draw.rect(screen, (35, 35, 58), (x0, y0, bar_w, bar_h), border_radius=3)
        fill_w = max(4, int(bar_w * np.clip(progress, 0.0, 1.0)))
        pygame.draw.rect(screen, INK, (x0, y0, fill_w, bar_h), border_radius=3)

    pygame.display.flip()


def find_box(path: str):
    """Sample ~25 frames to crop away genuine black letterbox bars."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video: {path}")

    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        step = max(1, total // 25) if total > 0 else 20

        y0 = x0 = 10**9
        y1 = x1 = -1
        frame_h = frame_w = 0
        n = 0

        while cap.grab():
            if frame_h == 0 or n % step == 0:
                ok, f = cap.retrieve()
                if not ok:
                    break
                if frame_h == 0:
                    frame_h, frame_w = f.shape[:2]
                g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
                ys, xs = np.where(g > 12)
                if len(ys):
                    y0 = min(y0, int(ys.min()))
                    y1 = max(y1, int(ys.max()))
                    x0 = min(x0, int(xs.min()))
                    x1 = max(x1, int(xs.max()))
            n += 1

        if frame_h == 0 or frame_w == 0:
            raise RuntimeError(f"Video contains no readable frames: {path}")
        if y1 < y0 or x1 < x0:
            return 0, frame_h, 0, frame_w

        # Avoid clipping a few shadow pixels on full-bleed videos
        if (y1 + 1 - y0) >= frame_h * 0.94 and (x1 + 1 - x0) >= frame_w * 0.94:
            return 0, frame_h, 0, frame_w
        return y0, y1 + 1, x0, x1 + 1
    finally:
        cap.release()


def boost_color_palette(rgb_small: np.ndarray) -> np.ndarray:
    """Enhance vibrance and keep colored glyphs readable against the dark background."""
    hsv = cv2.cvtColor(rgb_small, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.25, 0, 255)
    # Since glyph density (RAMP) already conveys darkness, keep foreground RGB bright enough to read
    hsv[..., 2] = np.clip(95.0 + hsv[..., 2] * (160.0 / 255.0), 95, 255)
    vivid = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)
    step = COLOR_STEP
    quant = ((vivid.astype(np.int32) + step // 2) // step) * step
    return np.clip(quant, 0, 255).astype(np.uint8)


def build_reveal_map(first_gray: np.ndarray) -> np.ndarray:
    """Order cell reveals so structural line-art contours draw in before soft shading."""
    rows, cols = first_gray.shape
    gx = cv2.Sobel(first_gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(first_gray, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy)
    p95 = max(float(np.percentile(mag, 95)), 1.0)
    edges = np.clip(mag / p95, 0.0, 1.0)

    yy, xx = np.mgrid[0:rows, 0:cols].astype(np.float32)
    cy, cx = (rows - 1) * 0.5, (cols - 1) * 0.5
    dist = np.hypot((xx - cx) / max(cols * 0.5, 1.0), (yy - cy) / max(rows * 0.5, 1.0))
    radial = np.clip(dist / 1.4, 0.0, 1.0)

    noise = np.random.default_rng(7).random((rows, cols)).astype(np.float32)
    score = 0.55 * (1.0 - edges) + 0.25 * radial + 0.20 * noise
    lo, hi = float(score.min()), float(score.max())
    return (score - lo) / max(hi - lo, 1e-6)


def load_frames(path: str, char_aspect: float, progress_cb=None):
    """Decode video into quantized luminance indices, quantized RGB colors, and reveal map."""
    if progress_cb:
        progress_cb("Detecting video framing...", 0.05)
    y0, y1, x0, x1 = find_box(path)
    crop_h = max(1, y1 - y0)
    crop_w = max(1, x1 - x0)
    rows = max(1, int(round(COLS * (crop_h / crop_w) * char_aspect)))

    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video: {path}")

    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not fps or np.isnan(fps) or fps <= 0:
            fps = 30.0
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        raw_gray, raw_rgb, bright = [], [], []
        clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(6, 6))
        idx = 0
        while True:
            ok, f = cap.read()
            if not ok:
                break
            crop = f[y0:y1, x0:x1]
            g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            bright.append(float(g.mean()))

            # Blend global luminance with mild local contrast so shaded eyes stay crisp
            g_local = clahe.apply(g)
            g_mix = cv2.addWeighted(g, 0.65, g_local, 0.35, 0)

            small_g = cv2.resize(g_mix, (COLS, rows), interpolation=cv2.INTER_AREA).astype(np.float32)
            small_rgb = cv2.resize(
                cv2.cvtColor(crop, cv2.COLOR_BGR2RGB),
                (COLS, rows),
                interpolation=cv2.INTER_AREA,
            )
            raw_gray.append(small_g)
            raw_rgb.append(boost_color_palette(small_rgb))

            idx += 1
            if progress_cb and idx % 12 == 0:
                pct = (idx / total) if total > 0 else min(0.85, idx / 300.0)
                progress_cb(f"Processing frames... {int(pct * 100)}%", 0.1 + 0.75 * pct)
    finally:
        cap.release()

    if not raw_gray:
        raise RuntimeError(f"No frames could be decoded from: {path}")

    if progress_cb:
        progress_cb("Preparing ASCII renderer...", 0.92)

    bright_arr = np.array(bright, dtype=np.float32)
    dark = bright_arr < (np.median(bright_arr) * 0.4)
    non_dark_idx = [i for i, d in enumerate(dark) if not d]
    good = np.stack([raw_gray[i] for i in (non_dark_idx if non_dark_idx else range(len(raw_gray)))])
    lo, hi = float(np.percentile(good, 2)), float(np.percentile(good, 98))
    span = max(hi - lo, 1.0)

    lum_frames = []
    rgb_frames = []
    last_lum = None
    last_rgb = None
    blank_lum = np.zeros((rows, COLS), dtype=np.uint8)
    blank_rgb = np.zeros((rows, COLS, 3), dtype=np.uint8)
    max_idx = len(RAMP) - 1

    for g, rgb, is_dark in zip(raw_gray, raw_rgb, dark):
        if HIDE_BLACKOUTS and is_dark:
            lum_frames.append(last_lum if last_lum is not None else blank_lum)
            rgb_frames.append(last_rgb if last_rgb is not None else blank_rgb)
            continue
        norm = np.clip((g - lo) / span, 0.0, 1.0)
        q_lum = np.rint(norm * max_idx).astype(np.uint8)
        last_lum, last_rgb = q_lum, rgb
        lum_frames.append(q_lum)
        rgb_frames.append(rgb)

    ref_gray = raw_gray[non_dark_idx[0]] if non_dark_idx else raw_gray[0]
    reveal_map = build_reveal_map(ref_gray)
    return lum_frames, rgb_frames, reveal_map, fps, rows


class GlyphBank:
    """Fast surface cache for both monochrome and quantized true-color ASCII glyphs."""

    def __init__(self, font: pygame.font.Font):
        self.font = font
        self.mono = [font.render(c, True, INK, BG) for c in RAMP]
        self.color_cache: dict[tuple[int, int, int, int], pygame.Surface] = {}

    def get_color(self, k: int, r: int, g: int, b: int) -> pygame.Surface:
        key = (k, r, g, b)
        surf = self.color_cache.get(key)
        if surf is None:
            surf = self.font.render(RAMP[k], True, (r, g, b), BG)
            self.color_cache[key] = surf
        return surf


def update_caption(video_path: str, color_mode: bool, paused: bool):
    name = Path(video_path).name
    mode_tag = "Color" if color_mode else "Mono"
    state_tag = " | Paused" if paused else ""
    pygame.display.set_caption(
        f"ASCII Eyes - {name} [{mode_tag}{state_tag}]  (Space: Pause | C: Color/Mono | R: Replay | O: Open | ESC: Quit)"
    )


def prepare_video(path: str, screen: pygame.Surface, status_font: pygame.font.Font, cw: int, ch: int, color_mode: bool):
    """Load video frames, size window to match aspect ratio, and compute cell positions."""
    char_aspect = cw / max(ch, 1)
    lum_frames, rgb_frames, reveal_map, fps, rows = load_frames(
        path,
        char_aspect,
        progress_cb=lambda msg, pct: show_status(screen, status_font, msg, pct),
    )
    screen = pygame.display.set_mode((COLS * cw, rows * ch))
    update_caption(path, color_mode, False)
    bring_to_front()
    coords = [[(c * cw, r * ch) for c in range(COLS)] for r in range(rows)]
    return screen, lum_frames, rgb_frames, reveal_map, fps, rows, coords


def render_ascii_frame(
    screen: pygame.Surface,
    bank: GlyphBank,
    lum_grid: np.ndarray,
    rgb_grid: np.ndarray,
    reveal_map: np.ndarray,
    coords: list[list[tuple[int, int]]],
    reveal: float,
    color_mode: bool,
):
    """Draw a single ASCII frame using batched C-level blits."""
    screen.fill(BG)
    rows, cols = lum_grid.shape
    lum_list = lum_grid.tolist()

    if reveal < 1.0:
        rev_list = reveal_map.tolist()
        if color_mode:
            rgb_list = rgb_grid.tolist()
            get_c = bank.get_color
            blits = [
                (get_c(k, *rgb_row[c]), pos_row[c])
                for r in range(rows)
                for lum_row, rgb_row, rev_row, pos_row in ((lum_list[r], rgb_list[r], rev_list[r], coords[r]),)
                for c in range(cols)
                if (k := lum_row[c]) and rev_row[c] <= reveal
            ]
        else:
            mono = bank.mono
            blits = [
                (mono[k], pos_row[c])
                for r in range(rows)
                for lum_row, rev_row, pos_row in ((lum_list[r], rev_list[r], coords[r]),)
                for c in range(cols)
                if (k := lum_row[c]) and rev_row[c] <= reveal
            ]
    else:
        if color_mode:
            rgb_list = rgb_grid.tolist()
            get_c = bank.get_color
            blits = [
                (get_c(k, *rgb_row[c]), pos_row[c])
                for r in range(rows)
                for lum_row, rgb_row, pos_row in ((lum_list[r], rgb_list[r], coords[r]),)
                for c in range(cols)
                if (k := lum_row[c])
            ]
        else:
            mono = bank.mono
            blits = [
                (mono[k], pos_row[c])
                for r in range(rows)
                for lum_row, pos_row in ((lum_list[r], coords[r]),)
                for c in range(cols)
                if (k := lum_row[c])
            ]

    if blits:
        screen.blits(blits, doreturn=False)


def main():
    video_path = str(resolve_video_path(VIDEO))

    pygame.init()
    font = pygame.font.SysFont("consolas,cascadiamono,menlo,dejavusansmono", FONT_SIZE)
    status_font = pygame.font.SysFont("consolas,cascadiamono,menlo,dejavusansmono", 15)
    cw, ch = font.size("M")[0], font.get_linesize()

    screen = pygame.display.set_mode((min(960, COLS * cw), max(280, int(COLS * cw * 0.45))))
    pygame.display.set_caption("ASCII Eyes - Loading...")
    bring_to_front()

    bank = GlyphBank(font)
    color_mode = COLOR_MODE

    print(f"Loading '{video_path}'...", flush=True)
    screen, lum_frames, rgb_frames, reveal_map, fps, rows, coords = prepare_video(
        video_path, screen, status_font, cw, ch, color_mode
    )

    clock = pygame.time.Clock()
    elapsed_ms = 0
    last_tick = pygame.time.get_ticks()
    paused = False
    running = True

    while running:
        now = pygame.time.get_ticks()
        if not paused:
            elapsed_ms += now - last_tick
        last_tick = now

        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    running = False
                elif e.key == pygame.K_r:
                    elapsed_ms = 0
                    paused = False
                    update_caption(video_path, color_mode, paused)
                elif e.key == pygame.K_SPACE:
                    paused = not paused
                    update_caption(video_path, color_mode, paused)
                elif e.key == pygame.K_c:
                    color_mode = not color_mode
                    update_caption(video_path, color_mode, paused)
                elif e.key == pygame.K_o:
                    picked = pick_video_dialog()
                    if picked and picked.is_file():
                        video_path = str(picked)
                        screen, lum_frames, rgb_frames, reveal_map, fps, rows, coords = prepare_video(
                            video_path, screen, status_font, cw, ch, color_mode
                        )
                        elapsed_ms = 0
                        paused = False

        t = elapsed_ms / 1000.0
        reveal = 1.0 if INTRO <= 0 else min(1.0, t / INTRO)
        frame_idx = int(t * fps)
        if LOOP_VIDEO:
            frame_idx %= len(lum_frames)
        else:
            frame_idx = min(frame_idx, len(lum_frames) - 1)

        render_ascii_frame(
            screen,
            bank,
            lum_frames[frame_idx],
            rgb_frames[frame_idx],
            reveal_map,
            coords,
            reveal,
            color_mode,
        )
        pygame.display.flip()
        clock.tick(fps)

    pygame.quit()


if __name__ == "__main__":
    main()
