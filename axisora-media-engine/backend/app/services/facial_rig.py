"""Pixel-calibrated facial animation rig for Axisora Forge 3D CGI cast.

Performs real pixel-level animation directly on our high-res 3D CGI cutouts:
  1. Smooth vertical lip-sync mouth opening/closing using Gaussian bilinear warp
     (preserves 100% real 3D lips, teeth, beard, skin pores & lighting!).
  2. Natural smooth eyelid blinking matching each character's exact sampled skin tone
     with subtle lash-line shading.
  3. Glowing LED mouth pulsing & red beacon flash on the 3D Compiler & PROD Server bots.
  4. Hairline white-fringe removal (`defringe_alpha`) + scene-matched ambient color bounce
     and directional rim lighting so characters sit naturally inside every 3D environment.
"""
from typing import Any, Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Exact normalized coordinates calibrated from calibration grid inspection
FACE_RIGS: dict[str, dict[str, Any]] = {
    "junior-java-dev/shocked.png": {
        "kind": "human",
        "mouth": {"cx": 0.498, "cy": 0.398, "rx": 0.072, "ry": 0.044, "base_open": True},
        "eyes": [
            {"cx": 0.435, "cy": 0.258, "rx": 0.040, "ry": 0.032},
            {"cx": 0.565, "cy": 0.258, "rx": 0.040, "ry": 0.032},
        ],
        "skin_sample": (0.498, 0.255),
        "lid_dark_sample": (0.440, 0.215),
    },
    "junior-java-dev/guilty.png": {
        "kind": "human",
        "mouth": {"cx": 0.506, "cy": 0.322, "rx": 0.086, "ry": 0.025, "base_open": False, "angle_deg": -7.0},
        "eyes": [
            {"cx": 0.439, "cy": 0.219, "rx": 0.036, "ry": 0.024},
            {"cx": 0.587, "cy": 0.228, "rx": 0.034, "ry": 0.023},
        ],
        "skin_sample": (0.515, 0.220),
        "lid_dark_sample": (0.435, 0.195),
    },
    "senior-dev/calm.png": {
        "kind": "human",
        "mouth": {"cx": 0.500, "cy": 0.321, "rx": 0.084, "ry": 0.023, "base_open": False, "angle_deg": -1.5},
        "eyes": [
            {"cx": 0.418, "cy": 0.217, "rx": 0.036, "ry": 0.020},
            {"cx": 0.578, "cy": 0.217, "rx": 0.036, "ry": 0.020},
        ],
        "skin_sample": (0.498, 0.165),
        "lid_dark_sample": (0.420, 0.195),
    },
    "senior-dev/explaining.png": {
        "kind": "human",
        "mouth": {"cx": 0.530, "cy": 0.326, "rx": 0.080, "ry": 0.023, "base_open": False, "angle_deg": -5.0},
        "eyes": [
            {"cx": 0.455, "cy": 0.222, "rx": 0.035, "ry": 0.020},
            {"cx": 0.602, "cy": 0.216, "rx": 0.035, "ry": 0.020},
        ],
        "skin_sample": (0.525, 0.172),
        "lid_dark_sample": (0.455, 0.200),
    },
    "angry-compiler/angry.png": {
        "kind": "bot",
        "mouth": {"cx": 0.548, "cy": 0.328, "rx": 0.125, "ry": 0.056, "base_open": True},
        "eyes": [
            {"cx": 0.465, "cy": 0.232, "rx": 0.068, "ry": 0.042},
            {"cx": 0.625, "cy": 0.232, "rx": 0.068, "ry": 0.042},
        ],
    },
    "production-server/red.png": {
        "kind": "bot",
        "mouth": {"cx": 0.585, "cy": 0.440, "rx": 0.095, "ry": 0.048, "base_open": True},
        "beacon": {"cx": 0.502, "cy": 0.055, "r": 0.078},
    },
}

MOUTH_SHAPE_OPENNESS: dict[str, float] = {
    "closed": 0.0,
    "smile": 0.08,
    "slight": 0.34,
    "open": 0.68,
    "wide": 0.96,
    "surprise": 1.0,
}


