"""Prepare fixed-page Retold bitmap font repairs without moving archive entries."""
from __future__ import annotations

from compression import zstd
from dataclasses import dataclass
from pathlib import Path
import re
from struct import unpack_from
import zlib

import retold_sdf as sdf
from retold_font import fit_font_page
import retold_bitmap_font


@dataclass(frozen=True)
class InnerFile:
    package: bytes
    offset: int
    allocated: int
    name: str
    compressed: bool


BITMAP_MEMBERS = (
    (b"bundle_snowdrop.ipkB", "font02.tfn.ckd", False),
    (b"fulllogic_snowdrop.ipkB", "font02.tfn.ckd", True),
    (b"_snowdrop.ipkB", "font02_0.tga.ckd", True),
)
FONT_DIR = b"cache/itf_cooked/snowdrop/enginedata/misc/fonts/"



def asset_for(tree: bytes, needle: bytes) -> sdf.Asset:
    matches=list(re.finditer(re.escape(needle),tree))
    if needle==b"_snowdrop.ipkB":
        matches=[m for m in matches if tree[m.start()-1]==13]
    if len(matches)!=1:
        raise ValueError(f"Ambiguous IPK mapping: {needle!r}.")
    p=matches[0].end()
    flags=tree[p+5]
    p+=6
    width=(flags&3)+1
    expanded=int.from_bytes(tree[p:p+width],"little")
    p+=width
    if tree[p]!=0x13:
        raise ValueError("Unsupported IPK page format.")
    width=tree[p+1]
    p+=2
    size_field=(p,width)
    packed=int.from_bytes(tree[p:p+width],"little")
    p+=width
    width=(flags>>2)&7
    off_field=(p,width)
    offset=int.from_bytes(tree[p:p+width],"little")
    package=int.from_bytes(tree[p+width:p+width+2],"little")
    return sdf.Asset(needle[:-1].decode(),f"sdf-A-{package:04d}.sdfdata",offset,packed,expanded,size_field,off_field)


def selected_pages(source: Path, asset: sdf.Asset, first: int, last: int):
    pos=asset.offset
    raw_offset=0
    archive=source/asset.archive
    with archive.open("rb") as file:
        if file.read(8)!=sdf.ARCHIVE_TAG:
            raise ValueError(f"Bad SDF archive tag in {archive}.")
        while raw_offset<last:
            raw_length=min(65536,asset.expanded-raw_offset)
            limit=asset.offset+asset.packed-pos
            if raw_length<=0 or limit<=0:
                raise ValueError("IPK has fewer pages than expected.")
            file.seek(pos)
            stored=file.read(min(70000,limit))
            if stored.startswith(sdf.ZSTD_TAG):
                dec=zstd.ZstdDecompressor()
                page=dec.decompress(stored,max_length=raw_length+1)
                if not dec.eof or len(page)!=raw_length:
                    raise ValueError("Invalid IPK Zstandard page.")
                length=len(stored)-len(dec.unused_data)
            else:
                length=raw_length
                page=stored[:length]
                if len(page)!=length:
                    raise ValueError("Truncated raw IPK page.")
            if raw_offset+raw_length>first:
                yield pos,raw_offset,sdf.Frame(stored[:length],page)
            raw_offset+=raw_length
            pos+=length


def zero_blocks(size: int) -> bytes:
    if size<2:
        raise ValueError("At least two bytes are needed for the DEFLATE terminator.")
    tails={2:(0,False),3:(1,False),4:(2,False),5:(3,False),6:(1,True)}
    tail_size=2+(size-2)%5
    blocks=(size-tail_size)//5
    fixed,stored=tails[tail_size]
    result=bytearray(b"\0\0\0\xff\xff"*blocks)
    bits=sum(2<<(10*i) for i in range(fixed))
    if stored:
        bits|=1<<(10*fixed)
        result.extend(bits.to_bytes(tail_size-4,"little")+b"\0\0\xff\xff")
    else:
        bits|=3<<(10*fixed)
        result.extend(bits.to_bytes(tail_size,"little"))
    return bytes(result)


