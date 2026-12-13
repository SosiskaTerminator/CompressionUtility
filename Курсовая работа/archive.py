import time
import zlib
from pathlib import Path, PurePosixPath

import filters
from compressor import Compressor
from huffman import pack_lengths, unpack_lengths

MAGIC = b"BWTA"
SUFFIX = ".bwta"
SAMPLE = 1 << 16


def write_varint(value):
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def read_varint(data, pos):
    value = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise ValueError("архив обрывается")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7
        if shift > 63:
            raise ValueError("слишком длинное число в заголовке")


class Archive:
    def __init__(self):
        self.stats = []

    def pack(self, paths, target):
        target = Path(target)
        skip = target.resolve()
        items = [item for item in self._collect(paths) if item[1].resolve() != skip]
        self.stats = []
        with open(target, "wb") as file:
            file.write(MAGIC)
            file.write(write_varint(len(items)))
            for name, path, is_dir in items:
                if is_dir:
                    self._write_entry(file, name, 0, 0, 2, 0, b"")
                    continue
                data = path.read_bytes()
                started = time.perf_counter()
                method, fid, blob = self._compress(data)
                self.stats.append({
                    "name": name,
                    "size": len(data),
                    "packed": len(blob),
                    "method": method,
                    "filter": fid,
                    "time": time.perf_counter() - started,
                })
                self._write_entry(file, name, len(data), zlib.crc32(data),
                                  method, fid, blob)
        return target

    def unpack(self, source, out_dir):
        data = Path(source).read_bytes()
        if not data.startswith(MAGIC):
            raise ValueError("это не архив BWTA")
        pos = len(MAGIC)
        count, pos = read_varint(data, pos)
        root = Path(out_dir)
        files = 0
        total = 0
        for _ in range(count):
            name, size, crc, method, fid, payload_size, pos = self._header(data, pos)
            payload = data[pos:pos + payload_size]
            pos += payload_size
            target = self._target(root, name)
            if method == 2:
                target.mkdir(parents=True, exist_ok=True)
                continue
            if method == 1:
                raw = filters.revert(self._unpack_blob(payload), fid)
            elif method == 0:
                raw = payload
            else:
                raise ValueError(f"неизвестный метод сжатия: {method}")
            if len(raw) != size:
                raise ValueError(f"размер файла {name} не совпал")
            if zlib.crc32(raw) != crc:
                raise ValueError(f"контрольная сумма файла {name} не совпала")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            files += 1
            total += len(raw)
        return files, total

    def list(self, source):
        data = Path(source).read_bytes()
        if not data.startswith(MAGIC):
            raise ValueError("это не архив BWTA")
        pos = len(MAGIC)
        count, pos = read_varint(data, pos)
        entries = []
        for _ in range(count):
            name, size, crc, method, fid, payload_size, pos = self._header(data, pos)
            entries.append({
                "name": name,
                "size": size,
                "packed": payload_size,
                "method": method,
                "filter": fid,
            })
            pos += payload_size
        return entries

    def _compress(self, data):
        if len(data) < 8:
            return 0, 0, data
        sample = self._sample(data)
        best_fid = 0
        best_size = None
        if self._is_text(sample):
            best_size = self._packed_size(sample)
        else:
            for fid in filters.candidates(len(sample)):
                packed_size = self._packed_size(filters.apply(sample, fid))
                if best_size is None or packed_size < best_size:
                    best_fid = fid
                    best_size = packed_size
        if best_size >= len(sample) * 0.995:
            return 0, 0, data

        (index, pairs, count_payload, count_lengths,
         value_payload, value_lengths) = Compressor().pack(
            filters.apply(data, best_fid)
        )
        count_table = pack_lengths(count_lengths)
        value_table = pack_lengths(value_lengths)
        blob = (write_varint(index) + write_varint(pairs)
                + write_varint(len(count_table)) + count_table
                + write_varint(len(count_payload)) + count_payload
                + write_varint(len(value_table)) + value_table
                + value_payload)
        if len(blob) >= len(data):
            return 0, 0, data
        return 1, best_fid, blob

    @staticmethod
    def _packed_size(data):
        packed = Compressor().pack(data)
        return len(packed[2]) + len(packed[4])

    @staticmethod
    def _sample(data):
        n = len(data)
        if n <= SAMPLE:
            return data
        start = n // 2 - SAMPLE // 2
        return data[start:start + SAMPLE]

    @staticmethod
    def _is_text(sample):
        try:
            text = sample.decode("utf-8")
        except UnicodeDecodeError as error:
            if error.start < len(sample) - 3:
                return False
            try:
                text = sample[:error.start].decode("utf-8")
            except UnicodeDecodeError:
                return False
        bad = sum(1 for ch in text if ord(ch) < 32 and ch not in "\t\n\r")
        return bad <= len(text) * 0.02

    @staticmethod
    def _collect(paths):
        items = []
        for raw in paths:
            path = Path(raw)
            if not path.exists():
                raise ValueError(f"нет такого файла: {path}")
            base = path.parent
            if path.is_dir():
                items.append((Archive._name(path, base), path, True))
                for child in sorted(path.rglob("*")):
                    items.append((Archive._name(child, base), child, child.is_dir()))
            else:
                items.append((Archive._name(path, base), path, False))
        names = [name for name, _, _ in items]
        if len(names) != len(set(names)):
            raise ValueError("в архиве повторяются имена")
        return items

    @staticmethod
    def _name(path, base):
        return path.relative_to(base).as_posix()

    @staticmethod
    def _write_entry(file, name, size, crc, method, fid, payload):
        raw = name.encode("utf-8")
        file.write(write_varint(len(raw)))
        file.write(raw)
        file.write(write_varint(size))
        file.write(crc.to_bytes(4, "little"))
        file.write(bytes((method, fid)))
        file.write(write_varint(len(payload)))
        file.write(payload)

    @staticmethod
    def _header(data, pos):
        length, pos = read_varint(data, pos)
        if pos + length > len(data):
            raise ValueError("архив обрывается")
        name = data[pos:pos + length].decode("utf-8")
        pos += length
        size, pos = read_varint(data, pos)
        if pos + 4 > len(data):
            raise ValueError("архив обрывается")
        crc = int.from_bytes(data[pos:pos + 4], "little")
        pos += 4
        if pos + 2 > len(data):
            raise ValueError("архив обрывается")
        method = data[pos]
        fid = data[pos + 1]
        pos += 2
        payload_size, pos = read_varint(data, pos)
        if pos + payload_size > len(data):
            raise ValueError("архив обрывается")
        return name, size, crc, method, fid, payload_size, pos

    @staticmethod
    def _target(root, name):
        part = PurePosixPath(name)
        if part.is_absolute() or not part.parts or ".." in part.parts:
            raise ValueError(f"недопустимый путь в архиве: {name}")
        if any("\\" in chunk or ":" in chunk for chunk in part.parts):
            raise ValueError(f"недопустимый путь в архиве: {name}")
        return root.joinpath(*part.parts)

    @staticmethod
    def _unpack_blob(payload):
        pos = 0
        index, pos = read_varint(payload, pos)
        pairs, pos = read_varint(payload, pos)

        count_table_len, pos = read_varint(payload, pos)
        if pos + count_table_len > len(payload):
            raise ValueError("архив обрывается")
        count_table = payload[pos:pos + count_table_len]
        pos += count_table_len

        count_len, pos = read_varint(payload, pos)
        if pos + count_len > len(payload):
            raise ValueError("архив обрывается")
        count_payload = payload[pos:pos + count_len]
        pos += count_len

        value_table_len, pos = read_varint(payload, pos)
        if pos + value_table_len > len(payload):
            raise ValueError("архив обрывается")
        value_table = payload[pos:pos + value_table_len]
        pos += value_table_len

        return Compressor().unpack(index, pairs, count_payload,
                                   unpack_lengths(count_table),
                                   payload[pos:], unpack_lengths(value_table))
