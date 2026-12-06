"""Tea-room geometry decisions; no character artwork or dialogue text is assumed."""
import numpy as np


def red_hearts(image):
    """Find red connected shapes in the guest area, using a small numpy-only mask."""
    b, g, r = (image[:, :, i].astype(np.int16) for i in range(3))
    mask = (r > 135) & (r > g * 1.4) & (r > b * 1.35)
    mask[:145] = False
    mask[560:] = False
    mask[:, :160] = False
    mask[:, 1240:] = False
    # Iterate just red pixels; visit each connected pixel once.
    seen = np.zeros(mask.shape, dtype=bool)
    result = []
    height, width = mask.shape
    for y, x in zip(*np.nonzero(mask)):
        if seen[y, x]:
            continue
        stack = [(int(x), int(y))]
        seen[y, x] = True
        xs, ys = [], []
        while stack:
            px, py = stack.pop()
            xs.append(px); ys.append(py)
            for nx, ny in ((px-1,py),(px+1,py),(px,py-1),(px,py+1)):
                if 0 <= nx < width and 0 <= ny < height and mask[ny,nx] and not seen[ny,nx]:
                    seen[ny,nx] = True
                    stack.append((nx,ny))
        x0,y0 = min(xs),min(ys)
        w,h = max(xs)-x0+1,max(ys)-y0+1
        if 24 <= w <= 56 and 20 <= h <= 44 and len(xs) > 220 and .8 < w/h < 2:
            result.append([x0,y0,w,h])
    return result


def choose_guest(guests):
    """Prefer any confirmed value below 10; all-10 falls back to a known guest."""
    if not guests:
        raise ValueError('未识别到可确认红心数字的器者')
    valid = [g for g in guests if 0 <= g['value'] <= 10]
    if not valid:
        raise ValueError('红心数字超出范围')
    return min(valid, key=lambda g: (g['value'] == 10, g['value'], g['box'][1], g['box'][0]))


def choose_option(options, hearts):
    if not options:
        raise ValueError('没有可确认的对话选项')
    rows = sorted(options, key=lambda b: b[1])
    marked = [b for b in rows if any(0 <= b[1] + b[3]/2 - (h[1]+h[3]/2) <= 65 for h in hearts)]
    return (marked or rows)[-1]
