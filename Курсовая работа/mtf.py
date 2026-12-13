class MTF:
    def encode_MTF(self, data):
        table = list(range(256))
        out = bytearray(len(data))
        for pos, sym in enumerate(data):
            rank = table.index(sym)
            out[pos] = rank
            if rank:
                table.pop(rank)
                table.insert(0, sym)
        return bytes(out)

    def decode_MTF(self, data):
        table = list(range(256))
        out = bytearray(len(data))
        for pos, rank in enumerate(data):
            sym = table[rank]
            out[pos] = sym
            if rank:
                table.pop(rank)
                table.insert(0, sym)
        return bytes(out)
