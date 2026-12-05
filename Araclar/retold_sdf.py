"""Extract and rebuild Retold text from fixed-size Snowdrop SDF records."""
from __future__ import annotations

import argparse
from collections import Counter
from compression import zstd
import csv
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import struct
import zlib

BUILD_TAG=b"WEST+\0\0\0"
ARCHIVE_TAG=b"BERG+\0\0\0"
ZSTD_TAG=b"\x28\xb5\x2f\xfd"
GAME_DATA=Path(r"C:\Program Files (x86)\Steam\steamapps\common\Rayman Legends Retold\steambot\sdf\pc\data")
TOC="sdf.sdftoc"
ASSETS={
    "menus.locpack":(b"menus.locpackB",True),
    "subtitles.locpack":(b"\x08.locpackB",True),
    "subtitles_nocc.locpack":(b"_nocc.locpackB",True),
    "localisation.loc8":(b"enginedata/localisation/localis\x0aation.loc8B",False),
}
TOKENS=re.compile(r"\[(?:/|NewPlayer|NewController|Minus Button Link|Network account ID|Tbd|WakingUp Animations)\]|"
                  r"\[(?:/?[A-Z][A-Z_0-9]*|/?[A-Za-z]+:[^\[\]\r\n]*)\]|"
                  r"</?[A-Za-z][^<>\r\n]{0,300}>|&lt;/?[A-Za-z][^\r\n]{0,300}?&gt;|"
                  r"\{[^\{\}\r\n]{1,100}\}|%\([A-Za-z_][A-Za-z_0-9]*\)[A-Za-z]|"
                  r"%[0-9+.\-]*[sdiuf]|(?<!\w)\([0-9]+\)|https?://[^ \r\n<>]+|\\[nrt]")
PSCRIPT=re.compile(r"^(?:do not translate\b|.*\[Japanese specific text do not translate\]|"
                   r".*\[/\]_abcdefghijklmnopqrstuvwxyz|.*\bPLACEHOLDER\s*$)",re.I|re.S)

@dataclass(frozen=True)
class Asset:
    name: str
    archive: str
    offset: int
    packed: int
    expanded: int
    size_field: tuple[int,int]
    offset_field: tuple[int,int]

@dataclass(frozen=True)
class Frame:
    stored: bytes
    payload: bytes

def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def unprefix_csv(data: bytes) -> list[list[str]]:
    # Retail locpacks use CR CR LF between records and also contain ordinary CR LF in quoted text.
    records=csv.reader(io.StringIO(data.decode("utf-8").replace("\r\r\n","\n"),newline=""))
    rows=list(records)
    if len(rows)<2 or int(rows[1][0])!=len(rows)-2:
        raise ValueError("LOC row count is invalid.")
    width=len(rows[1])
    if any(len(row)!=width for row in rows[2:]):
        raise ValueError("LOC row width is invalid.")
    return rows

def make_csv_rows(rows: list[list[str]]) -> list[bytes]:
    buffer=io.StringIO(newline="")
    writer=csv.writer(buffer,lineterminator="\r\r\n")
    segments=[]
    for row in rows:
        writer.writerow(row)
        segments.append(buffer.getvalue().encode("utf-8"))
        buffer.seek(0)
        buffer.truncate()
    return segments

def read_loc8(data: bytes) -> tuple[bytes, list[tuple[int,str]], bytes]:
    languages,language,count=struct.unpack_from(">III",data)
    if not languages or language!=0:
        raise ValueError("English is not the first LOC8 table.")
    cursor=12
    rows=[]
    for _ in range(count):
        key,n=struct.unpack_from(">II",data,cursor)
        cursor+=8
        stop=cursor+n
        if stop>len(data):
            raise ValueError("LOC8 string length exceeds the record.")
        rows.append((key,data[cursor:stop].decode("utf-8")))
        cursor=stop
    return data[:12],rows,data[cursor:]

def make_loc8(header: bytes, rows: list[tuple[int,str]], tail: bytes) -> bytes:
    result=bytearray(header)
    for key,value in rows:
        text=value.encode("utf-8")
        result.extend(struct.pack(">II",key,len(text)))
        result.extend(text)
    return bytes(result)+tail

