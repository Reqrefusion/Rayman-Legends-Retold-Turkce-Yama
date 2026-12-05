"""Compare all Retold text records by ID with other retail localizations."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

import retold_sdf as sdf
import retold_slot as slot

LOCALES={"French":("french",1),"German":("german",3),"Spanish":("panish",4),
         "Italian":("italian",5),"Polish":("polish",10)}
GROUP_START=b"\x08english/s"
GROUP_END=b"traditionalchinese/s"


def locale_ranges(tree: bytes) -> dict[str,tuple[int,int]]:
    start=tree.index(GROUP_START)
    end=tree.index(GROUP_END,start)
    markers=list(re.compile(rb"[a-z]{5,}/s").finditer(tree,start,end+len(GROUP_END)))
    return {a[0][:-2].decode(): (a.start(),b.start()) for a,b in zip(markers,markers[1:])}


def locpack(data: Path, tree: bytes, start: int, end: int, name: str) -> dict[str,str]:
    asset=slot.locpack_asset(tree,name,start,end)
    payload=b"".join(frame.payload for frame in sdf.frames(sdf.read_range(data,asset),asset.expanded))
    return sdf.texts(name,payload)


def compare(data: Path, translations: dict[str,dict[str,str]]) -> tuple[dict,dict]:
    toc,_,resources=sdf.get_text_files(data)
    _,tree,_=sdf.decode_index(toc)
    ranges=locale_ranges(tree)
    report={}
    counts={}
    for name,payload in resources.items():
        source=sdf.texts(name,payload)
        if translations[name].keys()-source.keys():
            raise ValueError(f"Unknown text IDs in {name}.")
        references={}
        for language,(marker,number) in LOCALES.items():
            if name==slot.core.LEGACY:
                references[language]={str(key):value for key,value in slot.loc8_table(payload,number)[1]}
            else:
                references[language]=locpack(data,tree,*ranges[marker],name)
        entries={}
        flags_summary=Counter()
        for key,value in source.items():
            localized={lang:texts[key] for lang,texts in references.items() if key in texts}
            target=translations[name].get(key)
            flags=[]
            if target is None:
                flags.append("unchanged")
            else:
                try:
                    sdf.validate_text(value,target)
                except ValueError:
                    flags.append("format")
                text=sdf.TOKENS.sub("",target)
                prose=sdf.TOKENS.sub("",value).strip()
                if len(prose)>=45 and len(text.strip())<len(prose)*0.55:
                    flags.append("short")
                if re.search(r"[\u0400-\u052f\u0900-\u097f\ufffd]",text):
                    flags.append("unexpected-script")
                if re.search(r"\b(?:controller|gameplay|save slot|fullscreen|costume|rewards|unlock|keybind)\b",text,re.I):
                    flags.append("possible-english")
            flags_summary.update(flags)
            entries[key]={"English":value,**localized,"Turkish":target,"flags":flags}
        report[name]=entries
        counts[name]={"source_records":len(entries),"turkish_records":len(translations[name]),
                      "with_comparison":sum(any(lang in row for lang in LOCALES) for row in entries.values()),
                      "flags":dict(flags_summary)}
    return report,counts


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=sdf.GAME_DATA)
    parser.add_argument("translations",type=Path)
    parser.add_argument("report",type=Path)
    args=parser.parse_args()
    translations=json.loads(args.translations.read_text(encoding="utf-8"))
    report,counts=compare(args.data,translations)
    args.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(counts,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
