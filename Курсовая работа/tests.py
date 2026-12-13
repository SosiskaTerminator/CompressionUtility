import math
import random
import struct
import tempfile
import wave
from pathlib import Path

import filters
from archive import Archive, write_varint
from bwt import BWT
from compressor import Compressor
from huffman import Huffman, pack_lengths, unpack_lengths
from mtf import MTF
from rle import RLE

RUSSIAN = (
    "Съешь ещё этих мягких французских булок, да выпей чаю. "
    "Широкая электрификация южных губерний даст мощный толчок подъёму "
    "сельского хозяйства. В чащах юга жил бы цитрус? Да, но фальшивый экземпляр! "
).encode("utf-8")

results = []


def check(name, func):
    try:
        func()
        results.append((name, True, ""))
    except Exception as error:
        results.append((name, False, f"{type(error).__name__}: {error}"))


def datasets():
    random.seed(2024)
    return [
        ("пустые данные", b""),
        ("один байт", b"a"),
        ("один символ", b"a" * 5000),
        ("шаблон", b"abababab" * 100),
        ("банана", b"banana"),
        ("все 256 байт", bytes(range(256))),
        ("все 256 байт x10", bytes(range(256)) * 10),
        ("русский текст", RUSSIAN * 50),
        ("случайные байты", bytes(random.randrange(256) for _ in range(4000))),
        ("серии", b"a" * 300 + b"b" + b"c" * 255 + b"d" * 256),
    ]


def test_bwt(data):
    bwt = BWT()
    encoded = bwt.encode_BWT(data)
    assert len(encoded) == len(data)
    assert bwt.decode_BWT(encoded, bwt.index) == data


def test_mtf(data):
    mtf = MTF()
    encoded = mtf.encode_MTF(data)
    assert len(encoded) == len(data)
    assert mtf.decode_MTF(encoded) == data


def test_rle(data):
    rle = RLE()
    assert rle.decode_RLE(rle.encode_RLE(data)) == data


def test_huffman(data):
    huffman = Huffman()
    encoded = huffman.encode_Huffman(data)
    if not data:
        assert encoded == b""
        return
    decoded = huffman.decode_Huffman(encoded, len(data), huffman.code_lengths)
    assert decoded == data


def test_pipeline(data):
    compressor = Compressor()
    packed = compressor.pack(data)
    assert compressor.unpack(*packed) == data


def test_filters(data):
    for fid in filters.candidates(len(data)):
        assert filters.revert(filters.apply(data, fid), fid) == data, \
            f"фильтр {fid}"


def test_lengths_table():
    random.seed(7)
    cases = [
        [0] * 256,
        [0] * 255 + [1],
        [1] * 256,
        [20] * 128 + [0] * 128,
        [random.randrange(16) for _ in range(256)],
        [random.randrange(256) for _ in range(256)],
    ]
    for lengths in cases:
        assert unpack_lengths(pack_lengths(lengths)) == lengths


def test_archive():
    root = Path(tempfile.mkdtemp(prefix="bwta_"))
    src = root / "src"
    (src / "sub").mkdir(parents=True)
    (src / "empty").mkdir()
    (src / "text.txt").write_text("привет мир " * 500, encoding="utf-8")
    (src / "sub" / "data.bin").write_bytes(bytes(range(256)) * 40)
    (src / "zero.dat").write_bytes(b"")

    target = root / "test.bwta"
    archive = Archive()
    archive.pack([str(src)], target)

    entries = Archive().list(target)
    assert len(entries) >= 6, "потеряны записи"

    out = root / "out"
    Archive().unpack(target, out)
    for path in src.rglob("*"):
        copy = out / "src" / path.relative_to(src)
        if path.is_dir():
            assert copy.is_dir(), f"нет каталога {copy}"
        else:
            assert copy.read_bytes() == path.read_bytes(), f"файл {path}"


def test_archive_store_mode():
    root = Path(tempfile.mkdtemp(prefix="bwta_"))
    random.seed(3)
    data = bytes(random.randrange(256) for _ in range(50000))
    source = root / "noise.bin"
    source.write_bytes(data)
    target = root / "noise.bwta"
    archive = Archive()
    archive.pack([str(source)], target)
    assert archive.stats[0]["method"] == 0, "шум не сохранён как есть"
    Archive().unpack(target, root / "out")
    assert (root / "out" / "noise.bin").read_bytes() == data


