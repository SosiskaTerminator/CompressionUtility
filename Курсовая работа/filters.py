def candidates(size):
    ids = [0, 1, 2, 3, 4]
    for step in (2, 3, 4):
        if size >= step * 8:
            ids.append(3 + step)
    return ids


def apply(data, fid):
    if fid == 0:
        return data
    if 1 <= fid <= 4:
        return _delta(data, fid)
    return _shuffle(data, fid - 3)


def revert(data, fid):
    if fid == 0:
        return data
    if 1 <= fid <= 4:
        return _undelta(data, fid)
    return _unshuffle(data, fid - 3)


def name(fid):
    if fid == 0:
        return "нет"
    if fid <= 4:
        return f"дельта {fid}"
    return f"плоскости {fid - 3}"


def _delta(data, step):
    out = bytearray(data)
    for pos in range(len(out) - 1, step - 1, -1):
        out[pos] = (data[pos] - data[pos - step]) & 0xFF
    return bytes(out)


def _undelta(data, step):
    out = bytearray(data)
    for pos in range(step, len(out)):
        out[pos] = (out[pos] + out[pos - step]) & 0xFF
    return bytes(out)


def _shuffle(data, step):
    return b"".join(data[pos::step] for pos in range(step))


def _unshuffle(data, step):
    n = len(data)
    out = bytearray(n)
    pos = 0
    for k in range(step):
        count = (n - k + step - 1) // step
        out[k::step] = data[pos:pos + count]
        pos += count
    return bytes(out)
