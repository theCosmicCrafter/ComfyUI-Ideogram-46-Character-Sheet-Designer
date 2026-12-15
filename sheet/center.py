"""Center a single row of figures only when separated by white gutters."""
import json


def _placements(minima, counts, panels, width, height):
    import numpy as np

    # Ignore isolated noise for detection, but never erase a detached detail.
    columns = np.flatnonzero(counts > height * .004)
    bands = [band for band in np.split(columns, np.flatnonzero(np.diff(columns) > max(1, width * .004)) + 1)
             if len(band) > width * .006]
    if len(bands) != len(panels):
        return []
    margin = max(2, round(width * .003))
    white = 245 / 255
    moves = []
    end = 0
    for band, (left, right) in zip(bands, panels):
        a, b = int(band[0]) - margin, int(band[-1]) + margin + 1
        target = a + round((left + right - a - b) / 2)
        if not left <= (a + b) / 2 < right or target < left or target + b - a > right:
            return []
        if a < end or b > len(minima) or (minima[end:a+2] < white).any() or (minima[b-2:b] < white).any():
            return []
        moves.append((a, b, target))
        end = b
    return [] if (minima[end:] < white).any() else moves


class Ideogram46CenterRow:
    """Internal graph operation. Receives decoded pixels, never a file or seed."""
    DEV_ONLY = True
    CATEGORY = 'internal/Ideogram 4.6'
    RETURN_TYPES = ('IMAGE',)
    FUNCTION = 'center'

    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'image': ('IMAGE',), 'bounds': ('STRING',)}}

    def center(self, image, bounds):
        (x, y, r, b), panels = json.loads(bounds)
        batch, height, width, channels = image.shape
        if batch != 1 or channels != 3 or not (0 <= x < r <= width and 0 <= y < b <= height):
            return (image,)
        row = image[0, y:b, x:r]
        dark = row.amin(dim=-1)
        minima = dark.amin(dim=0).float().cpu().numpy()
        counts = (dark < 235 / 255).sum(dim=0).cpu().numpy()
        moves = _placements(minima, counts, panels, width, height)
        if not any(a != target for a, _, target in moves):
            return (image,)
        result = image.clone()
        dest = result[0, y:b, x:r]
        dest.fill_(1)
        for a, stop, target in moves:
            dest[:, target:target + stop - a] = row[:, a:stop]
        return (result,)