def defringe_white_halo(img: Image.Image) -> Image.Image:
    """Clean residual 1–2px bright white studio halo around dark hair & edges."""
    arr = np.array(img.convert("RGBA"), dtype=np.uint8)
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    a = arr[:, :, 3]
    lum = (r + g + b) // 3
    spread = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)

    # Identify semi-transparent OR bright neutral fringe pixels touching outer transparency
    alpha_img = Image.fromarray(a, mode="L")
    eroded = np.array(alpha_img.filter(ImageFilter.MinFilter(5)), dtype=np.uint8)
    edge_band = (a > 0) & (eroded < 200)
    white_fringe = edge_band & (lum >= 195) & (spread <= 32)
    arr[white_fringe, 3] = np.clip((arr[white_fringe, 3].astype(np.int16) * 0.2), 0, 255).astype(np.uint8)

    # Softly darken remaining near-edge bright pixels so hair blends into dark sets
    soft_edge = edge_band & (lum >= 155) & (spread <= 28) & (~white_fringe)
    arr[soft_edge, 0] = (arr[soft_edge, 0].astype(np.float32) * 0.65).astype(np.uint8)
    arr[soft_edge, 1] = (arr[soft_edge, 1].astype(np.float32) * 0.65).astype(np.uint8)
    arr[soft_edge, 2] = (arr[soft_edge, 2].astype(np.float32) * 0.65).astype(np.uint8)
    return Image.fromarray(arr, mode="RGBA")


def harmonize_lighting(img: Image.Image, scene_mood: str = "office", speaking: bool = False) -> Image.Image:
    """Apply subtle scene-matched ambient bounce & directional rim glow so the cutout belongs in the 3D set."""
    arr = np.array(img.convert("RGBA"), dtype=np.float32)
    a = arr[:, :, 3]
    alpha_norm = a / 255.0

    # Ambient color cast matching each 3D background
    if scene_mood == "alert":
        mul = np.array([1.05, 0.92, 0.90], dtype=np.float32)
        rim_rgb = np.array([255, 72, 54], dtype=np.float32)
        rim_strength = 0.22
    elif scene_mood == "recovery":
        mul = np.array([0.93, 1.04, 1.03], dtype=np.float32)
        rim_rgb = np.array([45, 225, 165], dtype=np.float32)
        rim_strength = 0.20
    else:
        # Warm dusk Indian IT office
        mul = np.array([1.02, 0.99, 0.97], dtype=np.float32)
        rim_rgb = np.array([255, 178, 108], dtype=np.float32)
        rim_strength = 0.14

    if speaking:
        mul = mul * 1.035

    arr[:, :, :3] = np.clip(arr[:, :, :3] * mul, 0, 255)

    # Soft thin photographic rim-light along outer silhouette (never a thick sticker outline!)
    alpha_img = Image.fromarray(a.astype(np.uint8), mode="L")
    eroded = np.array(alpha_img.filter(ImageFilter.MinFilter(5)), dtype=np.float32) / 255.0
    rim_mask = np.clip((alpha_norm - eroded) * 1.35, 0.0, 1.0)[:, :, None]
    arr[:, :, :3] = np.clip(arr[:, :, :3] * (1.0 - rim_mask * rim_strength) + rim_rgb * (rim_mask * rim_strength), 0, 255)
    return Image.fromarray(arr.astype(np.uint8), mode="RGBA")


def _sample_skin_rgb(arr: np.ndarray, sx: float, sy: float) -> tuple[int, int, int]:
    h, w, _ = arr.shape
    px = max(4, min(w - 5, int(w * sx)))
    py = max(4, min(h - 5, int(h * sy)))
    patch = arr[py - 4 : py + 5, px - 4 : px + 5, :3].reshape(-1, 3).astype(np.float32)
    # Filter out any dark hair/eyebrow/frame pixels so sampled tone is always real warm skin
    lum = patch[:, 0] * 0.299 + patch[:, 1] * 0.587 + patch[:, 2] * 0.114
    skin_px = patch[lum > 105.0]
    med = np.median(skin_px if len(skin_px) >= 6 else patch, axis=0)
    return (int(med[0]), int(med[1]), int(med[2]))