def zlib_fits(data: bytes, size: int):
    for level,memory,strategy in ((9,8,zlib.Z_DEFAULT_STRATEGY),(9,9,zlib.Z_DEFAULT_STRATEGY),
                                  (9,7,zlib.Z_DEFAULT_STRATEGY),(8,8,zlib.Z_DEFAULT_STRATEGY),
                                  (9,8,zlib.Z_FILTERED),(7,8,zlib.Z_DEFAULT_STRATEGY),
                                  (9,6,zlib.Z_DEFAULT_STRATEGY),(8,9,zlib.Z_DEFAULT_STRATEGY)):
        c=zlib.compressobj(level,zlib.DEFLATED,15,memory,strategy)
        head=c.compress(data)+c.flush(zlib.Z_SYNC_FLUSH)
        tail=c.flush(zlib.Z_FINISH)
        if tail[:2]!=b"\x03\0":
            raise ValueError("Unexpected aligned DEFLATE terminator.")
        gap=size-len(head)-4
        for leading in (0,5,15,35):
            if gap-leading<2:
                continue
            result=head[:2]+b"\0\0\0\xff\xff"*(leading//5)+head[2:]+zero_blocks(gap-leading)+tail[-4:]
            d=zlib.decompressobj()
            if len(result)!=size or d.decompress(result)!=data or not d.eof or d.unused_data:
                raise ValueError("Fixed-sized DEFLATE data does not round-trip.")
            yield result

def apply_to_pages(inner,asset,pages,body,fit):
    spans=[]
    for pos,base,frame in pages:
        first=max(base,inner.offset)
        last=min(base+len(frame.payload),inner.offset+len(body))
        if first>=last:
            continue
        plain=frame.payload[:first-base]+body[first-inner.offset:last-inner.offset]+frame.payload[last-base:]
        if plain==frame.payload:
            continue
        encoded=fit(plain,frame) if frame.stored.startswith(sdf.ZSTD_TAG) else plain
        if len(encoded)!=len(frame.stored):
            raise ValueError("An outer SDF page changed size.")
        spans.append((asset.archive,pos,frame.stored,encoded))
    return spans

def locate_inner(source: Path, tree: bytes, package: bytes, name: str, compressed: bool) -> InnerFile:
    asset = asset_for(tree, package)
    first = next(selected_pages(source, asset, 0, 16))[2].payload
    header_size, = unpack_from(">I", first, 12)
    if first[:4] != bytes.fromhex("50ec12ba") or not 16 <= header_size <= min(asset.expanded, 16_000_000):
        raise ValueError(f"Invalid IPK directory: {package!r}.")
    head = b"".join(frame.payload for _, _, frame in selected_pages(source, asset, 0, header_size))[:header_size]
    encoded = name.encode("ascii")
    needle = FONT_DIR + len(encoded).to_bytes(4, "big") + encoded
    start = head.find(needle)
    if start < 28 or head.find(needle, start + len(needle)) != -1:
        raise ValueError(f"The IPK font record is missing or ambiguous: {name}.")
    expanded, packed = unpack_from(">II", head, start - 28)
    offset, path_size = unpack_from(">QI", head, start - 12)
    size = packed if compressed else expanded
    allocated = (size + 15) & ~15
    offset += header_size
    if path_size != len(FONT_DIR) or bool(packed) != compressed or not size or offset + allocated > asset.expanded:
        raise ValueError(f"The IPK font record has invalid bounds: {name}.")
    return InnerFile(package, offset, allocated, name, compressed)


def read_inner(source,tree,inner):
    asset=asset_for(tree,inner.package)
    stop=inner.offset+inner.allocated
    pages=list(selected_pages(source,asset,inner.offset,stop))
    stored=b"".join(frame.payload[max(inner.offset-base,0):min(stop-base,len(frame.payload))]
                    for _,base,frame in pages)
    if len(stored)!=inner.allocated:
        raise ValueError("IPK member does not fit in selected pages.")
    if inner.compressed:
        d=zlib.decompressobj()
        original=d.decompress(stored)
        if not d.eof:
            raise ValueError("Incomplete compressed IPK member.")
        length=len(stored)-len(d.unused_data)
    else:
        original=stored
        length=len(stored)
    return asset,pages,length,original


def inner_patch(inner,asset,pages,length,replacement):
    if not inner.compressed:
        return apply_to_pages(inner,asset,pages,replacement,fit_font_page)
    first=None
    failure=None
    for body in zlib_fits(replacement,length):
        if first is None:
            first=body
        try:
            return apply_to_pages(inner,asset,pages,body,sdf.fit_frame)
        except ValueError as error:
            failure=error
    if first is not None:
        try:
            return apply_to_pages(inner,asset,pages,first,fit_font_page)
        except ValueError as error:
            failure=error
    raise ValueError(f"The edited member could not fit its original SDF pages: {inner.name}") from failure


def replacement(source: Path):
    _,tree,_=sdf.decode_index((source/sdf.TOC).read_bytes())
    targets = [locate_inner(source, tree, *member) for member in BITMAP_MEMBERS]
    members = [read_inner(source, tree, inner) for inner in targets]
    bundle,logic,texture=(m[3] for m in members)
    if bundle[:len(logic)]!=logic or any(bundle[len(logic):]):
        raise ValueError("The legacy font maps must be identical.")
    atlas,map_data,_=retold_bitmap_font.patch(texture,logic)
    spans=[]
    for inner,(asset,pages,length,_),changed in zip(targets,members,(map_data,map_data,atlas)):
        edits=inner_patch(inner,asset,pages,length,changed)
        for archive,offset,before,after in edits:
            record=sdf.Asset(inner.name,archive,offset,len(after),len(before),(0,0),(0,0))
            spans.append((record,after))
    return spans


def verify(source: Path, candidate: Path) -> list[sdf.Asset]:
    assets=[]
    for record,data in replacement(source):
        if sdf.read_range(candidate,record)!=data:
            raise ValueError(f"Unexpected bitmap page in {record.archive} at {record.offset}.")
        assets.append(record)
    return assets
