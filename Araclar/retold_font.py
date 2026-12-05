"""Add Turkish glyphs to the game’s Chelsea Market menu fonts."""
from __future__ import annotations

import argparse
import io
from copy import deepcopy
from pathlib import Path
import re

from compression import zstd
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

import retold_sdf as sdf

# The name is split across trie nodes. The full byte sequence below identifies
# the table entry for Eurostile Bold in retail build 26720422.
KEY=b"\x07eurostil"
TURKISH="ÇĞİÖŞÜçğıöşü"
RENDER_ALIASES=dict(zip("ĞğŞşİı","ÐðÞþÝý"))
BASES=dict(zip("ĞğŞşİı",("G","g","S","s","I","dotlessi")))
COMPOSITES={
    "Ğ":("G","breve",True,"Gbreve"),
    "ğ":("g","breve",True,"gbreve"),
    "İ":("I","dotaccent",True,"Idotaccent"),
    "Ş":("S","cedilla",False,"Scedilla"),
    "ş":("s","cedilla",False,"scedilla"),
}

def font_asset(source: Path) -> sdf.Asset:
    _,tree,_=sdf.decode_index((source/sdf.TOC).read_bytes())
    start=tree.index(KEY)
    needle=b"b.ttfB"
    at=tree.index(needle,start,start+80)+len(needle)
    flags=tree[at+5]
    if tree[at+4]!=0 or not flags&0x20:
        raise ValueError("Unsupported Eurostile Bold archive entry.")
    p=at+6
    width=(flags&3)+1
    expanded=int.from_bytes(tree[p:p+width],"little")
    p+=width
    if tree[p]!=0x13:
        raise ValueError("Unsupported font Zstandard codec.")
    width=tree[p+1]
    p+=2
    size_field=(p,width)
    size=int.from_bytes(tree[p:p+width],"little")
    p+=width
    width=(flags>>2)&7
    offset_field=(p,width)
    offset=int.from_bytes(tree[p:p+width],"little")
    p+=width
    package=int.from_bytes(tree[p:p+2],"little")
    if not 0<size<expanded<300_000 or not 8<=offset or not 0<=package<1000:
        raise ValueError("Unexpected font extent.")
    return sdf.Asset("Eurostile Bold",f"sdf-A-{package:04d}.sdfdata",offset,size,expanded,size_field,offset_field)

def get_bounds(glyphset, name: str) -> tuple[float,float,float,float]:
    pen=BoundsPen(glyphset)
    glyphset[name].draw(pen)
    if pen.bounds is None:
        raise ValueError(f"Empty font component: {name}")
    return pen.bounds

def add_glyphs(data: bytes, compact_post: bool, trim: bool=False, legacy_slots: bool=False) -> bytes:
    font=TTFont(io.BytesIO(data),recalcTimestamp=False)
    if font["name"].getDebugName(4) not in ("Eurostile Bold","Chelsea Market","Rabbids_go_home"):
        raise ValueError("Unexpected font family or variant.")
    glyphset=font.getGlyphSet()
    initial=font.getBestCmap().copy()
    for char,(base,mark,above,name) in COMPOSITES.items():
        if ord(char) in initial and not legacy_slots:
            continue
        name=initial[ord(RENDER_ALIASES[char])] if legacy_slots else name
        x1,y1,x2,y2=get_bounds(glyphset,base)
        ax1,ay1,ax2,ay2=get_bounds(glyphset,mark)
        x=round((x1+x2-ax1-ax2)/2)
        y=round(y2+font["head"].unitsPerEm*0.037-ay1 if above else y1+font["head"].unitsPerEm*0.012-ay2)
        pen=TTGlyphPen(glyphset)
        pen.addComponent(base,(1,0,0,1,0,0))
        pen.addComponent(mark,(1,0,0,1,x,y))
        font["glyf"][name]=pen.glyph()
        font["hmtx"].metrics[name]=font["hmtx"].metrics[base]
        for cmap in font["cmap"].tables:
            if cmap.isUnicode() and cmap.format in (4,12,13):
                cmap.cmap[ord(char)]=name
    if legacy_slots:
        duplicate=initial[ord(RENDER_ALIASES["ı"])]
        dotless=initial[ord("ı")]
        font["glyf"][duplicate]=deepcopy(font["glyf"][dotless])
        font["hmtx"].metrics[duplicate]=font["hmtx"].metrics[dotless]
        for cmap in font["cmap"].tables:
            if cmap.isUnicode() and cmap.format in (4,12,13):
                cmap.cmap[ord("ı")]=duplicate
    # Names used to identify glyphs are optional in TrueType post format 3.
    # Individual Unicode mappings, shapes, metrics and font names are retained.
    if compact_post:
        font["post"].formatType=3.0
    if trim:
        for glyph in font["glyf"].glyphs.values():
            glyph.trim()
        font["glyf"].padding=0
        unicode_names={(n.nameID,n.toUnicode()) for n in font["name"].names if n.platformID in (0,3)}
        font["name"].names=[n for n in font["name"].names
                            if n.nameID not in (11,12) and
                            (n.platformID!=1 or (n.nameID,n.toUnicode()) not in unicode_names)]
    stream=io.BytesIO()
    font.save(stream,reorderTables=False)
    return stream.getvalue()

