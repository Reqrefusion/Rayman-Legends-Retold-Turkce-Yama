"""Pack prepared Phoenix glyph resources without moving any SDF asset."""
from __future__ import annotations

import argparse
from collections import defaultdict
from compression import zstd
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
from struct import pack_into, unpack_from
from zipfile import ZIP_DEFLATED, ZipFile
import zlib

import retold_bounded as bounded
import retold_index as index
import retold_phoenix as phoenix
import retold_sdf as sdf

CHARSETS = {
    "Chelsea Market character set": "1872d49c-58ad-41d0-b198-69b65a95165e",
    "Atkinson character set": "32968138-aa68-40da-91b2-af2b98fcda8f",
    "Shared fallback character set": "f1c74f7e-428f-4751-9a47-eeeab392131e",
}


def uleb128(value: int) -> bytes:
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


def charset_parts(raw: bytes) -> tuple[dict, bytes, bytes, int]:
    if raw[:12] != b"SDPX\x01\0\0\0\x01\0\0\0":
        raise ValueError("Unsupported Phoenix character-set envelope.")
    text_size, binary_size = unpack_from("<II", raw, 12)
    if 20 + text_size + binary_size != len(raw):
        raise ValueError("Phoenix character-set fields do not cover the asset.")
    data = json.loads(raw[20:20+text_size].rstrip(b"\0"))
    obj = data["Object"]
    binary = raw[20+text_size:]
    if obj["Class"] != "FontCharacterSetAsset" or not binary.startswith(b"PHXCS"):
        raise ValueError("Wrong Phoenix character-set asset.")
    embedded = obj["ExtraEmbeddedCharacters"].encode("utf-8")
    encoded = uleb128(len(embedded)) + b"\x03" + embedded
    if not binary.endswith(encoded):
        raise ValueError("Serialized and editorial character sets differ.")
    return data, binary[:-len(encoded)], embedded, text_size


def patch_charset(raw: bytes) -> bytes:
    data, prefix, embedded, text_size = charset_parts(raw)
    letters = "".join(letter for letter in phoenix.TURKISH if letter not in embedded.decode("utf-8"))
    extra = embedded + letters.encode("utf-8")
    data["Object"]["ExtraEmbeddedCharacters"] = extra.decode("utf-8")
    binary = prefix + uleb128(len(extra)) + b"\x03" + extra
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    budget = len(raw) - 20 - len(binary)
    if len(text) + 1 > budget:
        raise ValueError("The extended Phoenix character set does not fit.")
    padded = text.ljust(budget-1, b" ") + b"\0"
    header = bytearray(raw[:20])
    pack_into("<II", header, 12, len(padded), len(binary))
    result = bytes(header) + padded + binary
    new_data, new_prefix, new_chars, new_text_size = charset_parts(result)
    if len(result) != len(raw) or new_prefix != prefix or new_data != data or new_chars != extra:
        raise ValueError("Extended character set failed round-trip validation.")
    return result


@dataclass(frozen=True)
class Member:
    name: str
    asset: sdf.Asset
    frames: tuple[sdf.Frame, ...]
    raw: bytes
    packed: tuple[bytes, ...]
    page_field: int | None
    profile: str


def frame_table(tree: bytes, asset: sdf.Asset, frames: tuple[sdf.Frame, ...]) -> int | None:
    if len(frames) == 1:
        return None
    position, width = asset.offset_field
    start = position + width + 2
    expected = b"".join(len(frame.stored).to_bytes(2, "little") for frame in frames)
    if tree[start:start+len(expected)] != expected:
        raise ValueError(f"The stock page directory differs for {asset.name}.")
    return start


def compress(raw: bytes, frames: tuple[sdf.Frame, ...]) -> tuple[bytes, ...]:
    result = []
    cursor = 0
    for frame in frames:
        end = cursor + len(frame.payload)
        page = raw[cursor:end]
        cursor = end
        if page == frame.payload:
            result.append(frame.stored)
            continue
        levels = (12, 15, 17, 19, 21, 22) if len(frames) <= 3 else (19, 22)
        options = [zstd.compress(page, level=level) for level in levels]
        acceptable = [value for value in options if value[4] == frame.stored[4] and 0 < len(value) <= 65535]
        if not acceptable:
            raise ValueError("No compatible Zstandard frame was generated.")
        chosen = min(acceptable, key=len)
        if zstd.decompress(chosen) != page:
            raise ValueError("Compressed page does not decode to the prepared glyph data.")
        result.append(chosen)
    if cursor != len(raw):
        raise ValueError("Prepared payload changed the number of pages.")
    return tuple(result)


