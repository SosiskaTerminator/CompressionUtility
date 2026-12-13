import argparse
import sys
import time
from pathlib import Path

import filters
from archive import Archive, SUFFIX

METHODS = {
    0: "без сжатия",
    1: "BWT+MTF+RLE+Хаффман",
    2: "каталог",
}


def setup():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def size(value):
    return f"{value:,}".replace(",", " ")


def default_dir(archive):
    path = Path(archive)
    if path.name.endswith(SUFFIX):
        name = path.name[:-len(SUFFIX)]
    else:
        name = path.stem
    return path.with_name(name + "_out")


def show_entries(entries, source, target=None):
    print(f"{'имя':<40}{'размер':>13}{'в архиве':>13}  метод / фильтр")
    for item in entries:
        print(f"{item['name'][:39]:<40}{size(item['size']):>13}"
              f"{size(item['packed']):>13}  {METHODS[item['method']]}"
              f" / {filters.name(item['filter'])}")
    if source:
        print(f"\nисходный размер: {size(source)} байт")
    if target:
        total = Path(target).stat().st_size
        ratio = source / total if total else 0.0
        print(f"размер архива:   {size(total)} байт ({ratio:.2f}x)")
        print(f"файл: {target}")


def cmd_pack(args):
    archive = Archive()
    started = time.perf_counter()
    try:
        archive.pack(args.paths, args.archive)
    except (ValueError, OSError) as error:
        print(f"ошибка: {error}", file=sys.stderr)
        return 1
    elapsed = time.perf_counter() - started
    source = sum(item["size"] for item in archive.stats)
    show_entries(archive.stats, source, args.archive)
    print(f"время: {elapsed:.1f} с")
    return 0


def cmd_unpack(args):
    target = Path(args.dir) if args.dir else default_dir(args.archive)
    try:
        files, total = Archive().unpack(args.archive, target)
    except (ValueError, OSError) as error:
        print(f"ошибка: {error}", file=sys.stderr)
        return 1
    print(f"распаковано файлов: {files}, {size(total)} байт")
    print(f"каталог: {target}")
    return 0


def cmd_list(args):
    try:
        entries = Archive().list(args.archive)
    except (ValueError, OSError) as error:
        print(f"ошибка: {error}", file=sys.stderr)
        return 1
    source = sum(item["size"] for item in entries)
    print(f"архив: {args.archive}")
    show_entries(entries, source)
    return 0


def cmd_compress(args):
    source = Path(args.input)
    if not source.exists():
        print(f"ошибка: нет такого файла: {source}", file=sys.stderr)
        return 1
    target = Path(args.output) if args.output else source.with_name(
        source.name + SUFFIX
    )
    archive = Archive()
    started = time.perf_counter()
    try:
        archive.pack([str(source)], target)
    except (ValueError, OSError) as error:
        print(f"ошибка: {error}", file=sys.stderr)
        return 1
    elapsed = time.perf_counter() - started
    print(f"сжатие: {source}")
    print(f"файлов: {len(archive.stats)}")
    for item in archive.stats:
        print(f"  метод: {METHODS[item['method']]}, "
              f"фильтр: {filters.name(item['filter'])}, "
              f"{size(item['size'])} -> {size(item['packed'])} байт")
    total = target.stat().st_size
    ratio = len(source.read_bytes()) / total if total else 0.0
    print(f"архив: {target} ({size(total)} байт, {ratio:.2f}x)")
    print(f"время: {elapsed:.1f} с")
    return 0


def cmd_decompress(args):
    return cmd_unpack(args)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Универсальный архиватор BWT -> MTF -> RLE -> Хаффман"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    pack = sub.add_parser("pack", help="упаковать файлы и каталоги")
    pack.add_argument("archive", help="имя архива")
    pack.add_argument("paths", nargs="+", help="файлы и каталоги")
    pack.set_defaults(func=cmd_pack)

    unpack = sub.add_parser("unpack", help="распаковать архив")
    unpack.add_argument("archive")
    unpack.add_argument("-d", "--dir", help="куда распаковать")
    unpack.set_defaults(func=cmd_unpack)

    listing = sub.add_parser("list", help="содержимое архива")
    listing.add_argument("archive")
    listing.set_defaults(func=cmd_list)

    compress = sub.add_parser("compress", help="сжать один файл")
    compress.add_argument("input")
    compress.add_argument("-o", "--output")
    compress.set_defaults(func=cmd_compress)

    decompress = sub.add_parser("decompress", help="распаковать архив")
    decompress.add_argument("archive")
    decompress.add_argument("-d", "--dir")
    decompress.set_defaults(func=cmd_decompress)

    return parser


def main(argv=None):
    setup()
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
