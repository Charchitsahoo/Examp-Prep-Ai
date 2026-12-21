"""Turn positioned text blocks into reading order."""

from typing import NamedTuple


class Block(NamedTuple):
    x0: float
    y0: float
    x1: float
    y1: float
    text: str


# A block wider than this share of the page spans both columns (headings, footers).
SPANNING = 0.6
# Each column must be this wide on average. Keeps a narrow marks column
# ("(10)") next to its question instead of being read as a second column.
MIN_COLUMN = 0.25


def _top_down(blocks: list[Block]) -> list[Block]:
    # Blocks within a few points vertically count as one line, read left to right.
    return sorted(blocks, key=lambda b: (round(b.y0 / 5), b.x0))


def _order_band(blocks: list[Block], width: float) -> list[Block]:
    middle = width / 2
    slack = width * 0.02
    left = [b for b in blocks if b.x1 <= middle + slack]
    right = [b for b in blocks if b.x0 >= middle - slack and b not in left]

    def wide_enough(column: list[Block]) -> bool:
        return bool(column) and sum(b.x1 - b.x0 for b in column) / len(column) >= width * MIN_COLUMN

    if len(left) + len(right) == len(blocks) and wide_enough(left) and wide_enough(right):
        return _top_down(left) + _top_down(right)
    return _top_down(blocks)


def reading_order(blocks: list[Block], page_width: float) -> str:
    ordered: list[Block] = []
    band: list[Block] = []
    for block in sorted(blocks, key=lambda b: (b.y0, b.x0)):
        if block.x1 - block.x0 > page_width * SPANNING:
            ordered += _order_band(band, page_width) + [block]
            band = []
        else:
            band.append(block)
    ordered += _order_band(band, page_width)
    return "\n".join(b.text.strip() for b in ordered if b.text.strip())