def texts(name: str,raw: bytes) -> dict[str,str]:
    pairs=([(str(k),v) for k,v in read_loc8(raw)[1]] if name.endswith(".loc8")
           else [(r[0],r[-1]) for r in unprefix_csv(raw)[2:]])
    result=dict(pairs)
    if len(result)!=len(pairs):
        raise ValueError(f"Duplicate text IDs in {name}.")
    return result

def validate_text(before: str, after: str) -> None:
    if (PSCRIPT.match(before.lstrip()) and after!=before) or "\0" in after:
        raise ValueError("Technical record or NUL was modified.")
    old=Counter(TOKENS.findall(before))
    new=Counter(TOKENS.findall(after))
    if old!=new:
        raise ValueError(f"Named tags or placeholders changed: {old-new}, {new-old}")
    old_tags=[x for x in TOKENS.findall(before) if x.startswith(("<","&lt;","[/")) or x in ("[HIGHLIGHT]","[MapBegin]","[MapEnd]")]
    new_tags=[x for x in TOKENS.findall(after) if x.startswith(("<","&lt;","[/")) or x in ("[HIGHLIGHT]","[MapBegin]","[MapEnd]")]
    if old_tags!=new_tags:
        raise ValueError("The order of formatting tags changed.")

def decode_index(whole: bytes) -> tuple[bytes, bytes, bytes]:
    if whole[:8]!=BUILD_TAG or whole[-48:-40]!=b"massive\0":
        raise ValueError("Unsupported SDF retail index.")
    expanded,packed=struct.unpack_from("<II",whole,8)
    if packed>len(whole)-64 or expanded>256_000_000:
        raise ValueError("SDF index lengths exceed bounds.")
    start=len(whole)-48-packed
    decoder=zlib.decompressobj()
    tree=decoder.decompress(memoryview(whole)[start:-48],max_length=expanded+1)
    if not decoder.eof or decoder.unused_data or len(tree)!=expanded:
        raise ValueError("SDF index could not be verified.")
    return whole[:start],tree,whole[-48:]

def catalog(data: Path) -> tuple[bytes, dict[str,Asset]]:
    whole=(data/TOC).read_bytes()
    _,tree,_=decode_index(whole)
    begin=tree.index(b"\x08english/s")
    end=tree.index(b"\x07french/s",begin)
    assets={}
    for name,(key,english) in ASSETS.items():
        low,high=(begin,end) if english else (0,len(tree))
        first=tree.index(key,low,high)
        if tree.find(key,first+len(key),high)!=-1:
            raise ValueError(f"Ambiguous index entry for {name}.")
        start=first+len(key)
        flags=tree[start+5]
        if tree[start+4]!=0 or not flags&0x20:
            raise ValueError(f"Unexpected SDF metadata for {name}.")
        raw_width=(flags&3)+1
        off_width=(flags>>2)&7
        cursor=start+6
        raw_size=int.from_bytes(tree[cursor:cursor+raw_width],"little")
        cursor+=raw_width
        if tree[cursor]!=0x13 or not off_width:
            raise ValueError(f"Unexpected SDF compression record for {name}.")
        size_width=tree[cursor+1]
        cursor+=2
        size_field=(cursor,size_width)
        stored_size=int.from_bytes(tree[cursor:cursor+size_width],"little")
        cursor+=size_width
        offset_field=(cursor,off_width)
        offset=int.from_bytes(tree[cursor:cursor+off_width],"little")
        cursor+=off_width
        archive_no=int.from_bytes(tree[cursor:cursor+2],"little")
        if not 0<stored_size<=raw_size<=20_000_000 or not 8<=offset or not 0<=archive_no<1000:
            raise ValueError(f"Out-of-range SDF archive entry for {name}.")
        archive=f"sdf-A-{archive_no:04d}.sdfdata"
        assets[name]=Asset(name,archive,offset,stored_size,raw_size,size_field,offset_field)
    return whole,assets

