"""Clean border flood-fill white-background removal producing transparent RGBA character cutouts."""
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def remove_white_background(src_path: Path, dest_png: Path, threshold: int = 236, feather_px: int = 1) -> Path:
    """Remove connected near-white background starting from image edges without eating interior highlights (eyes/teeth/shirt)."""
    img = Image.open(src_path).convert("RGBA")
    arr = np.array(img, dtype=np.uint8)
    h, w, _ = arr.shape

    # Near-white mask (low saturation + high luminance)
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    lum = (r + g + b) // 3
    spread = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    is_bg_candidate = (lum >= threshold) & (spread <= 28)

    visited = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        if is_bg_candidate[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if is_bg_candidate[h - 1, x]:
            visited[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if is_bg_candidate[y, 0] and not visited[y, 0]:
            visited[y, 0] = True
            q.append((y, 0))
        if is_bg_candidate[y, w - 1] and not visited[y, w - 1]:
            visited[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_bg_candidate[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    alpha = np.where(visited, 0, 255).astype(np.uint8)
    alpha_img = Image.fromarray(alpha, mode="L")
    if feather_px > 0:
        alpha_img = alpha_img.filter(ImageFilter.GaussianBlur(radius=feather_px))
    arr[:, :, 3] = np.array(alpha_img, dtype=np.uint8)

    out_img = Image.fromarray(arr, mode="RGBA")
    # Tightly trim empty transparent margins with tiny padding so sizing matches framing cleanly
    bbox = out_img.getbbox()
    if bbox:
        pad = 8
        crop_box = (max(0, bbox[0] - pad), max(0, bbox[1] - pad), min(w, bbox[2] + pad), min(h, bbox[3] + pad))
        out_img = out_img.crop(crop_box)

    dest_png.parent.mkdir(parents=True, exist_ok=True)
    out_img.save(dest_png, format="PNG")
    return dest_png
