"""Use an existing retail locale slot without rewriting the SDF index."""
from __future__ import annotations

import argparse
from bisect import bisect_right
from itertools import product
import csv
import json
from pathlib import Path
import shutil
import struct

from compression import zstd

import retold_sdf as sdf
import retold_bounded as core

SUPPORTED={
    "french":(b"\x07french/s",b"\x07german/s",1,"Français"),
}

def locpack_asset(tree: bytes, name: str, begin: int, end: int) -> sdf.Asset:
    needle=sdf.ASSETS[name][0]
    at=tree.index(needle,begin,end)+len(needle)
    flags=tree[at+5]
    if tree[at+4]!=0 or not flags&0x20:
        raise ValueError(f"Unsupported host record: {name}.")
    cursor=at+6
    width=(flags&3)+1
    expanded=int.from_bytes(tree[cursor:cursor+width],"little")
    cursor+=width
    if tree[cursor]!=0x13:
        raise ValueError(f"Unsupported host codec: {name}.")
    count=tree[cursor+1]
    cursor+=2
    size_field=(cursor,count)
    size=int.from_bytes(tree[cursor:cursor+count],"little")
    cursor+=count
    width=(flags>>2)&7
    offset_field=(cursor,width)
    offset=int.from_bytes(tree[cursor:cursor+width],"little")
    cursor+=width
    archive=int.from_bytes(tree[cursor:cursor+2],"little")
    if not 0<size<=expanded<=20_000_000 or not 8<=offset or not 0<=archive<1000:
        raise ValueError(f"Host record out of bounds: {name}.")
    return sdf.Asset(name,f"sdf-A-{archive:04d}.sdfdata",offset,size,expanded,size_field,offset_field)

def get_host(data: Path, locale: str) -> tuple[bytes,dict[str,sdf.Asset],dict[str,bytes],dict[str,bytes]]:
    toc,english_assets,english=sdf.get_text_files(data)
    _,tree,_=sdf.decode_index(toc)
    first,last,_,_=SUPPORTED[locale]
    begin=tree.index(first)
    end=tree.index(last,begin)
    assets={core.LEGACY:english_assets[core.LEGACY]}
    for name in core.LOCPACKS:
        assets[name]=locpack_asset(tree,name,begin,end)
    content={}
    for name,a in assets.items():
        content[name]=b"".join(f.payload for f in sdf.frames(sdf.read_range(data,a),a.expanded))
    return toc,assets,content,english

def loc8_table(data: bytes, locale: int) -> tuple[bytes,list[tuple[int,str]],bytes]:
    count=struct.unpack_from(">I",data)[0]
    cursor=4
    for _ in range(count):
        language,length=struct.unpack_from(">II",data,cursor)
        cursor+=8
        start=cursor
        rows=[]
        for _ in range(length):
            key,size=struct.unpack_from(">II",data,cursor)
            cursor+=8
            end=cursor+size
            if end>len(data):
                raise ValueError("LOC8 table exceeds its record.")
            if language==locale:
                rows.append((key,data[cursor:end].decode("utf-8")))
            cursor=end
        if language==locale:
            return data[:start],rows,data[cursor:]
    raise ValueError("Requested locale is absent from LOC8.")

def verify_placeholders(source: dict[str,str], changes: dict[str,str]) -> None:
    if changes.keys()-source.keys():
        raise ValueError("Translation contains an unknown ID.")
    for key,value in changes.items():
        try:
            sdf.validate_text(source[key],value)
        except ValueError as ex:
            raise ValueError(f"{key}: {ex}") from ex

def redistribute_padding(values: list[str], extra: int, unused: list[int],
                         protect_ui: bool=False) -> None:
    # Trailing ASCII spaces supply the original byte count. Favor unused records,
    # then spread the remaining padding across non-multiline text cells.
    for i in reversed(unused):
        add=min(extra,64)
        values[i]+=" "*add
        extra-=add
        if extra==0:
            return
    if extra==0:
        return
    candidates=[i for i,value in enumerate(values) if value and "\r" not in value and "\n" not in value
                and not sdf.PSCRIPT.match(value.lstrip())
                and (not protect_ui or (len(value)>=45 and not sdf.TOKENS.search(value)))]
    if not candidates:
        raise ValueError("There are no text cells to accommodate the original byte count.")
    per,tail=divmod(extra,len(candidates))
    if per>32:
        raise ValueError("Excessive padding would change text cells substantially.")
    for n,i in enumerate(candidates):
        values[i]+=" "*(per+int(n<tail))

