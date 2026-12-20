"""The video reads the recordings exactly as the recorder wrote them."""

import numpy as np

from corridor_ai.reporting.presentation_media import decode
from corridor_ai.reporting.replay_v2 import encode


def test_decode_is_the_inverse_of_encode():
    frames = [[(7, 12.3, 456.7, 10.0), (9, 0.0, 3000.0, 0.0)], [], [(7, 22.3, 456.7, 5.0)]]
    out = decode(encode(frames))
    assert [len(xy) for xy, _ in out] == [2, 0, 1]
    np.testing.assert_allclose(out[0][0], [[12.3, 456.7], [0.0, 3000.0]])
    assert out[0][1].tolist() == [36, 0]
    np.testing.assert_allclose(out[2][0], [[22.3, 456.7]])
