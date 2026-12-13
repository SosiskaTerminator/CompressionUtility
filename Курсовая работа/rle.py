class RLE:
    def encode_RLE(self, data):
        n = len(data)
        out = bytearray()
        pos = 0
        while pos < n:
            sym = data[pos]
            end = pos + 1
            limit = min(n, pos + 255)
            while end < limit and data[end] == sym:
                end += 1
            out.append(end - pos)
            out.append(sym)
            pos = end
        return bytes(out)

    def decode_RLE(self, data):
        if len(data) % 2:
            raise ValueError("в потоке RLE нечётное число байтов")
        out = bytearray()
        for pos in range(0, len(data), 2):
            count = data[pos]
            if count == 0:
                raise ValueError("нулевая длина серии")
            out += bytes((data[pos + 1],)) * count
        return bytes(out)
