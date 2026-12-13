from bwt import BWT
from huffman import Huffman
from mtf import MTF
from rle import RLE


class Compressor:
    def pack(self, data):
        bwt = BWT()
        bwt_data = bwt.encode_BWT(data)
        mtf_data = MTF().encode_MTF(bwt_data)
        rle_data = RLE().encode_RLE(mtf_data)

        counts = rle_data[0::2]
        values = rle_data[1::2]
        count_huffman = Huffman()
        count_payload = count_huffman.encode_Huffman(counts)
        value_huffman = Huffman()
        value_payload = value_huffman.encode_Huffman(values)

        return (bwt.index, len(counts),
                count_payload, count_huffman.code_lengths,
                value_payload, value_huffman.code_lengths)

    def unpack(self, index, pairs, count_payload, count_lengths,
               value_payload, value_lengths):
        counts = Huffman().decode_Huffman(count_payload, pairs, count_lengths)
        values = Huffman().decode_Huffman(value_payload, pairs, value_lengths)

        rle_data = bytearray(pairs * 2)
        rle_data[0::2] = counts
        rle_data[1::2] = values

        mtf_data = RLE().decode_RLE(bytes(rle_data))
        bwt_data = MTF().decode_MTF(mtf_data)
        return BWT().decode_BWT(bwt_data, index)
