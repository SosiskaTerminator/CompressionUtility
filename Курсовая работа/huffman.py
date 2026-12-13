import heapq
from collections import Counter

from rle import RLE


class Huffman:
    def __init__(self):
        self.code_lengths = [0] * 256
        self.codes = {}
        self.max_len = 0
        self.symbol_count = 0

    def encode_Huffman(self, data):
        self.symbol_count = len(data)
        self.code_lengths = self._lengths(data)
        self._build_codes()

        out = bytearray()
        buf = 0
        bits = 0
        for sym in data:
            code, length = self.codes[sym]
            buf = (buf << length) | code
            bits += length
            while bits >= 8:
                bits -= 8
                out.append((buf >> bits) & 0xFF)
                buf &= (1 << bits) - 1
        if bits:
            out.append((buf << (8 - bits)) & 0xFF)
        return bytes(out)

    def decode_Huffman(self, data, out_size=None, code_lengths=None):
        if code_lengths is not None:
            if len(code_lengths) != 256:
                raise ValueError("в таблице кодов должно быть 256 длин")
            self.code_lengths = list(code_lengths)
        if out_size is None:
            out_size = self.symbol_count
        if out_size == 0:
            return b""
        if not data:
            raise ValueError("пустой поток при ненулевом размере выхода")

        table, slow = self._decode_table()
        max_len = self.max_len
        out = bytearray(out_size)

        if table is not None:
            mask = (1 << max_len) - 1
            buf = 0
            bits = 0
            pos = 0
            filled = 0
            n = len(data)
            while filled < out_size:
                while bits < max_len and pos < n:
                    buf = (buf << 8) | data[pos]
                    pos += 1
                    bits += 8
                if bits < max_len:
                    window = (buf << (max_len - bits)) & mask
                else:
                    window = (buf >> (bits - max_len)) & mask
                entry = table[window]
                if entry is None:
                    raise ValueError("повреждённый поток Хаффмана")
                sym, length = entry
                if length > bits:
                    raise ValueError("поток Хаффмана оборван")
                bits -= length
                buf &= (1 << bits) - 1
                out[filled] = sym
                filled += 1
            return bytes(out)

        acc = 0
        length = 0
        filled = 0
        for byte in data:
            for shift in range(7, -1, -1):
                acc = (acc << 1) | ((byte >> shift) & 1)
                length += 1
                sym = slow.get((length, acc))
                if sym is not None:
                    out[filled] = sym
                    filled += 1
                    if filled == out_size:
                        return bytes(out)
                    acc = 0
                    length = 0
        raise ValueError("поток Хаффмана оборван")

    def _lengths(self, data):
        lengths = [0] * 256
        if not data:
            return lengths

        freq = Counter(data)
        used = [sym for sym in range(256) if freq[sym]]
        if len(used) == 1:
            lengths[used[0]] = 1
            return lengths

        left = []
        right = []
        symbol = []
        heap = []
        order = 0
        for sym in used:
            left.append(-1)
            right.append(-1)
            symbol.append(sym)
            heapq.heappush(heap, (freq[sym], order, len(symbol) - 1))
            order += 1
        while len(heap) > 1:
            weight_a, _, node_a = heapq.heappop(heap)
            weight_b, _, node_b = heapq.heappop(heap)
            left.append(node_a)
            right.append(node_b)
            symbol.append(-1)
            heapq.heappush(heap, (weight_a + weight_b, order, len(symbol) - 1))
            order += 1

        stack = [(heap[0][2], 0)]
        while stack:
            node, depth = stack.pop()
            if symbol[node] >= 0:
                lengths[symbol[node]] = max(depth, 1)
            else:
                stack.append((left[node], depth + 1))
                stack.append((right[node], depth + 1))
        return lengths

    def _build_codes(self):
        pairs = sorted((length, sym)
                       for sym, length in enumerate(self.code_lengths)
                       if length)
        self.codes = {}
        code = 0
        prev = 0
        for length, sym in pairs:
            code <<= length - prev
            self.codes[sym] = (code, length)
            code += 1
            prev = length
        self.max_len = pairs[-1][0] if pairs else 0

    def _decode_table(self):
        self._build_codes()
        if self.max_len == 0:
            raise ValueError("пустая таблица Хаффмана")
        if self.max_len > 16:
            slow = {(length, code): sym
                    for sym, (code, length) in self.codes.items()}
            return None, slow

        size = 1 << self.max_len
        table = [None] * size
        for sym, (code, length) in self.codes.items():
            block = 1 << (self.max_len - length)
            start = code * block
            entry = (sym, length)
            for index in range(start, start + block):
                table[index] = entry
        return table, None


def pack_lengths(lengths):
    variants = [(0, RLE().encode_RLE(bytes(lengths)))]
    if max(lengths) <= 15:
        nibbles = bytearray(128)
        for pos, length in enumerate(lengths):
            nibbles[pos >> 1] |= length << (4 if pos % 2 == 0 else 0)
        variants.append((1, bytes(nibbles)))
    mode, body = min(variants, key=lambda item: len(item[1]))
    return bytes((mode,)) + body


def unpack_lengths(blob):
    if not blob:
        raise ValueError("пустая таблица кодов")
    mode, body = blob[0], blob[1:]
    if mode == 0:
        lengths = list(RLE().decode_RLE(body))
    elif mode == 1:
        if len(body) != 128:
            raise ValueError("неверный размер таблицы кодов")
        lengths = []
        for byte in body:
            lengths.append(byte >> 4)
            lengths.append(byte & 0x0F)
    else:
        raise ValueError(f"неизвестный вид таблицы: {mode}")
    if len(lengths) != 256:
        raise ValueError("в таблице кодов должно быть 256 длин")
    return lengths
