class BWT:
    def __init__(self):
        self.index = 0

    def encode_BWT(self, data):
        n = len(data)
        if n <= 1:
            self.index = 0
            return bytes(data)
        order = self._order(data)
        self.index = order.index(0)
        last = bytearray(n)
        for pos, start in enumerate(order):
            last[pos] = data[start - 1] if start else data[-1]
        return bytes(last)

    def decode_BWT(self, data, index=None):
        n = len(data)
        if n <= 1:
            return bytes(data)
        if index is None:
            index = self.index
        if not 0 <= index < n:
            raise ValueError(f"неверный индекс BWT: {index}")

        start = [0] * 256
        total = 0
        for sym in range(256):
            start[sym] = total
            total += data.count(sym)

        lf = [0] * n
        seen = start[:]
        for pos, sym in enumerate(data):
            lf[pos] = seen[sym]
            seen[sym] += 1

        out = bytearray(n)
        row = index
        for pos in range(n - 1, -1, -1):
            out[pos] = data[row]
            row = lf[row]
        return bytes(out)

    @staticmethod
    def _order(data):
        n = len(data)
        order = list(range(n))
        rank = list(data)
        base = max(n, 256) + 1
        k = 1
        while k < n:
            shifted = rank[k:] + rank[:k]
            keys = [a * base + b for a, b in zip(rank, shifted)]
            order.sort(key=keys.__getitem__)
            new_rank = [0] * n
            cls = 0
            prev = order[0]
            prev_key = keys[prev]
            for pos in range(1, n):
                cur = order[pos]
                if keys[cur] != prev_key:
                    cls += 1
                    prev_key = keys[cur]
                new_rank[cur] = cls
            rank = new_rank
            if cls == n - 1:
                break
            k <<= 1
        return order
