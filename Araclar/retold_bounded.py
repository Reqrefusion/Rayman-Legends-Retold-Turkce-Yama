"""Compile a bounded-retold patch, preserving all non-text extents."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import zlib

from compression import zstd

import retold_sdf as sdf

NAMES=("menus.locpack","subtitles.locpack","subtitles_nocc.locpack","localisation.loc8")
LOCPACKS=NAMES[:3]
LEGACY=NAMES[3]

def smallest_pages(raw: bytes, original: list[sdf.Frame]) -> list[bytes]:
    p=zstd.CompressionParameter
    options=[{p.compression_level:level} for level in (15,17,19,20,21,22)]
    options.extend({p.compression_level:19,p.min_match:mm,p.target_length:tl}
                    for mm in (3,4,5) for tl in (24,48,96,192,512))
    result=[]
    at=0
    for old in original:
        page=raw[at:at+len(old.payload)]
        if len(page)!=len(old.payload):
            raise ValueError("A Snowdrop page has the wrong expanded length.")
        at+=len(page)
        if page==old.payload:
            result.append(old.stored)
            continue
        candidates=(zstd.compress(page,options=opts) for opts in options)
        matching=(stored for stored in candidates if stored[4]==old.stored[4])
        result.append(min(matching,key=len))
    if at!=len(raw):
        raise ValueError("Unexpected extra uncompressed bytes.")
    return result

def align_pages(pages: list[bytes], limit: int, preferred: int) -> bytes:
    excess=limit-sum(map(len,pages))
    if excess<0:
        raise ValueError(f"Adjacent text resource is {-excess} bytes over its budget.")
    last=sdf.pad_frame(pages[preferred],len(pages[preferred])+excess)
    if last is None:
        raise ValueError(f"The shared text range has an unrepresentable {excess}-byte gap.")
    return b"".join(last if i==preferred else p for i,p in enumerate(pages))

def verify_plan(source: Path, output: Path, translations: dict[str,dict[str,str]] | None = None) -> dict:
    before_toc,original,english=sdf.get_text_files(source)
    after_toc,modified,out=sdf.get_text_files(output)
    base_header,base_tree,base_footer=sdf.decode_index(before_toc)
    new_header,new_tree,new_footer=sdf.decode_index(after_toc)
    mutable_offsets=set()
    for name in LOCPACKS:
        for key in (original[name].size_field,original[name].offset_field):
            mutable_offsets.update(range(key[0],key[0]+key[1]))
    if base_header[:12]!=new_header[:12] or base_header[16:]!=new_header[16:] or base_footer!=new_footer:
        raise ValueError("SDF TOC header or footer has an unrelated change.")
    if len(base_tree)!=len(new_tree) or any(a!=b and i not in mutable_offsets for i,(a,b) in enumerate(zip(base_tree,new_tree))):
        raise ValueError("A non-localization record in the SDF index changed.")
    if original[LEGACY]!=modified[LEGACY]:
        raise ValueError("Legacy localization resource was moved.")
    for name in NAMES:
        if original[name].archive!=modified[name].archive or original[name].expanded!=modified[name].expanded:
            raise ValueError(f"Asset identity or expanded size changed: {name}.")
        if name==LEGACY:
            if sdf.read_loc8(english[name])[2]!=sdf.read_loc8(out[name])[2]:
                raise ValueError("Non-English legacy text changed.")
            if [k for k,_ in sdf.read_loc8(english[name])[1]]!=[k for k,_ in sdf.read_loc8(out[name])[1]]:
                raise ValueError("Legacy loc8 changed record IDs or order.")
        else:
            if [row[:-1] for row in sdf.unprefix_csv(english[name])]!=[row[:-1] for row in sdf.unprefix_csv(out[name])]:
                raise ValueError("Non-text locpack fields changed.")
        if translations is not None:
            actual=sdf.texts(name,out[name])
            if any(actual[k]!=v for k,v in translations[name].items()):
                raise ValueError(f"Incomplete translation round trip: {name}.")
    group_start=original[LOCPACKS[0]].offset
    group_end=original[LOCPACKS[-1]].offset+original[LOCPACKS[-1]].packed
    offset=group_start
    for name in LOCPACKS:
        if modified[name].offset!=offset:
            raise ValueError("The menu and subtitle records are not contiguous.")
        offset+=modified[name].packed
    if offset!=group_end:
        raise ValueError("The size of the original text range changed.")
    spans={original[LOCPACKS[0]].archive:[(group_start,group_end)],original[LEGACY].archive:[
            (original[LEGACY].offset,original[LEGACY].offset+original[LEGACY].packed)]}
    info={}
    for filename,ranges in spans.items():
        clean=source/filename
        custom=output/filename
        size=clean.stat().st_size
        if custom.stat().st_size!=size:
            raise ValueError(f"Archive length changed: {filename}.")
        with clean.open("rb") as a,custom.open("rb") as b:
            end=0
            for begin,stop in sorted(ranges):
                sdf.compare_span(a,b,begin-end)
                a.seek(stop);b.seek(stop)
                end=stop
            sdf.compare_span(a,b,size-end)
        info[filename]={"size":size,"original_sha256":sdf.sha256(clean),"patched_sha256":sdf.sha256(custom)}
    info[sdf.TOC]={"original_sha256":hashlib.sha256(before_toc).hexdigest(),
                   "patched_sha256":hashlib.sha256(after_toc).hexdigest()}
    return info

def set_field(tree: bytearray, field: tuple[int,int], value: int) -> None:
    offset,width=field
    tree[offset:offset+width]=value.to_bytes(width,"little")

def put(output: Path, item: sdf.Asset, new_range: bytes) -> None:
    with (output/item.archive).open("r+b") as f:
        f.seek(item.offset)
        f.write(new_range)

def build(source: Path, output: Path, translations: dict[str,dict[str,str]]) -> None:
    base_toc,items,raw=sdf.get_text_files(source)
    if translations.keys()!=items.keys():
        raise ValueError("Expected all four English localization resources.")
    rebuilt={}
    originals={}
    report={}
    for name in NAMES:
        a=items[name]
        rebuilt[name],changed_line_endings=sdf.massage_size(name,raw[name],translations[name],True)
        originals[name]=sdf.frames(sdf.read_range(source,a),a.expanded)
        report[name]={"records":len(sdf.texts(name,raw[name])),"translated":len(translations[name]),
                      "record_terminators_changed":changed_line_endings}
    old_ranges=[items[name] for name in LOCPACKS]
    if len({a.archive for a in old_ranges})!=1 or any(
        a.offset+a.packed!=b.offset for a,b in zip(old_ranges,old_ranges[1:])):
        raise ValueError("This retail build does not have the expected shared text range.")
    locale_pages={name:smallest_pages(rebuilt[name], originals[name]) for name in LOCPACKS}
    budget=sum(a.packed for a in old_ranges)
    need=[sum(map(len,locale_pages[name])) for name in LOCPACKS]
    if sum(need)>budget:
        raise ValueError(f"Menu and subtitle records need {sum(need)} bytes; the common range has {budget}.")
    reserve=budget-sum(need)
    packed_group=[]
    header,old_index,footer=sdf.decode_index(base_toc)
    tree=bytearray(old_index)
    offset=old_ranges[0].offset
    for idx,a in enumerate(old_ranges):
        extra=(min(reserve,max(0,a.packed-need[idx])) if idx<len(LOCPACKS)-1 else reserve)
        if extra in (1,2,5) and idx<len(LOCPACKS)-1:
            extra=0
        reserve-=extra
        block=align_pages(locale_pages[a.name],need[idx]+extra,len(locale_pages[a.name])-1)
        set_field(tree,a.size_field,len(block))
        set_field(tree,a.offset_field,offset)
        report[a.name].update({"archive":a.archive,"old_offset":a.offset,"new_offset":offset,
                               "old_size":a.packed,"new_size":len(block)})
        packed_group.append(block)
        offset+=len(block)
    old_legacy_pages=originals[LEGACY]
    new_legacy_pages=smallest_pages(rebuilt[LEGACY],old_legacy_pages)
    changed=[i for i,(a,b) in enumerate(zip(old_legacy_pages,new_legacy_pages)) if a.stored!=b]
    if changed:
        first,last=min(changed),max(changed)+1
        new_part=align_pages(new_legacy_pages[first:last],
                             sum(len(q.stored) for q in old_legacy_pages[first:last]),last-first-1)
        packed_legacy=b"".join(x.stored for x in old_legacy_pages[:first])+new_part+b"".join(
            x.stored for x in old_legacy_pages[last:])
    else:
        packed_legacy=b"".join(x.stored for x in old_legacy_pages)
    assert len(packed_legacy)==items[LEGACY].packed
    report[LEGACY].update({"archive":items[LEGACY].archive,"old_offset":items[LEGACY].offset,
                           "new_offset":items[LEGACY].offset,"changed_pages":len(changed)})
    compressed=zlib.compress(tree,9)
    header=bytearray(header)
    struct.pack_into("<I",header,12,len(compressed))
    sdf.ensure_new_folder(source,output)
    for archive in sorted({a.archive for a in items.values()}):
        shutil.copy2(source/archive,output/archive)
    put(output,old_ranges[0],b"".join(packed_group))
    put(output,items[LEGACY],packed_legacy)
    (output/sdf.TOC).write_bytes(header+compressed+footer)
    audits=verify_plan(source,output,translations)
    (output/"retold-audit.json").write_text(json.dumps(
        {"archives":audits,"resources":report,"game_runtime_test":"pending"},
        ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for name,details in report.items():
        print(f"{name}: {details['translated']} translations; archive {details['archive']}",flush=True)
    print("Validated all non-text bytes and all translated entries.",flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=sdf.GAME_DATA)
    commands=parser.add_subparsers(dest="command",required=True)
    b=commands.add_parser("build")
    b.add_argument("translations",type=Path)
    b.add_argument("output",type=Path)
    v=commands.add_parser("verify")
    v.add_argument("output",type=Path)
    args=parser.parse_args()
    if args.command=="build":
        build(args.data,args.output,json.loads(args.translations.read_text(encoding="utf-8")))
    else:
        print(json.dumps(verify_plan(args.data,args.output),indent=2))

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,OverflowError,struct.error,zlib.error,zstd.ZstdError) as exc:
        raise SystemExit(f"Error: {exc}") from exc