def read_range(data: Path, asset: Asset) -> bytes:
    with (data/asset.archive).open("rb") as f:
        if f.read(8)!=ARCHIVE_TAG:
            raise ValueError(f"Unexpected archive format for {asset.archive}.")
        f.seek(asset.offset)
        found=f.read(asset.packed)
    if len(found)!=asset.packed:
        raise ValueError(f"Archive extent is short for {asset.name}.")
    return found

def frames(stored: bytes, expanded: int) -> list[Frame]:
    remaining=stored
    result=[]
    remain_raw=expanded
    while remaining:
        if not remaining.startswith(ZSTD_TAG) or remain_raw<=0:
            raise ValueError("Unexpected frame layout.")
        d=zstd.ZstdDecompressor()
        raw=d.decompress(remaining,max_length=min(65536,remain_raw)+1)
        if not d.eof or len(raw)!=min(65536,remain_raw):
            raise ValueError("Unexpected Snowdrop page size.")
        used=len(remaining)-len(d.unused_data)
        result.append(Frame(remaining[:used],raw))
        remaining=d.unused_data
        remain_raw-=len(raw)
    if remain_raw:
        raise ValueError("Archive does not cover the promised output length.")
    return result

def last_block(frame: bytes) -> tuple[int,int]:
    if not frame.startswith(ZSTD_TAG):
        raise ValueError("Bad Zstandard frame signature.")
    flag=frame[4]
    single=bool(flag&0x20)
    size_bytes=(int(single),2,4,8)[flag>>6]
    dict_bytes=(0,1,2,4)[flag&3]
    cursor=5+int(not single)+size_bytes+dict_bytes
    stop=len(frame)-(4 if flag&4 else 0)
    while cursor+3<=stop:
        bits=int.from_bytes(frame[cursor:cursor+3],"little")
        typ=(bits>>1)&3
        if typ==3:
            raise ValueError("Reserved Zstandard block type.")
        end=cursor+3+(1 if typ==1 else bits>>3)
        if bits&1:
            if end!=stop:
                raise ValueError("Zstandard final block outside frame.")
            return cursor,end
        cursor=end
    raise ValueError("Zstandard frame has no final block.")

def pad_frame(frame: bytes, size: int) -> bytes | None:
    delta=size-len(frame)
    if delta==0:
        return frame
    if delta<3 or delta==5:
        return None
    # Empty raw blocks cost three bytes. Empty RLE blocks cost four.
    rle=delta%3
    raw=(delta-4*rle)//3
    if raw<0:
        return None
    lead,at=last_block(frame)
    padding=bytearray(b"\0\0\0"*raw+b"\x02\0\0\0"*rle)
    padding[len(padding)-(4 if rle else 3)]|=1
    return frame[:lead]+bytes((frame[lead]&0xfe,))+frame[lead+1:at]+padding+frame[at:]

def fit_frame(page: bytes, original: Frame) -> bytes:
    if page==original.payload:
        return original.stored
    size=len(original.stored)
    smallest=1<<30
    p=zstd.CompressionParameter
    trials=[{p.compression_level:lv} for lv in (12,15,17,19,22,9,3)]
    trials+=[{p.compression_level:19,p.min_match:mm,p.target_length:tl}
             for mm in (3,4,5) for tl in (48,96,192,512)]
    for options in trials:
        packed=zstd.compress(page,options=options)
        smallest=min(smallest,len(packed))
        if packed[4]!=original.stored[4]:
            continue
        result=pad_frame(packed,size)
        if result is not None:
            if frames(result,len(page))[0].payload!=page:
                raise ValueError("Padded frame failed verification.")
            return result
    raise ValueError(f"Zstandard page requires {smallest} bytes but space is {size}.")

def get_text_files(data: Path) -> tuple[bytes,dict[str,Asset],dict[str,bytes]]:
    whole,assets=catalog(data)
    content={}
    for name,asset in assets.items():
        content[name]=b"".join(fr.payload for fr in frames(read_range(data,asset),asset.expanded))
    return whole,assets,content