def host_csv(before: bytes, English: bytes, changes: dict[str,str],
             protect_ui: bool=False) -> tuple[bytes,int]:
    rows=sdf.unprefix_csv(before)
    original=sdf.unprefix_csv(English)
    english={row[0]:row for row in original[2:]}
    verify_placeholders({k:v[-1] for k,v in english.items()},changes)
    kept={r[0] for r in rows[2:]}
    appended=[]
    for key in changes.keys()-kept:
        appended.append(english[key].copy())
    appended.sort(key=lambda r:r[0])
    rows.extend(appended)
    rows[1][0]=str(len(rows)-2)
    selected=[changes.get(r[0],english[r[0]][-1] if r[0] in english else r[-1]) for r in rows[2:]]
    unused=[i for i,v in enumerate(selected) if v in ("ENTER_TEXT_HERE","PLACEHOLDER","[Tbd]","")]
    for i,value in enumerate(selected,2):
        rows[i][-1]=value
    plan=sdf.make_csv_rows(rows)
    extra=len(before)-sum(map(len,plan))
    if extra<0:
        raise ValueError(f"Host locale is {-extra} bytes too small.")
    redistribute_padding(selected,extra,unused,protect_ui)
    for i,value in enumerate(selected,2):
        rows[i][-1]=value
    encoded=b"".join(sdf.make_csv_rows(rows))
    if len(encoded)!=len(before) or sdf.unprefix_csv(encoded)!=rows:
        raise ValueError("Host CSV length or record re-reading changed.")
    return encoded,len(appended)

def legacy_values(before: bytes, english: bytes, changes: dict[str,str], locale: int):
    header,rows,tail=loc8_table(before,locale)
    base={str(k):v for k,v in sdf.read_loc8(english)[1]}
    verify_placeholders(base,changes)
    values=[value if sdf.PSCRIPT.match(base.get(str(key),value).lstrip())
            else changes.get(str(key),base.get(str(key),value)) for key,value in rows]
    return header,rows,tail,values


def host_legacy(before: bytes, english: bytes, changes: dict[str,str], locale: int, early_padding: int=0) -> bytes:
    header,rows,tail,values=legacy_values(before,english,changes,locale)
    old=sum(len(value.encode("utf-8")) for _,value in rows)
    extra=old-sum(len(value.encode("utf-8")) for value in values)
    if extra<0:
        raise ValueError(f"Host LOC8 table is {-extra} bytes too small.")
    unused=[i for i,x in enumerate(values) if x in ("ENTER_TEXT_HERE","TBD","")]
    if early_padding:
        first=[i for i,value in enumerate(values[:280])
               if value and not sdf.PSCRIPT.match(value.lstrip()) and "\n" not in value]
        if first:
            front_bytes=min(early_padding,extra)
            each,residue=divmod(front_bytes,len(first))
            for j,i in enumerate(first):
                values[i]+=" "*(each+int(j<residue))
            extra-=front_bytes
    redistribute_padding(values,extra,unused)
    result=sdf.make_loc8(header,[(k,value) for (k,_),value in zip(rows,values)],tail)
    assert len(result)==len(before)
    return result

def strict_pages(before: list[sdf.Frame], after: bytes) -> bytes:
    result=[]
    offset=0
    for item in before:
        stop=offset+len(item.payload)
        result.append(sdf.fit_frame(after[offset:stop],item))
        offset=stop
    if offset!=len(after):
        raise ValueError("A localization page changes the expanded extent.")
    return b"".join(result)

