"""Render the desktop-buddy animation frames: one PNG per screen face.

The robot is drawn flat (2D, straight from the front) and small. Edges are made hard (no half-transparent pixels) because
the buddy window uses a colour key for transparency.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_sheet as ms  # noqa: E402

# sprite name -> (screen face, arm pose)
FRAMES = {
    "clock": ("clock", "hold"), "sleep": ("sleep", "sleep"), "awake": ("awake", "rest"), "blink": ("blink", "rest"),
    "listen": ("listen", "listen"), "think": ("think", "think"),
    "happy": ("happy", "happy"), "happy2": ("happy", "happy2"), "sad": ("sad", "sad"),
    "talk": ("talk", "talk"), "talk2": ("awake", "talk"),
    "wave": ("happy", "wave"), "wave2": ("happy", "wave2"),
}
FACES = list(FRAMES)
KEY = (255, 0, 254)  # transparent colour of the buddy window
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def render(out_dir: Path, factor: float = 1.0, theta: float = 0, base_scale: float = 0.36) -> Path:
    from PIL import Image

    out_dir.mkdir(parents=True, exist_ok=True)
    ms.FACE_SCALE = 1.5
    scale = base_scale * factor
    W, H = int(300 * scale) + 8, int(300 * scale) + 8
    ox, oy = W / 2, H - 6
    line = tuple(int(ms.C["line"][i:i + 2], 16) for i in (1, 3, 5))
    with tempfile.TemporaryDirectory() as td:
        for face in FACES:
            parts = ms.build_robot(FRAMES[face][0], ms.POSES[FRAMES[face][1]], texture=False)
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
                   + ms.GRAD_DEFS + ms.render_view(parts, theta, ox, oy, scale=scale, phi_deg=0, ground=False, flat=True) + "</svg>")
            src = Path(td) / f"{face}.svg"
            src.write_text(svg, encoding="utf-8")
            raw = Path(td) / f"{face}.png"
            subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                            "--default-background-color=00000000", f"--window-size={W},{H}",
                            f"--screenshot={raw}", src.as_uri()], check=True, capture_output=True, timeout=60)
            im = Image.open(raw).convert("RGBA")
            px = im.load()
            out = Image.new("RGB", im.size, KEY)
            po = out.load()
            for y in range(im.size[1]):
                for x in range(im.size[0]):
                    r, g, b, a = px[x, y]
                    if a >= 100:  # blend soft edge pixels onto the outline colour, then make them solid
                        k = a / 255
                        po[x, y] = tuple(int(c * k + l * (1 - k)) for c, l in zip((r, g, b), line))
            out.save(out_dir / f"{face}.png")
    return out_dir


if __name__ == "__main__":
    f = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
    print(render(HERE / "sprites" / f"{f:g}", f))