def outline(glyphset,name: str) -> list:
    recording=DecomposingRecordingPen(glyphset)
    glyphset[name].draw(recording)
    return recording.value

def verify_font(original: bytes, replacement: bytes, legacy_slots: bool=False) -> None:
    old=TTFont(io.BytesIO(original),lazy=False)
    new=TTFont(io.BytesIO(replacement),lazy=False)
    if old["name"].getDebugName(4)!=new["name"].getDebugName(4):
        raise ValueError("The font family name changed.")
    old_cmap=old.getBestCmap()
    new_cmap=new.getBestCmap()
    old_shapes=old.getGlyphSet()
    new_shapes=new.getGlyphSet()
    aliases={ord(ch) for ch in RENDER_ALIASES.values()} if legacy_slots else set()
    for code,old_name in old_cmap.items():
        if code in aliases:
            continue
        new_name=new_cmap.get(code)
        if (not new_name or old["hmtx"][old_name]!=new["hmtx"][new_name] or
                outline(old_shapes,old_name)!=outline(new_shapes,new_name)):
            raise ValueError(f"The existing glyph U+{code:04X} changed.")
    for char in TURKISH:
        new_name=new_cmap.get(ord(char))
        if not new_name or not outline(new_shapes,new_name):
            raise ValueError(f"Missing glyph for {char}.")
    if legacy_slots:
        if old.getGlyphOrder()!=new.getGlyphOrder() and len(old.getGlyphOrder())!=len(new.getGlyphOrder()):
            raise ValueError("A legacy font changed the number of glyph IDs.")
        for proper,alias in RENDER_ALIASES.items():
            if new_cmap[ord(proper)]!=new_cmap[ord(alias)] or old.getGlyphID(old_cmap[ord(alias)])!=new.getGlyphID(new_cmap[ord(alias)]):
                raise ValueError("A menu alias failed to preserve its original glyph slot.")

def known_menu_assets(source: Path) -> list[sdf.Asset]:
    _,tree,_=sdf.decode_index((source/sdf.TOC).read_bytes())
    start=tree.index(b"fonts/d")
    out=[]
    for marker in re.finditer(rb"ttfB",tree[start:start+1750]):
        at=start+marker.end()
        flags=tree[at+5]
        raw_width=(flags&3)+1
        off_width=(flags>>2)&7
        p=at+6
        if tree[at+4]!=0 or not flags&32:
            continue
        expanded=int.from_bytes(tree[p:p+raw_width],"little")
        p+=raw_width
        if tree[p]!=0x13:
            continue
        n=tree[p+1]
        p+=2
        size_field=(p,n)
        packed=int.from_bytes(tree[p:p+n],"little")
        p+=n
        off_field=(p,off_width)
        offset=int.from_bytes(tree[p:p+off_width],"little")
        p+=off_width
        package=int.from_bytes(tree[p:p+2],"little")
        if not 0<packed<expanded<600_000 or offset<8:
            continue
        name=f"Chelsea Market {len(out)+1}"
        candidate=sdf.Asset(name,f"sdf-A-{package:04d}.sdfdata",offset,packed,expanded,size_field,off_field)
        body=b"".join(frame.payload for frame in sdf.frames(sdf.read_range(source,candidate),candidate.expanded))
        with TTFont(io.BytesIO(body)) as font:
            if font["name"].getDebugName(4)=="Chelsea Market":
                out.append(candidate)
    if len(out)!=2:
        raise ValueError("Could not identify both Chelsea Market menu font variants.")
    return out

def fit_font_page(page: bytes, frame: sdf.Frame) -> bytes:
    try:
        return sdf.fit_frame(page,frame)
    except ValueError as basic:
        p=zstd.CompressionParameter
        for level in (19,22,18):
            for points in (16,32,48,64,128,256,512,999):
                for search in (4,6,8,10):
                    for minimal in (3,4,5,6):
                        values={p.compression_level:level,p.target_length:points,p.search_log:search,p.min_match:minimal}
                        packed=zstd.compress(page,options=values)
                        if packed[4]!=frame.stored[4]:
                            continue
                        exact=sdf.pad_frame(packed,len(frame.stored))
                        if exact is not None and sdf.frames(exact,len(page))[0].payload==page:
                            return exact
        raise basic

