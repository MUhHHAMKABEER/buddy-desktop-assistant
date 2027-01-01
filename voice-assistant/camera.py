"""One photo from the laptop camera, only when you ask. Nothing is saved; the camera is closed again at once."""

from __future__ import annotations

import io

from PIL import ImageStat

class TooDark(OSError):
    """The picture is black: lens cover closed, camera switched off, or a dark room."""


SETTLE = 24          # the first frames are dark while the camera adjusts its exposure


def grab(cfg: dict) -> bytes:
    """A JPEG of what the camera sees. Raises OSError if it can't be opened."""
    import av                                    # slow to load, and rarely needed
    name = cfg.get("camera", "Integrated Camera")
    try:
        with av.open(f"video={name}", format="dshow", options={"rtbufsize": "64M"}) as feed:
            for n, frame in enumerate(feed.decode(video=0)):
                if n >= SETTLE:
                    break
            else:
                raise OSError("the camera sent no picture")
            image = frame.to_image()
    except av.error.FFmpegError as e:
        raise OSError(str(e)) from e
    if ImageStat.Stat(image.convert("L")).mean[0] < 10:
        raise TooDark("black picture")
    image.thumbnail((1280, 720))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=80)
    return out.getvalue()