def verify_glyphs(before: bytes, after: bytes) -> None:
    original = phoenix.slug_maps(before)
    candidate = phoenix.slug_maps(after)
    if len(original) != 2 or len(candidate) != 2:
        raise ValueError("Expected two copies of the baked font.")
    for base, changed in zip(original, candidate):
        added = [changed.glyph(c) for c in phoenix.TURKISH]
        expected = list(range(base.glyph_count, base.glyph_count + len(phoenix.TURKISH)))
        if changed.glyph_count != expected[-1]+1 or added != expected:
            raise ValueError("The native glyph indices were not preserved in the package.")
        for point in range(len(base.pages) * 256):
            c = chr(point)
            if c not in phoenix.TURKISH and base.glyph(c) != changed.glyph(c):
                raise ValueError(f"Packaging changed an original font mapping: U+{point:04X}.")


def load_members(data: Path, tree: bytes, prepared: Path, compact: Path, charsets: Path) -> list[Member]:
    targets = {label: phoenix.ASSETS + guid + ".pnxgamedata"
               for label, guid in (dict(list(phoenix.FONTS.items())[:4]) | CHARSETS).items()}
    assets = index.locate(data, set(targets.values()))
    result = []
    for label, path in targets.items():
        asset = assets[path]
        pages = tuple(sdf.frames(sdf.read_range(data, asset), asset.expanded))
        original = b"".join(page.payload for page in pages)
        position = frame_table(tree, asset, pages)
        if label in CHARSETS:
            payload = patch_charset(original)
            optimized = charsets / Path(path).name
            options = [("charset", payload)]
            if optimized.is_file():
                original_obj, original_prefix, original_glyphs, _ = charset_parts(original)
                updated = optimized.read_bytes()
                new_obj, new_prefix, new_glyphs, _ = charset_parts(updated)
                original_obj["Object"].pop("ExtraEmbeddedCharacters")
                new_obj["Object"].pop("ExtraEmbeddedCharacters")
                expected = set(original_glyphs.decode("utf-8")) | set(phoenix.TURKISH)
                if original_obj != new_obj or original_prefix != new_prefix or set(new_glyphs.decode("utf-8")) != expected:
                    raise ValueError("Optimized charset changed unrelated serialized data.")
                options.insert(0, ("charset", updated))
        else:
            options = [(folder.name, (folder / Path(path).name).read_bytes())
                       for folder in (prepared, compact) if (folder / Path(path).name).is_file()]
        for profile, candidate in options:
            if len(candidate) != asset.expanded:
                raise ValueError(f"The expanded size of {label} changed.")
            if label not in CHARSETS:
                verify_glyphs(original, candidate)
            encoded = compress(candidate, pages)
            if sum(map(len, encoded)) <= asset.packed:
                result.append(Member(label, asset, pages, candidate, encoded, position, profile))
                print(f"{label}: {sum(map(len, encoded))} / {asset.packed} compressed bytes ({profile}).",
                      flush=True)
                break
        else:
            raise ValueError(f"The rebuilt resource cannot fit the original SDF extent: {label}.")
    return result


def pack_index(original_header: bytes, tree: bytes, original_footer: bytes) -> bytes:
    compressed = zlib.compress(tree, level=9)
    header = bytearray(original_header)
    pack_into("<I", header, 12, len(compressed))
    return bytes(header) + compressed + original_footer