def aligned_legacy(before: list[sdf.Frame], host: bytes, english: bytes, changes: dict[str,str], locale: int) -> bytes:
    prefix,rows,tail,values=legacy_values(host,english,changes,locale)
    starts=[len(prefix)]
    for _,value in rows:
        starts.append(starts[-1]+8+len(value.encode("utf-8")))
    boundaries=[bisect_right(starts,point)-1 for point in
                range((len(prefix)//65536+1)*65536,starts[-1],65536)]
    if len(boundaries)!=3:
        raise ValueError("Unexpected page layout for the supported LOC8 language.")
    cuts=[0,*boundaries,len(rows)]
    preferred=[(-13,-10,-10),(-14,-10,-10),(-12,-10,-10),(-16,-10,-10)]
    profiles=[(profile,offset,rotation) for profile in preferred
              for offset in (0,8,-8,16,-16,24,-24,40,-40,72,-72)
              for rotation in (2,1,0)]
    profiles.extend((profile,0,0) for profile in product(range(-90,-7,2),range(-20,1,3),(-18,-10,0,10)))
    tried=set()
    best=[]
    for profile,offset,rotation in profiles:
        signature=(profile,offset,rotation)
        if signature in tried:
            continue
        tried.add(signature)
        translated=values.copy()
        shifted=[0,*(cut+delta for cut,delta in zip(boundaries,profile)),len(rows)]
        try:
            offsets=(0,0,offset,0,0)
            for lo,hi,orig_lo,orig_hi,start_pad,end_pad in zip(shifted,shifted[1:],cuts,cuts[1:],offsets,offsets[1:]):
                section=translated[lo:hi]
                extra=starts[orig_hi]+end_pad-starts[orig_lo]-start_pad-sum(8+len(v.encode("utf-8")) for v in section)
                if extra<0:
                    raise ValueError("The translated section cannot fit.")
                unused=[i for i,v in enumerate(section) if v in ("ENTER_TEXT_HERE","TBD","")]
                if rotation:
                    for i in reversed(unused):
                        count=min(extra,64)
                        section[i]+=" "*count
                        extra-=count
                    candidates=[i for i,value in enumerate(section) if value and "\n" not in value and "\r" not in value
                                and not sdf.PSCRIPT.match(value.lstrip()) and i not in unused]
                    if extra and not candidates:
                        raise ValueError("No space for padding.")
                    if candidates:
                        pivot=(len(candidates)*rotation)//3
                        candidates=candidates[pivot:]+candidates[:pivot]
                        each,left=divmod(extra,len(candidates))
                        if each>32:
                            raise ValueError("Extra padding would affect too many strings.")
                        for i,key in enumerate(candidates):
                            section[key]+=" "*(each+(i<left))
                else:
                    redistribute_padding(section,extra,unused)
                translated[lo:hi]=section
        except ValueError:
            continue
        data=sdf.make_loc8(prefix,[(key,v) for (key,_),v in zip(rows,translated)],tail)
        if profile in preferred and offset==0:
            try:
                return strict_pages(before,data)
            except ValueError:
                pass
        offset=0
        deficit=0
        for page in before:
            stop=offset+len(page.payload)
            updated=data[offset:stop]
            offset=stop
            if updated==page.payload:
                continue
            needed=min(len(zstd.compress(updated,options={zstd.CompressionParameter.compression_level:level}))
                       for level in (15,22))
            deficit+=max(0,needed-len(page.stored))
        if deficit==0:
            try:
                return strict_pages(before,data)
            except ValueError:
                pass
        best.append((deficit,profile))
    raise ValueError(f"Host LOC8 cannot fit the original page envelopes. Closest layouts: {sorted(best)[:3]}.")


def verify(source: Path, candidate: Path, locale: str, translation: dict | None=None,
           repair_font: bool=False, legacy_menu: bool=False, native_menu_font: bool=False, bitmap_font: bool=False) -> dict:
    toc,assets,source_payload,_=get_host(source,locale)
    new_toc,mapped,rendered,_=get_host(candidate,locale)
    if new_toc!=toc or assets!=mapped:
        raise ValueError("The localization patch moved archive entries or changed the TOC.")
    display=SUPPORTED[locale][2]
    prefix,oldloc,suffix=loc8_table(source_payload[core.LEGACY],display)
    newprefix,newloc,newsuffix=loc8_table(rendered[core.LEGACY],display)
    if prefix!=newprefix or suffix!=newsuffix or [k for k,_ in oldloc]!=[k for k,_ in newloc]:
        raise ValueError("Bytes of unrelated LOC8 languages changed.")
    english_loc=dict(sdf.read_loc8(source_payload[core.LEGACY])[1])
    changed=dict(newloc)
    for key,value in oldloc:
        if sdf.PSCRIPT.match(english_loc.get(key,value).lstrip()) and changed[key]!=value:
            raise ValueError(f"A technical LOC8 record changed: {key}.")
    if translation is not None:
        for name in assets:
            actual=({str(k):v for k,v in newloc} if name==core.LEGACY else sdf.texts(name,rendered[name]))
            if legacy_menu and name=="menus.locpack":
                import retold_font
                inverse=str.maketrans({v:k for k,v in retold_font.RENDER_ALIASES.items()})
                actual={k:v.translate(inverse) for k,v in actual.items()}
            if any(actual[k].rstrip(" ")!=v.rstrip(" ") for k,v in translation[name].items()):
                raise ValueError(f"A Turkish text record was lost: {name}.")
    for name,a in assets.items():
        before_layout=[len(f.stored) for f in sdf.frames(sdf.read_range(source,a),a.expanded)]
        after_layout=[len(f.stored) for f in sdf.frames(sdf.read_range(candidate,a),a.expanded)]
        if before_layout!=after_layout:
            raise ValueError(f"The compressed page boundaries changed in {name}.")
    allowed=list(assets.values())
    if bitmap_font:
        import retold_bitmap_patch
        allowed.extend(retold_bitmap_patch.verify(source,candidate))
    if native_menu_font:
        import retold_native_font
        allowed.append(retold_native_font.verify(source,candidate))
    if repair_font:
        import retold_font
        menus=retold_font.known_menu_assets(source)
        for font in menus:
            before=sdf.frames(sdf.read_range(source,font),font.expanded)
            after=sdf.frames(sdf.read_range(candidate,font),font.expanded)
            if [len(x.stored) for x in before]!=[len(x.stored) for x in after]:
                raise ValueError("A menu font resource was moved or reblocked.")
            retold_font.verify_font(b"".join(x.payload for x in before),b"".join(x.payload for x in after),legacy_menu)
            allowed.append(font)
        if legacy_menu:
            for font,metrics in zip(menus,retold_font.metric_assets(source)):
                base_font=b"".join(f.payload for f in
                        sdf.frames(sdf.read_range(source,font),font.expanded))
                before=sdf.frames(sdf.read_range(source,metrics),metrics.expanded)
                after=sdf.frames(sdf.read_range(candidate,metrics),metrics.expanded)
                if len(before)!=1 or len(after)!=1 or len(before[0].stored)!=len(after[0].stored):
                    raise ValueError("A glyph advances record was moved or reblocked.")
                if retold_font.replace_metrics(before[0].payload,base_font)!=after[0].payload:
                    raise ValueError("The expected Turkish glyph advances were changed.")
                allowed.append(metrics)
    verified={}
    for arc in sorted({a.archive for a in allowed}):
        clean=source/arc
        changed=candidate/arc
        length=clean.stat().st_size
        if changed.stat().st_size!=length:
            raise ValueError(f"Container length changed: {arc}.")
        with clean.open("rb") as a,changed.open("rb") as b:
            end=0
            for rec in sorted((x for x in allowed if x.archive==arc),key=lambda x:x.offset):
                if rec.offset<end:
                    raise ValueError("Host resources overlap.")
                sdf.compare_span(a,b,rec.offset-end)
                end=rec.offset+rec.packed
                a.seek(end);b.seek(end)
            sdf.compare_span(a,b,length-end)
        verified[arc]={"size":length,"original_sha256":sdf.sha256(clean),"patched_sha256":sdf.sha256(changed)}
    verified[sdf.TOC]={"original_sha256":sdf.sha256(source/sdf.TOC),"patched_sha256":sdf.sha256(candidate/sdf.TOC)}
    return verified

def build(source: Path, output: Path, locale: str, translations: dict[str,dict[str,str]],
          repair_font: bool=False, legacy_menu: bool=False, native_menu_font: bool=False,
          clean_ui_padding: bool=False, bitmap_font: bool=False) -> None:
    if sum((native_menu_font,repair_font,bitmap_font))>1:
        raise ValueError("Select only one menu font method.")
    if legacy_menu and not repair_font:
        raise ValueError("Legacy menu character encoding requires the menu font patch.")
    toc,assets,host,english=get_host(source,locale)
    if assets.keys()!=translations.keys():
        raise ValueError("Expected translations for the four English resources.")
    repaired={}
    reports={}
    for name,asset in assets.items():
        before=sdf.frames(sdf.read_range(source,asset),asset.expanded)
        if name==core.LEGACY:
            extras=0
            for early in (0,1200,1800,2400,4000,5000,7800):
                after=host_legacy(host[name],english[name],translations[name],SUPPORTED[locale][2],early)
                try:
                    packed=strict_pages(before,after)
                except ValueError:
                    continue
                break
            else:
                packed=aligned_legacy(before,host[name],english[name],translations[name],SUPPORTED[locale][2])
                after=b"".join(frame.payload for frame in sdf.frames(packed,asset.expanded))
        else:
            entries=translations[name]
            if legacy_menu and name=="menus.locpack":
                import retold_font
                denied=set(retold_font.RENDER_ALIASES.values())
                if any(ch.encode("utf-8") in payload for ch in denied for payload in (*host.values(),*english.values())):
                    raise ValueError("A menu character alias collides with an existing game text.")
                if any(any(ch in text for ch in denied) for text in entries.values()):
                    raise ValueError("A menu character alias collides with a translated text.")
                aliases=str.maketrans(retold_font.RENDER_ALIASES)
                entries={k:v.translate(aliases) for k,v in entries.items()}
            protect_ui=clean_ui_padding and name=="menus.locpack"
            after,extras=host_csv(host[name],english[name],entries,protect_ui)
            if protect_ui:
                actual=sdf.texts(name,after)
                for key,value in entries.items():
                    if (len(value)<45 or sdf.TOKENS.search(value)) and actual[key]!=value:
                        raise ValueError(f"Protected menu record received padding: {key}.")
            packed=strict_pages(before,after)
        if len(packed)!=asset.packed or b"".join(x.payload for x in sdf.frames(packed,asset.expanded))!=after:
            raise ValueError(f"Archive envelope failed re-reading: {name}.")
        repaired[name]=packed
        reports[name]={"archive":asset.archive,"offset":asset.offset,"size":asset.packed,"added_ids":extras,
                       "translated":len(translations[name]),"same_page_offsets":True}
        print(name,reports[name],flush=True)
    font_patches=[]
    if repair_font:
        import retold_font
        font_patches=retold_font.menu_replacements(source,legacy_menu)
    native_patch=None
    if native_menu_font:
        import retold_native_font
        native_patch=retold_native_font.replacement(source)
    bitmap_patches=[]
    if bitmap_font:
        import retold_bitmap_patch
        bitmap_patches=retold_bitmap_patch.replacement(source)
    sdf.ensure_new_folder(source,output)
    files={asset.archive for asset in assets.values()} | {asset.archive for asset,_ in font_patches}
    if native_patch:
        files.add(native_patch[0].archive)
    files.update(asset.archive for asset,_ in bitmap_patches)
    for file in [sdf.TOC,*sorted(files)]:
        shutil.copy2(source/file,output/file)
    for name,asset in assets.items():
        core.put(output,asset,repaired[name])
    for font,packed in font_patches:
        core.put(output,font,packed)
        reports[font.name]={"archive":font.archive,"offset":font.offset,"size":font.packed}
        if not font.name.endswith("metrics"):
            reports[font.name]["supported_characters"]=retold_font.TURKISH
    if native_patch:
        asset,packed=native_patch
        core.put(output,asset,packed)
        reports[asset.name]={"archive":asset.archive,"offset":asset.offset,"size":asset.packed,
                             "font":"Ubisoft Sans Regular"}
    for asset,packed in bitmap_patches:
        core.put(output,asset,packed)
    checked=verify(source,output,locale,translations,repair_font,legacy_menu,native_menu_font,bitmap_font)
    if bitmap_font:
        reports["Legacy bitmap font"]={"characters":"ĞğİıŞş","fixed_pages":len(bitmap_patches)}
    evidence={"archives":checked,"resources":reports,"host_locale":locale,"turkish_font":repair_font,
              "legacy_menu_characters":legacy_menu,"native_menu_font":native_menu_font,"bitmap_font":bitmap_font,
              "clean_ui_padding":clean_ui_padding,"locale_menu_label":SUPPORTED[locale][3],"game_runtime_test":"pending"}
    (output/"retold-audit.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("Identical TOC and byte-identical unmodified archive ranges.",flush=True)

def main() -> None:
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data",type=Path,default=sdf.GAME_DATA)
    cli.add_argument("--locale",choices=SUPPORTED,default="french")
    sub=cli.add_subparsers(dest="command",required=True)
    b=sub.add_parser("build")
    b.add_argument("translations",type=Path)
    b.add_argument("output",type=Path)
    b.add_argument("--turkish-font",action="store_true")
    b.add_argument("--legacy-menu-characters",action="store_true")
    b.add_argument("--native-menu-font",action="store_true")
    b.add_argument("--clean-ui-padding",action="store_true")
    b.add_argument("--bitmap-font",action="store_true")
    v=sub.add_parser("verify")
    v.add_argument("output",type=Path)
    v.add_argument("--turkish-font",action="store_true")
    v.add_argument("--legacy-menu-characters",action="store_true")
    v.add_argument("--native-menu-font",action="store_true")
    v.add_argument("--bitmap-font",action="store_true")
    a=cli.parse_args()
    if a.command=="build":
        build(a.data,a.output,a.locale,json.loads(a.translations.read_text(encoding="utf-8")),a.turkish_font,a.legacy_menu_characters,a.native_menu_font,a.clean_ui_padding,a.bitmap_font)
    else:
        print(json.dumps(verify(a.data,a.output,a.locale,repair_font=a.turkish_font,legacy_menu=a.legacy_menu_characters,native_menu_font=a.native_menu_font,bitmap_font=a.bitmap_font),indent=2))

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,OverflowError,struct.error,zstd.ZstdError,csv.Error) as exc:
        raise SystemExit(f"Error: {exc}") from exc