def fit_font(source: Path, asset: sdf.Asset, legacy_slots: bool=False) -> bytes:
    original_frames=sdf.frames(sdf.read_range(source,asset),asset.expanded)
    raw=b"".join(item.payload for item in original_frames)
    for compact,trim_names in ((False,False),(True,False),(True,True)):
        rebuilt=add_glyphs(raw,compact,trim_names,legacy_slots)
        if len(rebuilt)>asset.expanded:
            continue
        padded=rebuilt+b"\0"*(asset.expanded-len(rebuilt))
        output=[]
        cursor=0
        for frame in original_frames:
            end=cursor+len(frame.payload)
            try:
                output.append(fit_font_page(padded[cursor:end],frame))
            except ValueError:
                break
            cursor=end
        if cursor==len(padded):
            verify_font(raw,padded,legacy_slots)
            return b"".join(output)
    raise ValueError(f"Font {asset.name} is too large for at least one original Zstandard page.")

def replacement(source: Path) -> tuple[sdf.Asset,bytes]:
    asset=font_asset(source)
    return asset,fit_font(source,asset)

def metric_assets(source: Path) -> list[sdf.Asset]:
    _,tree,_=sdf.decode_index((source/sdf.TOC).read_bytes())
    start=tree.index(b"fonts/d")
    results=[]
    for i,font in enumerate(known_menu_assets(source),1):
        at=font.size_field[0]
        marker=tree.rfind(b"fontmetricsB",start,at)
        if marker<0:
            raise ValueError("Chelsea Market advance metrics are missing.")
        at=marker+len(b"fontmetricsB")
        flags=tree[at+5]
        cursor=at+6
        n=(flags&3)+1
        raw=int.from_bytes(tree[cursor:cursor+n],"little")
        cursor+=n
        if tree[at+4]!=0 or tree[cursor]!=0x13 or not flags&32:
            raise ValueError("Unsupported font metrics entry.")
        n=tree[cursor+1]
        cursor+=2
        size_field=(cursor,n)
        packed=int.from_bytes(tree[cursor:cursor+n],"little")
        cursor+=n
        n=(flags>>2)&7
        off_field=(cursor,n)
        offset=int.from_bytes(tree[cursor:cursor+n],"little")
        cursor+=n
        package=int.from_bytes(tree[cursor:cursor+2],"little")
        results.append(sdf.Asset(f"Chelsea Market {i} metrics",f"sdf-A-{package:04d}.sdfdata",
                                  offset,packed,raw,size_field,off_field))
    return results

def replace_metrics(data: bytes, font: bytes) -> bytes:
    with TTFont(io.BytesIO(font)) as f:
        cmap=f.getBestCmap()
        count=len(f.getGlyphOrder())
        if data[:4]!=b"\xffBV2" or data[12:20]!=b"advance\0" or len(data)!=23+count*2+6:
            raise ValueError("Unexpected Chelsea Market advance array.")
        if any(n&15!=1 for n in data[23:-6:2]):
            raise ValueError("Variable-length glyph advances are unsupported.")
        updated=bytearray(data)
        for proper,alias in RENDER_ALIASES.items():
            target=23+f.getGlyphID(cmap[ord(alias)])*2
            origin=23+f.getGlyphID(BASES[proper])*2
            updated[target:target+2]=data[origin:origin+2]
    return bytes(updated)

def menu_replacements(source: Path, legacy_slots: bool=False) -> list[tuple[sdf.Asset,bytes]]:
    fonts=known_menu_assets(source)
    values=[(font,fit_font(source,font,legacy_slots)) for font in fonts]
    if legacy_slots:
        for font,metrics in zip(fonts,metric_assets(source)):
            original=b"".join(x.payload for x in sdf.frames(sdf.read_range(source,font),font.expanded))
            frames=sdf.frames(sdf.read_range(source,metrics),metrics.expanded)
            if len(frames)!=1:
                raise ValueError("Chelsea Market advance metrics must fit one frame.")
            changed=replace_metrics(frames[0].payload,original)
            values.append((metrics,fit_font_page(changed,frames[0])))
    return values

def main() -> None:
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data",type=Path,default=sdf.GAME_DATA)
    cli.add_argument("output",type=Path)
    cli.add_argument("--legacy-slots",action="store_true")
    args=cli.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    for i,(item,packed) in enumerate(menu_replacements(args.data,args.legacy_slots),1):
        target=args.output/f"chelsea-market-{i}.zstd"
        target.write_bytes(packed)
        print(item.name,item.archive,item.offset,len(packed))

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError) as exc:
        raise SystemExit(f"Error: {exc}") from exc