def apply(data: Path, output: Path, prepared: Path, compact: Path, charsets: Path) -> dict:
    header, tree, footer = sdf.decode_index((data/sdf.TOC).read_bytes())
    members = load_members(data, tree, prepared, compact, charsets)
    revised = bytearray(tree)
    changed = defaultdict(list)
    allowed = []
    for member in members:
        asset = member.asset
        total = sum(map(len, member.packed))
        if member.page_field is not None:
            fresh = b"".join(len(frame).to_bytes(2, "little") for frame in member.packed)
            position = member.page_field
            revised[position:position+len(fresh)] = fresh
            allowed.append((position, position+len(fresh)))
        position, width = asset.size_field
        revised[position:position+width] = total.to_bytes(width, "little")
        allowed.append((position, position+width))
        changed[asset.archive].append(member)

    if len(revised) != len(tree):
        raise ValueError("The directory tree layout changed.")
    cursor = 0
    for start, end in sorted(allowed):
        if start < cursor or revised[cursor:start] != tree[cursor:start]:
            raise ValueError("Unrelated SDF index bytes changed.")
        cursor = end
    if revised[cursor:] != tree[cursor:]:
        raise ValueError("Unrelated bytes at the end of the directory tree changed.")

    sdf.ensure_new_folder(data, output)
    for archive, entries in changed.items():
        shutil.copy2(data/archive, output/archive)
        for member in entries:
            bounded.put(output, member.asset, b"".join(member.packed))
    (output/sdf.TOC).write_bytes(pack_index(header, bytes(revised), footer))

    _, reread_tree, reread_footer = sdf.decode_index((output/sdf.TOC).read_bytes())
    if reread_tree != revised or reread_footer != footer:
        raise ValueError("Rebuilt SDF index failed round-trip validation.")
    reread = index.locate(output, {member.asset.name for member in members})
    report = {}
    for name, entries in changed.items():
        length = (data/name).stat().st_size
        if (output/name).stat().st_size != length:
            raise ValueError(f"Archive size changed: {name}")
        with (data/name).open("rb") as old, (output/name).open("rb") as new:
            cursor = 0
            for member in sorted(entries, key=lambda item: item.asset.offset):
                entry = reread[member.asset.name]
                sizes = tuple(map(len, member.packed))
                if entry.offset != member.asset.offset or entry.archive != name or entry.packed != sum(sizes):
                    raise ValueError("A rebuilt asset moved or has an incorrect length.")
                frames = tuple(sdf.frames(sdf.read_range(output, entry), entry.expanded))
                position = frame_table(reread_tree, entry, frames)
                if position != member.page_field or sizes != tuple(len(frame.stored) for frame in frames):
                    raise ValueError("Runtime page directory and rebuilt frames differ.")
                raw = b"".join(frame.payload for frame in frames)
                if raw != member.raw:
                    raise ValueError("Archived font differs from the verified prepared resource.")
                if member.name in CHARSETS:
                    _, _, chars, _ = charset_parts(raw)
                    if not all(letter in chars.decode("utf-8") for letter in phoenix.TURKISH):
                        raise ValueError("A Turkish character was omitted from the charset.")
                else:
                    verify_glyphs(phoenix.read(data, member.asset), raw)
                sdf.compare_span(old, new, entry.offset-cursor)
                cursor = entry.offset+entry.packed
                old.seek(cursor)
                new.seek(cursor)
                report[member.name] = {"name": entry.name, "archive": name, "offset": entry.offset,
                                       "expanded": entry.expanded, "packed": entry.packed,
                                       "page_count": len(frames), "profile": member.profile}
            sdf.compare_span(old, new, length-cursor)
    files = {name: {"base_sha256": sdf.sha256(data/name), "patched_sha256": sdf.sha256(output/name),
                    "size": (output/name).stat().st_size} for name in (*changed, sdf.TOC)}
    details = {"fonts_and_character_sets": report, "files": files, "turkish": phoenix.TURKISH,
               "game_runtime_test": "pending", "asset_positions_unchanged": True,
               "original_glyph_indices_preserved": True, "stock_copy_verified": True}
    (output/"retold-phoenix-audit.json").write_text(json.dumps(details, ensure_ascii=False, indent=2)+"\n",
                                                    encoding="utf-8")
    return details


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=sdf.GAME_DATA)
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--compact", type=Path, required=True)
    parser.add_argument("--charsets", type=Path, required=True)
    parser.add_argument("output", type=Path)
    parser.add_argument("--zip", type=Path)
    args = parser.parse_args()
    details = apply(args.data, args.output, args.prepared, args.compact, args.charsets)
    if args.zip:
        with ZipFile(args.zip, "x", compression=ZIP_DEFLATED, compresslevel=2) as archive:
            for path in (*details["files"], "retold-phoenix-audit.json"):
                archive.write(args.output/path, path)
            archive.writestr("OKU.txt", (
                "Rayman Legends Retold — Türkçe karakter arşivi\n\n"
                "Bu paket mevcut Türkçe çevirinin yanında kullanılan Phoenix yazı tipi "
                "arşivlerini içerir. Oyun metin dili Français olarak kalır.\n"
                "Kapsam ana menü, açılış uyarısı ve aynı yazı tiplerini kullanan ekranlardır.\n"
                "Arşiv sayfaları, altı Türkçe harfin çizimleri ve dosya özetleri "
                "oyun kapalıyken denetlendi. Oyun içi test henüz yapılmadı.\n\n"
                "retold-phoenix-audit.json ilgili Steam sürümünün özgün ve yamalı dosya özetlerini içerir.\n"
            ))
        with ZipFile(args.zip) as archive:
            if archive.testzip():
                raise ValueError("The output ZIP failed verification.")
    print("The archived Phoenix fonts, character sets and SDF page directory passed rereading.")


if __name__ == "__main__":
    main()