def _apply_blink(img: Image.Image, rig: dict[str, Any], blink_amount: float) -> Image.Image:
    """Natural opaque sweeping upper-eyelid blink with realistic skin shading & curved lash line.
    For robots, smoothly dims glowing LED eye pixels inside a feathered ellipse (zero hard box edges).
    """
    if blink_amount <= 0.05 or "eyes" not in rig:
        return img
    arr = np.array(img.convert("RGBA"), dtype=np.uint8)
    w, h = img.size
    if rig["kind"] == "bot":
        out = arr.astype(np.float32)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        for e in rig["eyes"]:
            cx, cy = e["cx"] * w, e["cy"] * h
            rx, ry = e["rx"] * w, e["ry"] * h
            dist2 = ((xx - cx) / max(1.0, rx * 1.1)) ** 2 + ((yy - cy) / max(1.0, ry * 1.15)) ** 2
            ell = np.clip(1.0 - np.maximum(0.0, dist2 - 0.6) / 0.55, 0.0, 1.0)
            lum = out[:, :, 0] * 0.4 + out[:, :, 1] * 0.5 + out[:, :, 2] * 0.1
            led = np.clip((lum - 85.0) / 50.0, 0.0, 1.0)
            factor = 1.0 - (ell * led * min(0.86, blink_amount * 0.86))[:, :, None]
            out[:, :, :3] *= factor
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGBA")

    skin = np.array(_sample_skin_rgb(arr, *rig["skin_sample"]), dtype=np.float32)
    lid_shadow = skin * 0.72
    if "lid_dark_sample" in rig:
        # Blend slightly toward sampled upper-lid tone for seamless color match
        ds = np.array(_sample_skin_rgb(arr, *rig["lid_dark_sample"]), dtype=np.float32)
        lid_shadow = skin * 0.58 + ds * 0.42

    for e in rig["eyes"]:
        cx = e["cx"] * w
        cy = e["cy"] * h
        rx = e["rx"] * w
        ry = e["ry"] * h
        y0, y1 = max(0, int(cy - ry * 1.15)), min(h, int(cy + ry * 1.15))
        x0, x1 = max(0, int(cx - rx * 1.15)), min(w, int(cx + rx * 1.15))
        sub = arr[y0:y1, x0:x1].astype(np.float32)
        sh, sw, _ = sub.shape
        if sh < 6 or sw < 6:
            continue
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        lcx = cx - x0
        lcy = cy - y0

        # Protect dark glasses frames & thick black eyebrows (luminance threshold keeps frames razor sharp!)
        pix_lum = sub[:, :, 0] * 0.299 + sub[:, :, 1] * 0.587 + sub[:, :, 2] * 0.114
        nx = (xx - lcx) / max(1.0, rx * 0.98)
        ny = (yy - lcy) / max(1.0, ry * 0.94)
        eye_r2 = nx ** 2 + ny ** 2
        inside_eye = np.clip((1.08 - eye_r2) / 0.42, 0.0, 1.0)
        outer_rim = np.clip((eye_r2 - 0.52) / 0.28, 0.0, 1.0)
        frame_protect = np.where((outer_rim > 0.30) & (pix_lum < 78.0), 0.0, 1.0)

        # Smoothly sweep upper eyelid down across the bright sclera/iris
        lid_curve = -(nx ** 2) * ry * 0.22
        lid_edge_y = (lcy - ry * 0.96) + (ry * 1.98 * min(1.0, blink_amount)) + lid_curve
        curtain = np.clip((lid_edge_y - yy + 3.0) / 4.2, 0.0, 1.0)
        mask = inside_eye * curtain * frame_protect * np.clip(blink_amount * 1.15, 0.0, 1.0)

        # 3D-shaded eyelid (matches surrounding eye-socket tone without looking overly bright)
        rel_y = np.clip((yy - (lcy - ry)) / max(1.0, ry * 2.0), 0.0, 1.0)
        shade_curve = 0.78 + 0.14 * np.sin(rel_y * np.pi)
        crease_y = lcy - ry * 0.52
        crease_w = np.exp(-((yy - crease_y) ** 2) / (2 * max(1.4, ry * 0.20) ** 2)) * np.clip(1.0 - np.abs(nx) * 0.65, 0.0, 1.0)
        lid_rgb = skin[None, None, :] * shade_curve[:, :, None]
        lid_rgb = lid_rgb * (1.0 - crease_w[:, :, None] * 0.30) + lid_shadow[None, None, :] * (crease_w[:, :, None] * 0.30)

        # Serene closed-eyelid U-curve lash line along the bottom of the sweeping lid
        lash_target_y = (lcy + ry * 0.04) + (1.0 - np.clip(nx ** 2, 0.0, 1.0)) * ry * (0.28 * blink_amount)
        lash_y = lid_edge_y if blink_amount < 0.72 else (0.55 * lid_edge_y + 0.45 * lash_target_y)
        lash_band = np.exp(-((yy - lash_y) ** 2) / (2 * max(1.2, ry * 0.095) ** 2)) * np.clip(1.0 - (nx / 0.92) ** 2, 0.0, 1.0) * frame_protect
        lash_rgb = np.array([34.0, 22.0, 18.0], dtype=np.float32)

        alpha_lid = np.clip(mask, 0.0, 0.985)[:, :, None]
        blended_rgb = sub[:, :, :3] * (1.0 - alpha_lid) + lid_rgb * alpha_lid
        lash_alpha = (lash_band * np.clip(blink_amount * 1.15, 0.0, 0.88))[:, :, None]
        blended_rgb = blended_rgb * (1.0 - lash_alpha) + lash_rgb[None, None, :] * lash_alpha

        sub[:, :, :3] = np.clip(blended_rgb, 0, 255)
        arr[y0:y1, x0:x1] = sub.astype(np.uint8)
    return Image.fromarray(arr, mode="RGBA")