def massage_size(name: str, source: bytes, patch: dict[str,str], flexible_csv: bool=False) -> tuple[bytes,int]:
    orig=texts(name,source)
    if not patch:
        return source,0
    if patch.keys()-orig.keys():
        raise ValueError(f"Unknown IDs in {name}.")
    for key,value in patch.items():
        if not isinstance(value,str):
            raise ValueError(f"Non-text translation for {name}:{key}.")
        try:
            validate_text(orig[key],value)
        except ValueError as exc:
            raise ValueError(f"{name}:{key}: {exc}") from exc
    if name.endswith(".loc8"):
        header,base,tail=read_loc8(source)
        translated=[(k,patch.get(str(k),value)) for k,value in base]
        result=make_loc8(header,translated,tail)
        needed=len(source)-len(result)
        if needed<0:
            raise ValueError(f"{name}: shorten by at least {-needed} bytes.")
        if needed:
            for row in range(len(base)-1,-1,-1):
                key,value=base[row]
                if value=="ENTER_TEXT_HERE" and str(key) not in patch:
                    amount=min(96,needed)
                    translated[row]=(key,value+" "*amount)
                    needed-=amount
                    if needed==0:
                        break
            if needed:
                raise ValueError(f"No unused LOC8 placeholder to pad {needed} bytes.")
            result=make_loc8(header,translated,tail)
        assert len(result)==len(source)
        return result,0
    rows=unprefix_csv(source)
    available=[]
    for i,row in enumerate(rows[2:],2):
        if row[-1] in ("ENTER_TEXT_HERE","PLACEHOLDER","") and row[0] not in patch:
            available.append(i)
        row[-1]=patch.get(row[0],row[-1])
    segments=make_csv_rows(rows)
    difference=sum(map(len,segments))-len(source)
    shortened=0
    if flexible_csv and difference>0:
        if difference>2*(len(segments)-2):
            raise ValueError(f"{name}: shorten by at least {difference-2*(len(segments)-2)} bytes.")
        for i in range(2,len(segments)):
            if i in available:
                continue
            segments[i]=segments[i][:-3]+b"\n"
            difference-=2
            shortened+=1
    if difference>0:
        raise ValueError(f"{name}: shorten by at least {difference} bytes.")
    if difference<0:
        if not available:
            raise ValueError(f"{name}: no unused placeholder available for {-difference} padding bytes.")
        for target in reversed(available):
            amount=min(512,-difference)
            rows[target][-1]+=" "*amount
            segments[target]=make_csv_rows([rows[target]])[0]
            difference+=amount
            if difference==0:
                break
        if difference:
            raise ValueError(f"{name}: unused rows cannot accommodate {-difference} padding bytes.")
    content=b"".join(segments)
    if len(content)!=len(source) or unprefix_csv(content)!=rows:
        raise ValueError(f"{name}: CSV sizing round trip failed.")
    return content,shortened

def ensure_new_folder(data: Path, output: Path) -> None:
    source=data.resolve()
    target=output.resolve()
    if target==source or source in target.parents:
        raise ValueError("Output cannot be the source game directory or a child of it.")
    output.mkdir(parents=True,exist_ok=False)

