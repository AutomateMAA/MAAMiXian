"""Read the 8×8 reclamation grid and plan placements across the visible tray."""

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

SIZE = 8
STEP = 63
ORIGIN = (453, 163)  # Center of the top-left cell in a 1280×720 screenshot.
ROWS = tuple(255 << (8 * i) for i in range(SIZE))
COLS = tuple(0x0101010101010101 << i for i in range(SIZE))
LINES = ROWS + COLS


@dataclass(frozen=True)
class Piece:
    slot: int
    cells: tuple[tuple[int, int], ...]
    source: tuple[int, int]
    grab: tuple[int, int]


def pixel_bounds(mask, minimum=10):
    def longest_run(counts):
        indices = np.flatnonzero(counts >= minimum)
        runs = np.split(indices, np.flatnonzero(np.diff(indices) > 4) + 1)
        return max(runs, key=len)

    ys = longest_run(mask.sum(axis=1))
    xs = longest_run(mask.sum(axis=0))
    if len(xs) and len(ys):
        return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1
    return None


def read_board(image):
    board = 0
    uncertain = 0
    for row in range(SIZE):
        for col in range(SIZE):
            x, y = grid_center(row, col)
            patch = image[y - 15:y + 16, x - 15:x + 16, :3]
            center_chroma = float(np.median(np.ptp(patch, axis=2)))
            value = float(np.median(patch.max(axis=2)))
            # Some planted tiles have a shaded center. Their colored leaves
            # cover the rest of the cell, unlike the faint rings on empty soil.
            interior = image[y - 23:y + 24, x - 23:x + 24, :3]
            color_coverage = (np.ptp(interior, axis=2) >= 26).mean()
            if color_coverage >= .30 or center_chroma >= 23 or value >= 117:
                board |= 1 << (row * SIZE + col)
            elif not (color_coverage <= .15 and center_chroma <= 22 and 73 <= value <= 112):
                # One ambiguous cell should not invalidate the whole board.
                # Reserve it so the planner cannot drop a piece over it.
                board |= 1 << (row * SIZE + col)
                uncertain += 1
    return board if uncertain <= 4 else None


def read_piece(image, slot):
    x0, y0 = 1061, (103, 303, 504)[slot]
    crop = image[y0:y0 + 152, x0:x0 + 156, :3]
    # Tray art is dark violet. The floor tiles have a brighter green channel,
    # including the brown planted tiles and the muted blue tiles.
    mask = (crop[:, :, 1] >= 44) & (crop[:, :, 2] >= 43) & (crop.max(axis=2) < 222)
    box = pixel_bounds(mask)
    if box is None:
        return None
    x1, y1, x2, y2 = box
    width, height = x2 - x1, y2 - y1
    cols, rows = round(width / 29), round(height / 29)
    if not (1 <= cols <= 5 and 1 <= rows <= 5):
        return None
    if not (24 <= width / cols <= 34 and 24 <= height / rows <= 34):
        return None
    cells = []
    centers = []
    for row in range(rows):
        for col in range(cols):
            x = round(x1 + (col + .5) * width / cols)
            y = round(y1 + (row + .5) * height / rows)
            fill = mask[y - 7:y + 8, x - 7:x + 8].mean()
            if fill >= .67:
                cells.append((row, col))
                centers.append((x + x0, y + y0))
            elif fill > .2:
                return None
    if not cells or not ({r for r, _ in cells} >= {0, rows - 1} and
                         {c for _, c in cells} >= {0, cols - 1}):
        return None
    connected = {cells[0]}
    for _ in cells:
        connected |= {(r, c) for r, c in cells if any(
            (r + dr, c + dc) in connected for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0))
        )}
    if len(connected) != len(cells):
        return None
    index = min(range(len(cells)), key=lambda i: (
        (cells[i][0] - (rows - 1) / 2) ** 2 + (cells[i][1] - (cols - 1) / 2) ** 2
    ))
    return Piece(slot, tuple(cells), centers[index], cells[index])


def grid_center(row, col):
    return ORIGIN[0] + STEP * col, ORIGIN[1] + STEP * row


