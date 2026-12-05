"""Switch the Chelsea Market menu family to the retail Ubisoft Sans font."""
from pathlib import Path
import re

import retold_sdf as sdf

OLD=b"steambot/baked/ui/fonts/ChelseaMarket-Regular.ttf"
BUILTIN=b"snowdrop/font/fontfamilies/ubisoft/UbisoftSans-Regular.otf"

def locate(source: Path) -> tuple[sdf.Asset, sdf.Frame]:
    _,tree,_=sdf.decode_index((source/sdf.TOC).read_bytes())
    for m in re.finditer(rb"families\.juiceB",tree):
        at=m.end()
        flags=tree[at+5]
        cursor=at+6
        width=(flags&3)+1
        expanded=int.from_bytes(tree[cursor:cursor+width],"little")
        cursor+=width
        if tree[at+4]!=0 or tree[cursor]!=0x13 or not flags&32 or expanded>4000:
            continue
        width=tree[cursor+1]
        cursor+=2
        size_field=(cursor,width)
        packed=int.from_bytes(tree[cursor:cursor+width],"little")
        cursor+=width
        width=(flags>>2)&7
        offset_field=(cursor,width)
        offset=int.from_bytes(tree[cursor:cursor+width],"little")
        cursor+=width
        package=int.from_bytes(tree[cursor:cursor+2],"little")
        name="Menu font family"
        a=sdf.Asset(name,f"sdf-A-{package:04d}.sdfdata",offset,packed,expanded,size_field,offset_field)
        pages=sdf.frames(sdf.read_range(source,a),a.expanded)
        if len(pages)==1 and OLD in pages[0].payload and BUILTIN in pages[0].payload:
            return a,pages[0]
    raise ValueError("No known Retail Chelsea Market font family definition.")

def revised(frame: sdf.Frame) -> bytes:
    text=frame.payload
    if text.count(OLD)!=1:
        raise ValueError("Original font family path is ambiguous.")
    updated=text.replace(OLD,BUILTIN)
    candidates=[updated,updated.replace(b"\r\r\n",b"\r\n"),
                updated.replace(b"\r\r\n",b"\n"),updated.replace(b"\r\r\n",b"\n").replace(b"\t",b"")]
    for candidate in candidates:
        if len(candidate)>len(text):
            continue
        candidate+=b" "*(len(text)-len(candidate))
        try:
            return sdf.fit_frame(candidate,frame)
        except ValueError:
            continue
    raise ValueError("Built-in font mapping does not fit the reserved page.")

def replacement(source: Path) -> tuple[sdf.Asset,bytes]:
    asset,frame=locate(source)
    return asset,revised(frame)

def verify(source: Path,candidate: Path) -> sdf.Asset:
    asset,base=locate(source)
    checked=sdf.frames(sdf.read_range(candidate,asset),asset.expanded)
    expected=sdf.frames(revised(base),asset.expanded)
    if len(checked)!=1 or checked[0].payload!=expected[0].payload:
        raise ValueError("The menu configuration diff does not match the expected native font path.")
    return asset

