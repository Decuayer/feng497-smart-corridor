"""Synthetic night, rain and fog on real pictures (proposal objective 3.4).

ASSUMPTION: simple image models, not a renderer. They answer "how much does recall drop when the
picture loses light or contrast", not "how good is the camera on a rainy night": there are no
headlight glare, wet reflections or drops on the lens. Boxes stay valid (nothing moves).
"""

from __future__ import annotations

import cv2
import numpy as np

CONDITIONS = ("clear", "night", "night_heavy", "rain", "rain_heavy", "fog", "fog_heavy")


def night(img: np.ndarray, rng: np.random.Generator, gain: float, noise: float) -> np.ndarray:
    """Less light (gamma 1.6 and `gain`), a cold cast and sensor noise (sigma, 0-255)."""
    x = (img.astype(np.float32) / 255) ** 1.6 * gain * np.array([1.1, 1.0, 0.85], np.float32)
    return np.clip(x * 255 + rng.normal(0, noise, img.shape), 0, 255).astype(np.uint8)


def rain(img: np.ndarray, rng: np.random.Generator, drops: float, veil: float) -> np.ndarray:
    """Streaks (`drops` per 1000 pixels) under a grey veil, slightly out of focus."""
    h, w = img.shape[:2]
    seeds = (rng.random((h, w)) < drops / 1000).astype(np.float32)
    n = max(9, h // 40) | 1
    kernel = np.zeros((n, n), np.float32)
    cv2.line(kernel, (n // 2 + n // 6, 0), (n // 2 - n // 6, n - 1), 1.0, 1)
    streaks = np.clip(cv2.filter2D(seeds, -1, kernel), 0, 1)[..., None]
    x = cv2.GaussianBlur(img, (0, 0), 0.8).astype(np.float32) * (1 - veil) + 150 * veil
    return np.clip(x * (1 - 0.6 * streaks) + 225 * 0.6 * streaks, 0, 255).astype(np.uint8)


def fog(img: np.ndarray, near: float, far: float) -> np.ndarray:
    """Koschmieder: transmission from `near` (bottom row) to `far` (top row), air light 215."""
    t = np.linspace(far, near, img.shape[0], dtype=np.float32)[:, None, None]
    return np.clip(img.astype(np.float32) * t + 215 * (1 - t), 0, 255).astype(np.uint8)


def apply(img: np.ndarray, condition: str, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    if condition == "clear":
        return img
    if condition == "night":
        return night(img, rng, gain=0.45, noise=6)
    if condition == "night_heavy":
        return night(img, rng, gain=0.2, noise=10)
    if condition == "rain":
        return rain(img, rng, drops=1.5, veil=0.25)
    if condition == "rain_heavy":
        return rain(img, rng, drops=5, veil=0.45)
    if condition == "fog":
        return fog(img, near=0.75, far=0.4)
    if condition == "fog_heavy":
        return fog(img, near=0.5, far=0.12)
    raise ValueError(f"unknown condition {condition!r}: one of {', '.join(CONDITIONS)}")
