"""Look up exact Retold archive paths without modifying the game."""
from __future__ import annotations

import argparse
from collections.abc import Iterator
from pathlib import Path
from struct import unpack_from

import retold_sdf as sdf


def iter_paths(tree: bytes) -> Iterator[tuple[str, int]]:
    """Yield an asset path and its terminal record position."""
    pending = [(0, b"")]
    while pending:
        position, prefix = pending.pop()
        if position >= len(tree):
            raise ValueError("SDF path points outside the index.")
        token = tree[position]
        if 1 <= token <= 31:
            end = position + 1 + token
            pending.append((end, prefix + tree[position + 1:end]))
        elif 65 <= token <= 90:
            yield prefix.decode("utf-8"), position
        else:
            if not token or position + 5 > len(tree):
                raise ValueError("Invalid SDF path token.")
            sibling = unpack_from("<I", tree, position + 1)[0]
            if not position + 5 < sibling < len(tree):
                raise ValueError("Invalid SDF path branch.")
            pending.append((sibling, prefix))
            pending.append((position + 5, prefix))


def game_paths(data: Path) -> Iterator[tuple[str, int]]:
    _, tree, _ = sdf.decode_index((data / sdf.TOC).read_bytes())
    return iter_paths(tree)


def archive_record(tree: bytes, path: str, position: int) -> sdf.Asset:
    """Read a single Zstandard member in a nonlocalized A archive."""
    if position < 0 or position + 8 >= len(tree):
        raise ValueError(f"SDF record outside the index: {path}")
    flags = tree[position + 6]
    offset_width = (flags >> 2) & 7
    if tree[position] != ord("B") or tree[position + 5] != 0 or not flags & 32 or not offset_width:
        raise ValueError(f"Unsupported SDF record: {path}")
    size_width = (flags & 3) + 1
    cursor = position + 7
    expanded = int.from_bytes(tree[cursor:cursor + size_width], "little")
    cursor += size_width
    if tree[cursor] != 0x13:
        raise ValueError(f"Unsupported SDF compressor: {path}")
    packed_width = tree[cursor + 1]
    cursor += 2
    if not 1 <= packed_width <= 8 or cursor + packed_width + offset_width + 2 > len(tree):
        raise ValueError(f"Invalid SDF record bounds: {path}")
    size_field = cursor, packed_width
    packed = int.from_bytes(tree[cursor:cursor + packed_width], "little")
    cursor += packed_width
    offset_field = cursor, offset_width
    offset = int.from_bytes(tree[cursor:cursor + offset_width], "little")
    cursor += offset_width
    archive = int.from_bytes(tree[cursor:cursor + 2], "little")
    if not 0 < packed <= expanded or offset < 8 or not 0 <= archive < 1000:
        raise ValueError(f"Invalid SDF member extent: {path}")
    return sdf.Asset(path, f"sdf-A-{archive:04d}.sdfdata", offset, packed, expanded, size_field, offset_field)


def locate(data: Path, paths: set[str]) -> dict[str, sdf.Asset]:
    _, tree, _ = sdf.decode_index((data / sdf.TOC).read_bytes())
    result = {path: archive_record(tree, path, pos) for path, pos in iter_paths(tree) if path in paths}
    if paths - result.keys():
        missing = ", ".join(sorted(paths - result.keys()))
        raise ValueError(f"No exact SDF path matches: {missing}")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=sdf.GAME_DATA)
    parser.add_argument("contains")
    args = parser.parse_args()
    for path, _ in game_paths(args.data):
        if args.contains.casefold() in path.casefold():
            print(path)


if __name__ == "__main__":
    main()
