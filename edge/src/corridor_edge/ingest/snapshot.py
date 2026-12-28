"""One full-size picture of one camera, e.g. for drawing its lanes."""

import asyncio

import cv2
import numpy as np

from corridor_edge.stream.reader import StreamSettings, make_client, open_stream

PREVIEW_PARTS = 3  # the server sends a small preview first


async def grab(url: str, settings: StreamSettings, min_height: int) -> tuple[bytes, np.ndarray]:
    """Raises RuntimeError when no full-size picture arrives. One connection, closed at once."""
    async with make_client(settings, max_connections=1) as client:
        async with open_stream(client, url, settings) as stream:
            if stream.status_code != 200:
                raise RuntimeError(f"HTTP {stream.status_code}")
            number = 0
            async for part in stream.parts():
                number += 1
                image = await asyncio.to_thread(
                    cv2.imdecode, np.frombuffer(part.jpeg, np.uint8), cv2.IMREAD_COLOR
                )
                if image is not None and image.shape[0] >= min_height:
                    return part.jpeg, image
                if number > PREVIEW_PARTS:
                    break
    raise RuntimeError("no full-size picture")