def build(data: Path, output: Path, translations: dict, flexible_csv: bool) -> None:
    toc,assets,raw=get_text_files(data)
    if translations.keys()!=assets.keys():
        raise ValueError("Expected translations for all four English text resources.")
    packed={}
    meta={}
    new_text={}
    for name,asset in assets.items():
        new_text[name],nlines=massage_size(name,raw[name],translations[name],flexible_csv)
        old_frames=frames(read_range(data,asset),asset.expanded)
        patched=[]
        page_meta=[]
        cursor=0
        for i,old_frame in enumerate(old_frames):
            chunk=new_text[name][cursor:cursor+len(old_frame.payload)]
            cursor+=len(chunk)
            try:
                patched.append(fit_frame(chunk,old_frame))
            except ValueError as exc:
                raise ValueError(f"{name}, page {i+1}: {exc}") from exc
            page_meta.append({"raw":len(chunk),"stored":len(patched[-1]),"changed":patched[-1]!=old_frame.stored})
        packed[name]=b"".join(patched)
        if len(packed[name])!=asset.packed:
            raise ValueError("Archive extent would change.")
        meta[name]={"archive":asset.archive,"offset":asset.offset,"raw":asset.expanded,
                    "stored":asset.packed,"record_terminators_changed":nlines,"pages":page_meta}
        print(f"{name}: verified {len(old_frames)} fixed-size Zstandard pages.",flush=True)
    ensure_new_folder(data,output)
    archives=sorted({asset.archive for asset in assets.values()})
    for file in [TOC,*archives]:
        shutil.copy2(data/file,output/file)
    for name,asset in assets.items():
        with (output/asset.archive).open("r+b") as f:
            f.seek(asset.offset)
            f.write(packed[name])
    updated,_,verification=get_text_files(output)
    if updated!=toc or verification!=new_text:
        raise ValueError("Output did not pass byte-level rereading.")
    report={"index_sha256":sha256(data/TOC),"assets":meta,
            "archives":verify(data,output),"changes":sum(map(len,translations.values()))}
    (output/"retold-audit.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def compare_span(a,b,amount: int) -> None:
    while amount:
        chunk=min(amount,1024*1024)
        old,new=a.read(chunk),b.read(chunk)
        if len(old)!=chunk or old!=new:
            raise ValueError(f"Unexpected change outside a text extent at {a.tell()-len(old)}.")
        amount-=chunk

def verify(source: Path, patched: Path) -> dict:
    toc,items=catalog(source)
    if (patched/TOC).read_bytes()!=toc:
        raise ValueError("TOC was modified.")
    result={}
    for filename in sorted({asset.archive for asset in items.values()}):
        x=source/filename
        y=patched/filename
        expected_size=x.stat().st_size
        if y.stat().st_size!=expected_size:
            raise ValueError(f"Archive size changed: {filename}")
        with x.open("rb") as xf,y.open("rb") as yf:
            for a in sorted((v for v in items.values() if v.archive==filename),key=lambda v:v.offset):
                distance=a.offset-xf.tell()
                if distance<0:
                    raise ValueError("Text extents overlap.")
                compare_span(xf,yf,distance)
                original,patched_range=xf.read(a.packed),yf.read(a.packed)
                older,newer=frames(original,a.expanded),frames(patched_range,a.expanded)
                if [len(x.stored) for x in older]!=[len(x.stored) for x in newer]:
                    raise ValueError(f"Compressed page boundary shifted in {a.name}.")
            compare_span(xf,yf,expected_size-xf.tell())
        result[filename]={"bytes":expected_size,"original_sha256":sha256(x),"patched_sha256":sha256(y)}
    return result

def main() -> None:
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data",type=Path,default=GAME_DATA)
    commands=cli.add_subparsers(dest="command",required=True)
    commands.add_parser("inspect")
    extract=commands.add_parser("extract")
    extract.add_argument("output",type=Path)
    build_cmd=commands.add_parser("build")
    build_cmd.add_argument("translations",type=Path)
    build_cmd.add_argument("output",type=Path)
    build_cmd.add_argument("--flexible-csv",action="store_true")
    check=commands.add_parser("verify")
    check.add_argument("patched",type=Path)
    args=cli.parse_args()
    if args.command=="inspect":
        _,result,payload=get_text_files(args.data)
        for k,a in result.items():
            print(f"{k}: {len(texts(k,payload[k]))} entries, {a.archive}@{a.offset}, {a.packed}/{a.expanded} bytes")
    elif args.command=="extract":
        _,_,payload=get_text_files(args.data)
        ensure_new_folder(args.data,args.output)
        for name,data in payload.items():
            (args.output/name).write_bytes(data)
        (args.output/"english.json").write_text(
            json.dumps({name:texts(name,payload[name]) for name in payload},ensure_ascii=False,indent=2)+"\n",
            encoding="utf-8")
    elif args.command=="build":
        translations=json.loads(args.translations.read_text(encoding="utf-8"))
        build(args.data,args.output,translations,args.flexible_csv)
    else:
        print(json.dumps(verify(args.data,args.patched),indent=2))

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,OverflowError,zlib.error,zstd.ZstdError) as exc:
        raise SystemExit(f"Error: {exc}") from exc