def drag_target(piece, row, col, retry):
    """Try a different horizontal anchor for shapes with an empty center."""
    grab_row, grab_col = piece.grab
    x, y = grid_center(row + grab_row, col + grab_col)
    center_col = max(c for _, c in piece.cells) / 2
    center_shift = round((center_col - grab_col) * STEP)
    if abs(center_shift) >= STEP - 1:
        # A long L can only be grabbed from its arms. The held preview
        # may be anchored closer to the shape center than to that cell.
        x_offset, y_offset = (
            (0, 24), (center_shift, 24),
            (center_shift // 2, 48), (center_shift + center_shift // 2, 24),
        )[retry]
    else:
        x_offset, y_offset = ((0, 24), (0, 0), (0, 48), (0, -24))[retry]
    return x + x_offset, y + y_offset


@lru_cache(maxsize=128)
def placements(cells):
    height = max(r for r, _ in cells) + 1
    width = max(c for _, c in cells) + 1
    return tuple(
        (row, col, sum(1 << ((row + r) * SIZE + col + c) for r, c in cells))
        for row in range(SIZE - height + 1)
        for col in range(SIZE - width + 1)
    )


def clear_lines(board):
    mask = count = 0
    for line in LINES:
        if board & line == line:
            mask |= line
            count += 1
    return board & ~mask, count


def space_score(board):
    # Compact near-full lines leave larger contiguous regions than scattered tiles.
    concentration = sum((board & line).bit_count() ** 2 for line in LINES)
    empty = (~board) & 0xFFFFFFFFFFFFFFFF
    neighbors = ((empty & ~COLS[7]) << 1) | ((empty & ~COLS[0]) >> 1) | (empty << 8) | (empty >> 8)
    isolated = (empty & ~neighbors).bit_count()
    room = sum(not (board & mask) for _, _, mask in placements(tuple(
        (r, c) for r in range(3) for c in range(3)
    )))
    return concentration * .12 + room * 1.4 - isolated * 9 - board.bit_count() * 1.8


def best_move(board, pieces, excluded=()):
    """Bounded beam search through all currently visible pieces, in any order."""
    by_slot = {piece.slot: piece for piece in pieces}
    beam = [(0, board, tuple(by_slot), None)]
    best = None
    for _ in pieces:
        candidates = {}
        for points, layout, available, first in beam:
            for slot in available:
                piece = by_slot[slot]
                remaining = tuple(i for i in available if i != slot)
                for row, col, mask in placements(piece.cells):
                    move = (slot, row, col)
                    if layout & mask or (first is None and move in excluded):
                        continue
                    after, lines = clear_lines(layout | mask)
                    score = points + 80 * lines + 16 * lines * lines + len(piece.cells) * 2
                    key = (after, remaining)
                    if key not in candidates or score > candidates[key][0]:
                        candidates[key] = (score, after, remaining, first or move)
        if not candidates:
            break
        beam = sorted(candidates.values(), key=lambda s: s[0] + space_score(s[1]), reverse=True)[:14]
        best = beam[0][3]
    if best is None:
        return None
    slot, row, col = best
    return by_slot[slot], row, col


def recovery_move(board, pieces, misses):
    if not misses:
        return best_move(board, pieces)

    attempts = Counter(misses)
    last_slot = misses[-1][0]
    # Try an untouched placement with another piece before adjusting the same
    # piece's touch offset. In particular, a failed L block needn't end the turn.
    last_piece = next((piece for piece in pieces if piece.slot == last_slot), None)
    same_slot = {
        (last_slot, row, col) for row, col, _ in placements(last_piece.cells)
    } if last_piece else set()
    if len(misses) < 5:
        move = best_move(board, pieces, attempts.keys() | same_slot)
        if move is not None:
            return move
        move = best_move(board, pieces, attempts)
        if move is not None:
            return move

    # Try other offsets only after giving the untouched placements a chance.
    # Each placement may be attempted with at most four distinct offsets.
    exhausted = {move for move, count in attempts.items() if count >= 4}
    exhausted.add(misses[-1])
    move = best_move(board, pieces, exhausted)
    if move is not None:
        return move
    return best_move(board, pieces, {move for move, count in attempts.items() if count >= 4})