def _apply_mouth_animation(img: Image.Image, rig: dict[str, Any], openness: float) -> Image.Image:
    """Real pixel-level Gaussian jaw/mouth warp + natural dark oral cavity blend on human 3D faces,
    and reactive LED screen pulse on the 3D robots.
    """
    m = rig.get("mouth")
    if not m:
        return img
    w, h = img.size
    cx = m["cx"] * w
    cy = m["cy"] * h
    rx = m["rx"] * w
    ry = m["ry"] * h
    base_open = bool(m.get("base_open", False))

    if rig["kind"] == "bot":
        # Pulse glowing mouth brightness & subtle vertical LED wave matching dialogue loudness
        arr = np.array(img.convert("RGBA"), dtype=np.float32)
        y0, y1 = max(0, int(cy - ry * 1.15)), min(h, int(cy + ry * 1.15))
        x0, x1 = max(0, int(cx - rx * 1.1)), min(w, int(cx + rx * 1.1))
        patch = arr[y0:y1, x0:x1]
        if patch.size == 0:
            return img
        # Highlight bright glowing LED pixels when speaking; dim slightly between words
        lum = patch[:, :, 0] * 0.4 + patch[:, :, 1] * 0.5 + patch[:, :, 2] * 0.1
        gain = 0.72 + openness * 0.58
        led_mask = lum > 110
        patch[led_mask, 0] = np.clip(patch[led_mask, 0] * gain, 0, 255)
        patch[led_mask, 1] = np.clip(patch[led_mask, 1] * gain, 0, 255)
        patch[led_mask, 2] = np.clip(patch[led_mask, 2] * gain, 0, 255)
        arr[y0:y1, x0:x1] = patch
        return Image.fromarray(arr.astype(np.uint8), mode="RGBA")

    # Human 3D character: smooth local Gaussian displacement preserving real lips, beard & teeth!
    arr = np.array(img.convert("RGBA"), dtype=np.uint8)
    y0, y1 = max(0, int(cy - ry * 2.2)), min(h, int(cy + ry * 3.0))
    x0, x1 = max(0, int(cx - rx * 1.5)), min(w, int(cx + rx * 1.5))
    sub = arr[y0:y1, x0:x1].astype(np.float32)
    sh, sw, _ = sub.shape
    if sh < 8 or sw < 8:
        return img

    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    lcx = cx - x0
    lcy = cy - y0

    if base_open:
        # Base image (shocked) has WIDE OPEN mouth: when speaking softly/silent, gently pinch closed!
        close_amt = max(0.0, min(1.0, 1.0 - openness))
        if close_amt <= 0.06:
            return img
        # Vertical Gaussian pull toward mouth center (pulls upper/lower lip together naturally)
        gx = np.exp(-((xx - lcx) ** 2) / (2 * (rx * 0.96) ** 2))
        gy = np.exp(-((yy - lcy) ** 2) / (2 * (ry * 1.15) ** 2))
        # Backward warp sign: sample outward (yy - lcy) so lips actually PINCH CLOSED when close_amt is high!
        src_y = yy + (yy - lcy) * (close_amt * 1.15) * gx * gy
        src_y = np.clip(src_y, 0, sh - 1.001)
        y_lo = src_y.astype(np.int32)
        y_hi = y_lo + 1
        wy = (src_y - y_lo)[:, :, None]
        warped = sub[y_lo, xx.astype(np.int32)] * (1.0 - wy) + sub[y_hi, xx.astype(np.int32)] * wy
        arr[y0:y1, x0:x1] = np.clip(warped, 0, 255).astype(np.uint8)
        return Image.fromarray(arr, mode="RGBA")

    # Base image (guilty / calm / explaining) has CLOSED smiling mouth:
    # Smoothly part BOTH lips along the character's exact smile angle + render a natural
    # tapered almond oral cavity (sharp corners, dark occlusion, soft teeth edge, subtle tongue).
    if openness <= 0.08:
        return img
    angle_rad = np.deg2rad(float(m.get("angle_deg", 0.0)))
    dx_m = xx - lcx
    dy_m = yy - lcy
    cos_a, sin_a = float(np.cos(-angle_rad)), float(np.sin(-angle_rad))
    rx_loc = dx_m * cos_a - dy_m * sin_a
    ry_loc = dx_m * sin_a + dy_m * cos_a

    # Part lower jaw downward & upper lip slightly up near center (pinched cleanly at corners!)
    drop_px = openness * ry * 0.85
    lift_px = openness * ry * 0.16
    gx = np.exp(-(rx_loc ** 2) / (2 * (rx * 0.74) ** 2))
    gy_low = np.exp(-((ry_loc - ry * 0.55) ** 2) / (2 * (ry * 1.1) ** 2))
    gy_up = np.exp(-((ry_loc + ry * 0.25) ** 2) / (2 * (ry * 0.7) ** 2))
    low_side = np.clip((ry_loc + ry * 0.05) / max(1.0, ry * 0.35), 0.0, 1.0)
    up_side = 1.0 - low_side
    src_y = yy - drop_px * low_side * gx * gy_low + lift_px * up_side * gx * gy_up
    src_y = np.clip(src_y, 0, sh - 1.001)
    y_lo = src_y.astype(np.int32)
    y_hi = y_lo + 1
    wy = (src_y - y_lo)[:, :, None]
    warped = sub[y_lo, xx.astype(np.int32)] * (1.0 - wy) + sub[y_hi, xx.astype(np.int32)] * wy

    # Tapered almond cavity directly in rotated local mouth coordinates!
    u = rx_loc / max(1.0, rx * (0.64 + openness * 0.08))
    half_h = np.maximum(0.0, ry * (0.04 + openness * 0.42) * np.clip(1.0 - u ** 2, 0.0, 1.0) ** 0.75)
    # Slight organic smile curve (corners lift slightly)
    smile_y = -0.14 * ry * (u ** 2)
    cavity_center_y = smile_y + ry * openness * 0.20
    signed_dist = (ry_loc - cavity_center_y) / np.maximum(1.2, half_h)
    in_cav = np.clip((1.0 - np.abs(signed_dist)) / 0.24, 0.0, 1.0) * (np.abs(u) < 0.99).astype(np.float32)
    cav_alpha = (in_cav * min(0.94, 0.56 + openness * 0.38))[:, :, None]

    # Deep natural oral interior shading: dark wine cavity + subtle warm teeth top rim + soft tongue bottom
    cav_col = np.zeros((sh, sw, 3), dtype=np.float32)
    cav_col[:, :, 0] = 52.0
    cav_col[:, :, 1] = 16.0
    cav_col[:, :, 2] = 19.0
    if openness >= 0.36:
        # Soft warm ivory upper teeth hint tucked right under upper lip (never floating gray bar!)
        teeth_band = np.clip(((-0.22 - signed_dist) / 0.32), 0.0, 1.0) * np.clip((1.0 - (u / 0.72) ** 2), 0.0, 1.0)
        teeth_w = (teeth_band * min(0.72, (openness - 0.26) * 0.95))[:, :, None]
        teeth_rgb = np.array([228.0, 214.0, 200.0], dtype=np.float32)
        cav_col = cav_col * (1.0 - teeth_w) + teeth_rgb[None, None, :] * teeth_w
    if openness >= 0.45:
        # Subtle warm dark-rose tongue peeking at bottom of cavity
        tongue_band = np.clip(((signed_dist - 0.20) / 0.35), 0.0, 1.0) * np.clip((1.0 - (u / 0.62) ** 2), 0.0, 1.0)
        tongue_w = (tongue_band * 0.72)[:, :, None]
        tongue_rgb = np.array([142.0, 56.0, 56.0], dtype=np.float32)
        cav_col = cav_col * (1.0 - tongue_w) + tongue_rgb[None, None, :] * tongue_w

    blended = warped.copy()
    blended[:, :, :3] = warped[:, :, :3] * (1.0 - cav_alpha) + cav_col * cav_alpha
    # Soft natural upper-lip crease shadow right above opening
    arr[y0:y1, x0:x1] = np.clip(blended, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGBA")


def _apply_beacon_flash(img: Image.Image, rig: dict[str, Any], flash_amt: float) -> Image.Image:
    b = rig.get("beacon")
    if not b or flash_amt <= 0.05:
        return img
    w, h = img.size
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    bx, by, br = int(b["cx"] * w), int(b["cy"] * h), int(b["r"] * w * (1.0 + flash_amt * 0.75))
    gd.ellipse([bx - br, by - br, bx + br, by + br], fill=(255, 42, 42, int(145 * flash_amt)))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(6, int(w * 0.03))))
    return Image.alpha_composite(img, glow)


def animate_3d_cast_frame(
    base_img: Image.Image,
    rig_key: str,
    mouth_shape: str = "closed",
    blink_amount: float = 0.0,
    flash_amt: float = 0.0,
    scene_mood: str = "office",
    speaking: bool = False,
) -> Image.Image:
    """Apply full live facial + lighting animation to one 3D CGI character cutout frame."""
    rig = FACE_RIGS.get(rig_key)
    out = base_img
    if rig:
        ms = (mouth_shape or "closed").lower()
        if ms != "base":
            openness = MOUTH_SHAPE_OPENNESS.get(ms, 0.0) if speaking else (0.0 if rig.get("mouth", {}).get("base_open") is False else 0.12)
            out = _apply_mouth_animation(out, rig, openness)
        if blink_amount > 0.05:
            out = _apply_blink(out, rig, blink_amount)
        if flash_amt > 0.05:
            out = _apply_beacon_flash(out, rig, flash_amt)
    return harmonize_lighting(out, scene_mood=scene_mood, speaking=speaking)
