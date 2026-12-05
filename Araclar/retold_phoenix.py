"""Audit the baked Phoenix font tables used by Retold's modern interface."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import re
from pathlib import Path
from struct import unpack_from

import retold_index as index
import retold_sdf as sdf
import retold_slot as slot

ASSETS = "steambot/baked/phoenix/assets/"
TURKISH = "ĞğİıŞş"
CONTROLS = "Aa?ÇçÖöÜüéŁ"
FONTS = {
    "Chelsea Market": "617abc93-8da4-4efd-80c0-d9b0291a9147",
    "Atkinson Hyperlegible Next": "392aa06a-b24b-491a-b5ad-ff23ec371fca",
    "Chelsea Market Latin fallback": "81c81820-5b9d-4380-9d98-27feb26dbcd2",
    "Atkinson Hyperlegible Next all-characters fallback": "90e4ce2d-d960-4c36-88c0-7b8e078ddf42",
    "Chelsea Market fallback group": "885ff29b-b84a-4742-9c07-a62d1d950833",
    "Atkinson Hyperlegible Next fallback group": "54e4ba48-b613-4494-a383-caf3a65c585f",
}
SCENES = {
    "main menu": "90f428f8-586d-4932-995a-047379f4ac9b",
    "startup warning": "a2b928e1-494a-498d-8bcc-05e7bcd2ca21",
}


@dataclass(frozen=True)
class SlugMap:
    data: bytes
    header: int
    page_index: int
    glyph_index: int
    pages: tuple[int, ...]
    glyph_count: int

    def glyph(self, letter: str) -> int:
        code = ord(letter)
        logical_page = code >> 8
        if logical_page >= len(self.pages):
            return 0
        physical_page = self.pages[logical_page]
        if physical_page < 0:
            return 0
        offset = self.glyph_index + 4 * (256 * physical_page + (code & 255))
        number, = unpack_from("<I", self.data, offset)
        if number >= self.glyph_count:
            raise ValueError("Slug glyph index exceeds the glyph table.")
        return number


def marker_offsets(data: bytes, magic: bytes) -> list[int]:
    offsets = []
    cursor = 0
    while (position := data.find(magic, cursor)) != -1:
        offsets.append(position)
        cursor = position + len(magic)
    return offsets


def slug_maps(data: bytes) -> list[SlugMap]:
    """Read the two 7.20 Slug font objects embedded in an SDPX descriptor."""
    maps = []
    for offset in marker_offsets(data, b"guls\x20\x07\x00\x00"):
        header = offset + 0x50
        keys, key_offset, count, pages, glyphs, total = unpack_from("<6I", data, header)
        if not 1 <= keys <= 32 or key_offset != 112 or not 1 <= count <= 0x1100 or not total:
            raise ValueError("Unexpected Slug 7.20 font header.")
        page_index = header + pages
        glyph_index = header + glyphs
        if not offset < page_index < glyph_index < len(data) or page_index + count * 2 > glyph_index:
            raise ValueError("Slug page table exceeds the file.")
        page_list = unpack_from(f"<{count}h", data, page_index)
        if max(page_list) < 0 or glyph_index + (max(page_list) + 1) * 1024 > len(data):
            raise ValueError("Slug glyph table exceeds the file.")
        maps.append(SlugMap(data, header, page_index, glyph_index, page_list, total))
    return maps


def grouped_font_maps(data: bytes) -> list[set[int]]:
    maps = []
    for offset in marker_offsets(data, b"GFOF\x06\x0d\x00\x00"):
        count, = unpack_from("<I", data, offset + 0x24)
        start = offset + 0x44
        if not 1 <= count <= 0x10000 or start + count * 36 > len(data):
            raise ValueError("Unexpected Phoenix grouped-font record.")
        points = {unpack_from("<I", data, start + number * 36)[0] for number in range(count)}
        if not {ord(char) for char in "Aa?"} <= points:
            raise ValueError("Grouped font is missing its ASCII controls.")
        maps.append(points)
    return maps


def read(data: Path, asset: sdf.Asset) -> bytes:
    return b"".join(frame.payload for frame in sdf.frames(sdf.read_range(data, asset), asset.expanded))


def audit(data: Path) -> dict:
    font_paths = {label: ASSETS + guid + ".pnxgamedata" for label, guid in FONTS.items()}
    scene_paths = {label: ASSETS + guid + ".pnxscenedep" for label, guid in SCENES.items()}
    assets = index.locate(data, set(font_paths.values()) | set(scene_paths.values()))
    result = {}
    for label, path in font_paths.items():
        resource = assets[path]
        raw = read(data, resource)
        slugs = slug_maps(raw)
        if slugs:
            tables = [{char: font.glyph(char) for char in TURKISH + CONTROLS} for font in slugs]
        else:
            tables = [{char: int(ord(char) in points) for char in TURKISH + CONTROLS}
                      for points in grouped_font_maps(raw)]
        if len(tables) != 2 or tables[0] != tables[1] or not all(tables[0][c] for c in "Aa?Çé"):
            raise ValueError(f"Unrecognized or inconsistent font descriptor: {label}")
        result[label] = {
            "archive": resource.archive,
            "path": path,
            "offset": resource.offset,
            "format": "Slug 7.20" if slugs else "Phoenix grouped font",
            "copies": len(tables),
            "missing_turkish": "".join(c for c in TURKISH if not tables[0][c]),
            "character_map": tables[0],
        }
    scenes = {}
    for label, path in scene_paths.items():
        deps = read(data, assets[path]).lower()
        linked = [font for font, font_path in font_paths.items() if font_path.encode() in deps]
        scenes[label] = linked
    _, _, packs, _ = slot.get_host(data, "french")
    menu = sdf.texts("menus.locpack", packs["menus.locpack"])
    active_samples = {label: sum(text.rstrip(" ") == label for text in menu.values())
                      for label in ("Çıkış", "Kayıt Yuvası")}
    return {"fonts": result, "scene_dependencies": scenes, "installed_sample_counts": active_samples}


def audit_all_descriptors(data: Path) -> dict:
    _, tree, _ = sdf.decode_index((data / sdf.TOC).read_bytes())
    assets = {path: position for path, position in index.iter_paths(tree)
              if path.startswith(ASSETS) and path.endswith((".pnxasset", ".pnxgamedata"))}
    metadata = re.compile(rb"\bmyType FontDescriptor\s+myName ([^\r\n]+)")
    counts = {"slug": 0, "grouped": 0}
    matches = []
    for path, position in assets.items():
        if not path.endswith(".pnxasset"):
            continue
        entry = index.archive_record(tree, path, position)
        name = metadata.search(read(data, entry))
        if not name:
            continue
        descriptor = path.removesuffix(".pnxasset") + ".pnxgamedata"
        raw = read(data, index.archive_record(tree, descriptor, assets[descriptor]))
        fonts = slug_maps(raw)
        if fonts:
            counts["slug"] += 1
            letters = "".join(c for c in TURKISH if any(font.glyph(c) for font in fonts))
        else:
            groups = grouped_font_maps(raw)
            if not groups:
                raise ValueError(f"Unrecognized Phoenix font descriptor: {descriptor}")
            counts["grouped"] += 1
            letters = "".join(c for c in TURKISH if any(ord(c) in group for group in groups))
        if letters:
            matches.append({"font": name[1].decode("utf-8"), "characters": letters})
    return {"formats": counts, "descriptors_with_missing_letters_present": matches}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=sdf.GAME_DATA)
    cli.add_argument("--report", type=Path)
    cli.add_argument("--all-descriptors", action="store_true")
    args = cli.parse_args()
    result = audit(args.data)
    if args.all_descriptors:
        result["all_baked_font_descriptors"] = audit_all_descriptors(args.data)
    report = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.write_text(report, encoding="utf-8")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