def test_corrupt_archive():
    root = Path(tempfile.mkdtemp(prefix="bwta_"))
    source = root / "text.txt"
    source.write_text("сжатие " * 4000, encoding="utf-8")
    target = root / "text.bwta"
    Archive().pack([str(source)], target)

    blob = bytearray(target.read_bytes())
    blob[len(blob) // 2] ^= 0x10
    broken = root / "broken.bwta"
    broken.write_bytes(blob)
    try:
        Archive().unpack(broken, root / "out")
    except ValueError:
        return
    raise AssertionError("повреждение не обнаружено")


def test_bad_path():
    name = "../evil.txt".encode("utf-8")
    blob = b"BWTA" + write_varint(1) + write_varint(len(name)) + name
    blob += write_varint(0) + b"\x00" * 4 + bytes((0, 0)) + write_varint(0)
    root = Path(tempfile.mkdtemp(prefix="bwta_"))
    archive = root / "evil.bwta"
    archive.write_bytes(blob)
    try:
        Archive().unpack(archive, root / "out")
    except ValueError:
        return
    raise AssertionError("путь с .. принят")


def test_media():
    root = Path(tempfile.mkdtemp(prefix="bwta_"))
    wav = root / "sound.wav"
    bmp = root / "image.bmp"
    make_wav(wav, 2, 22050)
    make_bmp(bmp, 320, 240)

    target = root / "media.bwta"
    archive = Archive()
    archive.pack([str(wav), str(bmp)], target)

    source = wav.stat().st_size + bmp.stat().st_size
    packed = target.stat().st_size
    assert packed < source * 0.7, f"медиа сжались слабо: {packed} из {source}"
    assert all(item["filter"] for item in archive.stats), "фильтры не выбраны"

    out = root / "out"
    Archive().unpack(target, out)
    assert (out / "sound.wav").read_bytes() == wav.read_bytes()
    assert (out / "image.bmp").read_bytes() == bmp.read_bytes()


def make_wav(path, seconds, rate):
    random.seed(5)
    frames = bytearray()
    for i in range(rate * seconds):
        left = int(11000 * math.sin(2 * math.pi * 440 * i / rate)
                   + 2500 * math.sin(2 * math.pi * 220 * i / rate))
        right = int(8000 * math.sin(2 * math.pi * 660 * i / rate))
        left += random.randint(-20, 20)
        right += random.randint(-20, 20)
        frames += struct.pack("<hh", max(-32768, min(32767, left)),
                              max(-32768, min(32767, right)))
    with wave.open(str(path), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(bytes(frames))


def make_bmp(path, width, height):
    random.seed(11)
    row = (width * 3 + 3) // 4 * 4
    body = bytearray()
    for y in range(height):
        line = bytearray()
        for x in range(width):
            red = x * 255 // width + random.randint(-8, 8)
            green = y * 255 // height + random.randint(-8, 8)
            blue = (x + y) * 255 // (width + height) + random.randint(-8, 8)
            line += bytes((max(0, min(255, red)),
                           max(0, min(255, green)),
                           max(0, min(255, blue))))
        line += b"\x00" * (row - width * 3)
        body += line
    header = struct.pack("<2sIHHI", b"BM", 54 + len(body), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0,
                       len(body), 2835, 2835, 0, 0)
    path.write_bytes(header + info + body)


def main():
    for name, data in datasets():
        check(f"BWT: {name}", lambda d=data: test_bwt(d))
        check(f"MTF: {name}", lambda d=data: test_mtf(d))
        check(f"RLE: {name}", lambda d=data: test_rle(d))
        check(f"Хаффман: {name}", lambda d=data: test_huffman(d))
        check(f"конвейер: {name}", lambda d=data: test_pipeline(d))
        check(f"фильтры: {name}", lambda d=data: test_filters(d))

    check("таблица длин", test_lengths_table)
    check("архив с каталогами", test_archive)
    check("режим без сжатия", test_archive_store_mode)
    check("повреждённый архив", test_corrupt_archive)
    check("недопустимый путь", test_bad_path)
    check("изображение и звук", test_media)

    failed = 0
    for name, ok, error in results:
        if not ok:
            failed += 1
            print(f"[FAIL] {name}: {error}")
    print(f"\nвсего проверок: {len(results)}, успешно: {len(results) - failed}, "
          f"ошибок: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
