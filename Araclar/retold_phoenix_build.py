"""Add native Turkish glyphs to the Slug fonts embedded by Retold Phoenix."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from io import BytesIO
import json
import math
from pathlib import Path
from struct import pack, pack_into, unpack_from

from fontTools.pens.basePen import BasePen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.ttLib import TTFont
from shapely.geometry import LineString
from shapely.geometry.polygon import orient
from shapely.ops import polygonize, unary_union

import retold_font
import retold_index as index
import retold_phoenix as phoenix
import retold_sdf as sdf

TARGETS = tuple(list(phoenix.FONTS)[:4])
MARKER = b"guls\x20\x07\x00\x00"
GLYPH_SIZE = 128
Point = tuple[float, float]
Curve = tuple[Point, Point, Point]


class OutlinePen(BasePen):
    def __init__(self, glyphs):
        super().__init__(glyphs)
        self.contours = []
        self.current = []

    def _moveTo(self, point):
        self.current = []

    def _lineTo(self, point):
        previous = self._getCurrentPoint()
        if previous != point:
            self.current.append((previous, point, point))

    def _qCurveToOne(self, control, point):
        previous = self._getCurrentPoint()
        if not previous == control == point:
            self.current.append((previous, control, point))

    def _closePath(self):
        if self.current:
            end = self.current[-1][-1]
            start = self.current[0][0]
            if end != start:
                self.current.append((end, start, start))
            self.contours.append(self.current)
        self.current = []

    def _endPath(self):
        self._closePath()


def glyph_curves(tt: TTFont, letter: str) -> tuple[list[list[Curve]], float]:
    glyphs = tt.getGlyphSet()
    name = tt.getBestCmap()[ord(letter)]
    units = tt["head"].unitsPerEm
    pen = OutlinePen(glyphs)
    glyphs[name].draw(Cu2QuPen(pen, max_err=units / 2500.0, all_quadratic=True))
    contours = [[tuple((x / units, y / units) for x, y in curve) for curve in group]
                for group in pen.contours]
    if not contours:
        raise ValueError(f"Empty source outline for {letter}.")
    return contours, tt["hmtx"][name][0] / units


def flattened(contour: list[Curve]) -> list[Point]:
    points = [contour[0][0]]
    for first, control, last in contour:
        curvature = max(abs(first[d] - 2 * control[d] + last[d]) for d in (0, 1))
        steps = 1 if control == last else max(2, math.ceil(math.sqrt(curvature / 0.001)))
        for n in range(1, steps + 1):
            t = n / steps
            points.append(tuple((1-t)**2 * a + 2*t*(1-t) * q + t*t * z
                                for a, q, z in zip(first, control, last)))
    return points


def winding(points: list[Point], x: float, y: float) -> int:
    score = 0
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        if ay <= y < by or by <= y < ay:
            cross = (bx - ax) * (y - ay) / (by - ay) + ax
            if cross > x:
                score += 1 if by > ay else -1
    return score


def stroked(contours: list[list[Curve]]) -> list[list[Curve]]:
    rings = [flattened(curves) for curves in contours]
    faces = polygonize(unary_union([LineString(ring) for ring in rings]))
    filled = []
    for face in faces:
        point = face.representative_point()
        if sum(winding(ring, point.x, point.y) for ring in rings):
            filled.append(face)
    if not filled:
        raise ValueError("Source outline contains no filled area.")
    # The retail Slug outline tables expand visible faces by about 0.04 em.
    shape = unary_union(filled).buffer(0.04, quad_segs=5).simplify(0.00065, preserve_topology=True)
    polygons = [shape] if shape.geom_type == "Polygon" else list(shape.geoms)
    outlines = []
    for polygon in polygons:
        if polygon.is_empty:
            continue
        polygon = orient(polygon)
        for ring in [polygon.exterior, *polygon.interiors]:
            coordinates = list(ring.coords)
            outlines.append([(a, b, b) for a, b in zip(coordinates, coordinates[1:]) if a != b])
    return outlines


@dataclass(frozen=True)
class Texture:
    offset: int
    width: int
    height: int
    stride: int

    @property
    def end(self) -> int:
        return self.offset + self.width * self.height * self.stride


def texture(data: bytes, position: int, field: int, stride: int, magic: bytes) -> Texture:
    fourcc, width, height, compression, length, offset = unpack_from("<4s5I", data, position + field)
    if fourcc != magic or compression or length or width != 4096 or not height:
        raise ValueError("Unsupported compressed or nonstandard Slug texture.")
    result = Texture(position + offset, width, height, stride)
    if result.end > len(data):
        raise ValueError("Slug texture exceeds its descriptor.")
    return result


@dataclass(frozen=True)
class Bands:
    horizontal: tuple[tuple[tuple[int, int], ...], ...]
    vertical: tuple[tuple[tuple[int, int], ...], ...]

    def flattened(self):
        return self.horizontal + self.vertical


def read_bands(data: bytes, atlas: Texture, glyph: bytes) -> Bands:
    x, y, nx, ny = unpack_from("<4H", glyph, 16)
    if not nx and not ny:
        return Bands((), ())
    if not nx or not ny or x + nx + ny > atlas.width or y >= atlas.height:
        raise ValueError("Invalid Slug glyph band coordinates.")
    begin = x + atlas.width * y
    bands = []
    for i in range(nx + ny):
        count, relative = unpack_from("<HH", data, atlas.offset + (begin + i) * 4)
        start = begin + relative
        if count and (start + count > atlas.width * atlas.height or start % atlas.width + count > atlas.width):
            raise ValueError("Slug band curves pass the end of a texture row.")
        bands.append(tuple(unpack_from("<HH", data, atlas.offset + (start + j) * 4)
                           for j in range(count)))
    return Bands(tuple(bands[:ny]), tuple(bands[ny:]))


def curve_at(data: bytes | bytearray, atlas: Texture, point: tuple[int, int]) -> Curve:
    x, y = point
    if x + 1 >= atlas.width or y >= atlas.height:
        raise ValueError("Curve texels pass the end of a texture row.")
    position = atlas.offset + (x + y * atlas.width) * 8
    a, b, c, d, e, f = unpack_from("<6e", data, position)
    return (a, b), (c, d), (e, f)


def union_bands(bands):
    combined = Counter()
    for band in bands:
        combined |= Counter(band)
    return combined


def merge_bands(bands: Bands, group_size: int, curves: dict) -> Bands:
    directions = []
    for axis, source in enumerate((bands.horizontal, bands.vertical)):
        size = len(source) if group_size == 0 else math.gcd(len(source), group_size)
        if size <= 1:
            directions.append(source)
            continue
        merged = []
        for first in range(0, len(source), size):
            union = union_bands(source[first:first + size])
            merged.append(tuple(sorted(union.elements(),
                                       key=lambda p: max(v[axis] for v in curves[p]), reverse=True)))
        directions.append(tuple(merged))
    return Bands(*directions)


def band_block(bands: Bands) -> bytes:
    rows = bands.flattened()
    if not rows:
        return b""
    offsets = {}
    result = bytearray(len(rows) * 4)
    for i, row in enumerate(rows):
        if row not in offsets:
            offsets[row] = len(result) // 4
            result.extend(b"".join(pack("<HH", *point) for point in row))
        pack_into("<HH", result, i * 4, len(row), offsets[row])
    return bytes(result)


def assign_rows(blocks: dict[Bands, bytes], width: int):
    rows = []
    positions = {}
    for bands, raw in sorted(blocks.items(), key=lambda pair: -len(pair[1])):
        count = len(raw) // 4
        if count > width:
            raise ValueError("A Slug band's curves cannot fit on a texture row.")
        for y, row in enumerate(rows):
            if len(row) + len(raw) <= width * 4:
                positions[bands] = (len(row) // 4, y)
                row.extend(raw)
                break
        else:
            positions[bands] = (0, len(rows))
            rows.append(bytearray(raw))
    return positions, rows


def pack_bands(groups: list[Bands], curves: dict, width: int, height: int, merge_factor: int):
    # Compact both band axes while retaining the original curve references.
    variants = {group: merge_bands(group, merge_factor, curves) for group in groups if group.horizontal}
    for factor in (1, 2, 4, 8, 32):
        if factor > 1:
            changes = []
            for original, current in variants.items():
                merged = merge_bands(original, factor, curves)
                saving = len(band_block(current)) - len(band_block(merged))
                if saving > 0:
                    changes.append((saving, original, merged))
            changes.sort(key=lambda change: change[0], reverse=True)
        else:
            changes = []
        for n in range(len(changes) + 1):
            if n:
                _, original, merged = changes[n - 1]
                variants[original] = merged
            blocks = {group: band_block(group) for group in variants.values()}
            positions, rows = assign_rows(blocks, width)
            if len(rows) <= height:
                raw = b"".join(bytes(row).ljust(width * 4, b"\0") for row in rows)
                return variants, positions, raw.ljust(width * height * 4, b"\0")
    raise ValueError("Unable to free one row in the Slug band texture.")


def encode_curves(data: bytearray, atlas: Texture, start: int, contours: list[list[Curve]], coordinates: dict):
    glyph_locations = []
    for contour in contours:
        if len(contour) + 1 > atlas.width:
            raise ValueError("A glyph contour is longer than a curve texture row.")
        if start % atlas.width + len(contour) + 1 > atlas.width:
            start += atlas.width - start % atlas.width
        if start + len(contour) + 1 > atlas.width * atlas.height:
            raise ValueError("Insufficient unused curve texels for Turkish glyphs.")
        for a, b, _ in contour:
            pack_into("<4e", data, atlas.offset + start * 8, *a, *b)
            position = (start % atlas.width, start // atlas.width)
            glyph_locations.append(position)
            start += 1
        pack_into("<4e", data, atlas.offset + start * 8, *contour[-1][-1], 0.0, 0.0)
        start += 1
    for location in glyph_locations:
        coordinates[location] = curve_at(data, atlas, location)
    if not glyph_locations:
        raise ValueError("Glyph had no curve locations.")
    result = []
    for axis in (0, 1):
        visible = [location for location in glyph_locations
                   if len({point[1-axis] for point in coordinates[location]}) > 1]
        result.append(tuple(sorted(visible, key=lambda p: max(v[axis] for v in coordinates[p]), reverse=True)))
    all_points = [point for location in glyph_locations for point in coordinates[location]]
    bounds = tuple(fn(point[axis] for point in all_points) for fn in (min, max) for axis in (0, 1))
    return start, bounds, Bands((result[0],), (result[1],))


def set_band_fields(glyph: bytes, bands: Bands, position: tuple[int, int]) -> bytes:
    if not bands.horizontal:
        return glyph
    result = bytearray(glyph)
    xmin, ymin, xmax, ymax = unpack_from("<4f", glyph, 0)
    pack_into("<4H2f", result, 16, *position, len(bands.vertical), len(bands.horizontal),
              len(bands.vertical) / (xmax-xmin), len(bands.horizontal) / (ymax-ymin))
    return bytes(result)


def make_glyph(bounds, advance):
    result = bytearray(GLYPH_SIZE)
    pack_into("<4f", result, 0, *bounds)
    pack_into("<f", result, 72, advance)
    pack_into("<f", result, 80, bounds[3])
    return bytes(result)


def slug_patch(data: bytes, offset: int, source_font: TTFont, merge_factor: int) -> bytes:
    header = offset + 0x50
    _, _, count_pages, page_index, glyph_index, old_count, normal, outline = unpack_from("<8I", data, header)
    if normal + old_count * GLYPH_SIZE != outline:
        raise ValueError("Expected contiguous normal and outlined glyph records.")
    curve_atlas = texture(data, offset, 0x20, 8, b"4FLH")
    band_atlas = texture(data, offset, 0x38, 4, b"2U61")
    if curve_atlas.end != band_atlas.offset:
        raise ValueError("Unexpected gap between Slug textures.")
    stride = len(phoenix.TURKISH) * GLYPH_SIZE
    shift = 2 * stride
    old_end = header + outline + old_count * GLYPH_SIZE
    freed = band_atlas.width * band_atlas.stride
    if old_end > curve_atlas.offset or shift >= freed:
        raise ValueError("The Slug font tables cannot be extended in one texture row.")

    originals = []
    for first in (normal, outline):
        originals.append([data[header+first+i*GLYPH_SIZE:header+first+(i+1)*GLYPH_SIZE]
                          for i in range(old_count)])
    old_groups = [[read_bands(data, band_atlas, g) for g in table] for table in originals]
    old_locations = {p for table in old_groups for bands in table for band in bands.flattened() for p in band}
    coordinates = {position: curve_at(data, curve_atlas, position) for position in old_locations}
    texture_bytes = bytearray(data[curve_atlas.offset:curve_atlas.end])
    used = len(texture_bytes.rstrip(b"\0"))
    live = max((y*curve_atlas.width+x+2 for x, y in old_locations), default=0)
    next_curve = max((used + 7) // 8, live)
    outlines = []
    for letter in phoenix.TURKISH:
        normal_shape, advance = glyph_curves(source_font, letter)
        outlines.append(((normal_shape, stroked(normal_shape)), advance))

    # An expanded curve texture can use space reclaimed from the band texture.
    # Retain the original descriptor extent and all existing curve coordinates.
    curve_end = next_curve
    for versions, _ in outlines:
        for contours in versions:
            for contour in contours:
                count = len(contour) + 1
                if curve_end % curve_atlas.width + count > curve_atlas.width:
                    curve_end += curve_atlas.width - curve_end % curve_atlas.width
                curve_end += count
    curve_height = max(curve_atlas.height, (curve_end + curve_atlas.width - 1) // curve_atlas.width)
    growth = (curve_height - curve_atlas.height) * curve_atlas.width * curve_atlas.stride
    extra_band_rows, remainder = divmod(growth, freed)
    band_height = band_atlas.height - 1 - extra_band_rows
    if remainder or band_height <= 0:
        raise ValueError("The Slug curve atlas cannot grow within the descriptor.")
    texture_bytes.extend(b"\0" * growth)
    working = Texture(0, curve_atlas.width, curve_height, curve_atlas.stride)
    new_groups = [[], []]
    new_records = [[], []]
    for versions, advance in outlines:
        for version, contours in enumerate(versions):
            next_curve, bounds, bands = encode_curves(texture_bytes, working, next_curve, contours, coordinates)
            new_records[version].append(make_glyph(bounds, advance))
            new_groups[version].append(bands)
    groups = [*old_groups[0], *old_groups[1], *new_groups[0], *new_groups[1]]
    variants, positions, new_band = pack_bands(groups, coordinates, band_atlas.width, band_height, merge_factor)

    mutable = bytearray(data)
    pack_into("<I", mutable, header+20, old_count + len(phoenix.TURKISH))
    pack_into("<I", mutable, header+28, outline+stride)
    for field in range(8, 28):
        value, = unpack_from("<I", data, header + field * 4)
        if old_end <= header + value < curve_atlas.offset:
            pack_into("<I", mutable, header + field * 4, value + shift)
    for i, letter in enumerate(phoenix.TURKISH):
        page, = unpack_from("<h", data, header + page_index + 2 * (ord(letter) >> 8))
        if page < 0 or ord(letter) >> 8 >= count_pages:
            raise ValueError("The font lacks the existing Latin Extended-A page.")
        address = header + glyph_index + 4 * (256 * page + (ord(letter) & 255))
        if unpack_from("<I", data, address)[0] != 0:
            raise ValueError(f"Refusing to replace an existing glyph for {letter}.")
        pack_into("<I", mutable, address, old_count + i)

    for version, first in enumerate((normal, outline + stride)):
        combined = []
        for g, group in zip(originals[version]+new_records[version], old_groups[version]+new_groups[version]):
            actual = variants.get(group, group)
            if group.horizontal:
                g = set_band_fields(g, actual, positions[actual])
            combined.append(g)
        start = header + first
        mutable[start:start+len(combined)*GLYPH_SIZE] = b"".join(combined)

    mutable[old_end+shift:curve_atlas.offset+shift] = data[old_end:curve_atlas.offset]
    new_band_start = band_atlas.offset + shift + growth
    mutable[curve_atlas.offset+shift:new_band_start] = texture_bytes
    mutable[new_band_start:band_atlas.end] = new_band.ljust(band_atlas.end-new_band_start, b"\0")
    pack_into("<I", mutable, offset+0x28, curve_height)
    pack_into("<I", mutable, offset+0x34, curve_atlas.offset+shift-offset)
    pack_into("<I", mutable, offset+0x4c, new_band_start-offset)
    pack_into("<I", mutable, offset+0x40, band_height)
    if len(mutable) != len(data):
        raise ValueError("Slug descriptor length changed.")

    new_band_atlas = Texture(new_band_start, band_atlas.width, band_height, band_atlas.stride)
    new_curve_atlas = Texture(curve_atlas.offset+shift, curve_atlas.width, curve_height, curve_atlas.stride)
    for version, first in enumerate((normal, outline+stride)):
        for i, expected in enumerate(old_groups[version]+new_groups[version]):
            start = header + first + i * GLYPH_SIZE
            stored = bytes(mutable[start:start+GLYPH_SIZE])
            actual = read_bands(mutable, new_band_atlas, stored)
            for old, new in ((expected.horizontal, actual.horizontal), (expected.vertical, actual.vertical)):
                if union_bands(old) != union_bands(new):
                    raise ValueError("An existing or new contour changed during band packing.")
                for band in new:
                    for point in band:
                        if curve_at(mutable, new_curve_atlas, point) != coordinates[point]:
                            raise ValueError("A packed curve differs from its source geometry.")
    return bytes(mutable)


def descriptor_patch(data: bytes, source: TTFont, merge_factor: int = 4) -> bytes:
    original = phoenix.slug_maps(data)
    offsets = phoenix.marker_offsets(data, MARKER)
    if len(offsets) != 2:
        raise ValueError("Expected two embedded Slug objects.")
    data_out = data
    for offset in offsets:
        data_out = slug_patch(data_out, offset, source, merge_factor)
    for before, after in zip(original, phoenix.slug_maps(data_out), strict=True):
        if after.glyph_count != before.glyph_count + len(phoenix.TURKISH):
            raise ValueError("Turkish glyph rows were not added.")
        for code in range(len(before.pages) * 256):
            c = chr(code)
            if c in phoenix.TURKISH:
                continue
            if before.glyph(c) != after.glyph(c):
                raise ValueError(f"An original character changed: U+{code:04X}.")
        native_ids = [after.glyph(c) for c in phoenix.TURKISH]
        if native_ids != list(range(before.glyph_count, after.glyph_count)):
            raise ValueError("The native Turkish character map was not retained.")
    return data_out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=sdf.GAME_DATA)
    parser.add_argument("output", type=Path)
    parser.add_argument("--merge-factor", type=int, choices=(0, 2, 4, 8), default=4)
    args = parser.parse_args()
    targets = {name: phoenix.ASSETS + phoenix.FONTS[name] + ".pnxgamedata" for name in TARGETS}
    path_chelsea = "steambot/baked/ui/fonts/chelseamarket-regular-cleaned.ttf"
    path_atkinson = "steambot/baked/ui/fonts/atkinsonhyperlegiblenext-regular.otf"
    catalog = index.locate(args.data, set(targets.values()) | {path_chelsea, path_atkinson})
    chelsea = retold_font.add_glyphs(phoenix.read(args.data, catalog[path_chelsea]), True)
    atkinson = phoenix.read(args.data, catalog[path_atkinson])
    result = {}
    args.output.mkdir(parents=True, exist_ok=True)
    for label, path in targets.items():
        asset = catalog[path]
        original = phoenix.read(args.data, asset)
        source = chelsea if label.startswith("Chelsea") else atkinson
        with TTFont(BytesIO(source)) as font:
            updated = descriptor_patch(original, font, args.merge_factor)
        (args.output/Path(path).name).write_bytes(updated)
        result[label] = {"asset": asset.__dict__, "size_preserved": len(original) == len(updated),
                         "letters": phoenix.TURKISH, "copies": 2}
        print(f"{label}: native glyphs and curves verified.", flush=True)
    (args.output/"font-build.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n",
                                                encoding="utf-8")


if __name__ == "__main__":
    main()
