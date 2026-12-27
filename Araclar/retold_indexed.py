"""Build localization with indexed compressed page lengths, preserving asset offsets."""
from __future__ import annotations
import argparse
from collections import defaultdict
from pathlib import Path
import shutil

import retold_sdf as sdf
import retold_slot as slot
import retold_bitmap_patch as bitmap
import retold_phoenix_package as phoenix_package
from ceviri_kontrol import read_translation
from retold_release import verify_release_text, verify_fonts


def pad_translation(values, extra, eligible):
    if extra < 0:
        raise ValueError(f"Translated resource exceeds the original expanded extent by {-extra} bytes.")
    if not extra:
        return
    if not eligible:
        raise ValueError("No eligible translated text cells to preserve the expanded extent.")
    per, left = divmod(extra, len(eligible))
    if per > 32:
        raise ValueError("Excessive translated text padding.")
    for n, i in enumerate(eligible):
        values[i] += " " * (per + (n < left))


def eligible_text(value):
    return bool(value) and value not in ("ENTER_TEXT_HERE", "PLACEHOLDER", "[Tbd]", "TBD") and "\r" not in value and "\n" not in value and not sdf.PSCRIPT.match(value.lstrip())


def csv_payload(host, english, changes, protect_ui):
    rows = sdf.unprefix_csv(host)
    original = sdf.unprefix_csv(english)
    source = {row[0]: row for row in original[2:]}
    slot.verify_placeholders({key: row[-1] for key, row in source.items()}, changes)
    known = {row[0] for row in rows[2:]}
    rows.extend(sorted((source[key].copy() for key in changes.keys() - known), key=lambda row: row[0]))
    rows[1][0] = str(len(rows)-2)
    values = [changes.get(row[0], row[-1]) for row in rows[2:]]
    for i, value in enumerate(values, 2):
        rows[i][-1] = value
    extra = len(host) - sum(map(len, sdf.make_csv_rows(rows)))
    eligible = [i for i, row in enumerate(rows[2:]) if row[0] in changes and eligible_text(values[i])
                and (not protect_ui or (len(values[i]) >= 45 and not sdf.TOKENS.search(values[i])))]
    pad_translation(values, extra, eligible)
    for i,value in enumerate(values,2):
        rows[i][-1] = value
    result = b"".join(sdf.make_csv_rows(rows))
    if len(result) != len(host) or sdf.unprefix_csv(result) != rows:
        raise ValueError("LOC CSV expanded extent or round trip mismatch.")
    old = {row[0]: row[-1] for row in sdf.unprefix_csv(host)[2:]}
    assert all(row[-1] == old[row[0]] for row in rows[2:] if row[0] not in changes)
    return result


def loc8_payload(host, english, changes, locale):
    prefix, rows, tail, values = slot.legacy_values(host, english, changes, locale)
    extra = sum(len(value.encode("utf-8")) for _, value in rows) - sum(len(value.encode("utf-8")) for value in values)
    eligible = [i for i, (key, _) in enumerate(rows) if str(key) in changes and eligible_text(values[i])]
    pad_translation(values, extra, eligible)
    result = sdf.make_loc8(prefix, [(key, value) for (key, _), value in zip(rows, values)], tail)
    before, reread, after = slot.loc8_table(result, locale)
    assert len(result) == len(host) and (before, after) == (prefix, tail)
    assert reread == [(key, value) for (key, _), value in zip(rows, values)]
    return result


def build(source: Path, destination: Path, translation: Path, prepared: Path, compact: Path, charsets: Path):
    source, destination = source.resolve(), destination.resolve()
    sdf.ensure_new_folder(source, destination)
    # Never replace an existing folder, nor the original archive tree.
    if any(destination.iterdir()):
        raise ValueError("Output folder must be empty.")
    translations = read_translation(translation)
    header, tree, footer = sdf.decode_index((source / sdf.TOC).read_bytes())
    _, assets, host, english = slot.get_host(source, "french")
    members = phoenix_package.load_members(source, tree, prepared, compact, charsets)
    for name, asset in assets.items():
        raw = (loc8_payload(host[name], english[name], translations[name], slot.SUPPORTED["french"][2])
               if name == slot.core.LEGACY else csv_payload(host[name], english[name], translations[name], name == "menus.locpack"))
        before = tuple(sdf.frames(sdf.read_range(source, asset), asset.expanded))
        packed = phoenix_package.compress(raw, before)
        if sum(map(len, packed)) > asset.packed:
            raise ValueError(f"Compressed asset exceeds its original extent: {name}")
        members.append(phoenix_package.Member(name, asset, before, raw, packed, phoenix_package.frame_table(tree, asset, before), "indexed"))
    revised = bytearray(tree)
    edits = defaultdict(list)
    tree_spans = []
    for member in members:
        asset = member.asset
        packed = b"".join(member.packed)
        assert len(packed) <= asset.packed
        assert b"".join(page.payload for page in sdf.frames(packed, asset.expanded)) == member.raw
        position, width = asset.size_field
        revised[position:position+width] = len(packed).to_bytes(width, "little")
        tree_spans.append((position, position+width))
        if member.page_field is not None:
            data = b"".join(len(page).to_bytes(2,"little") for page in member.packed)
            position = member.page_field
            revised[position:position+len(data)] = data
            tree_spans.append((position,position+len(data)))
        edits[asset.archive].append((asset.offset, packed, member.name))
    for asset, packed in bitmap.replacement(source):
        edits[asset.archive].append((asset.offset, packed, asset.name))
    cursor=0
    for lo,hi in sorted(tree_spans):
        assert lo >= cursor and revised[cursor:lo] == tree[cursor:lo]
        cursor=hi
    assert revised[cursor:] == tree[cursor:]
    for name, spans in edits.items():
        spans.sort()
        path = source/name
        target = destination/name
        shutil.copy2(path,target)
        with target.open("r+b") as f:
            cursor=0
            for offset,data,label in spans:
                assert offset>=cursor and offset+len(data)<=path.stat().st_size
                f.seek(offset); f.write(data); cursor=offset+len(data)
        assert target.stat().st_size==path.stat().st_size
        with path.open("rb") as old,target.open("rb") as new:
            cursor=0
            for offset,data,label in spans:
                sdf.compare_span(old,new,offset-cursor)
                assert new.read(len(data))==data
                old.seek(len(data),1)
                cursor=offset+len(data)
            sdf.compare_span(old,new,path.stat().st_size-cursor)
        print("Verified unchanged bytes outside",name,len(spans),"patch ranges",flush=True)
    (destination/sdf.TOC).write_bytes(phoenix_package.pack_index(header,revised,footer))
    _,tree2,footer2=sdf.decode_index((destination/sdf.TOC).read_bytes())
    assert tree2==revised and footer2==footer
    _,mapped,_,_=slot.get_host(destination,"french")
    font_paths={m.asset.name for m in members if m.name not in mapped}
    font_assets=phoenix_package.index.locate(destination,font_paths)
    for m in members:
        a=mapped.get(m.name) or font_assets[m.asset.name]
        assert a.archive==m.asset.archive and a.offset==m.asset.offset and a.expanded==m.asset.expanded
        pages=tuple(sdf.frames(sdf.read_range(destination,a),a.expanded))
        assert tuple(page.stored for page in pages)==m.packed and b"".join(page.payload for page in pages)==m.raw
        assert phoenix_package.frame_table(tree2,a,pages)==m.page_field
    verify_fonts(destination)
    count, tbd=verify_release_text(source,destination,translations)
    print("Verified",count,"translation records, stock TBD:",tbd,flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("translation",type=Path)
    parser.add_argument("--prepared",type=Path,required=True)
    parser.add_argument("--compact",type=Path,required=True)
    parser.add_argument("--charsets",type=Path,required=True)
    a=parser.parse_args()
    build(a.source,a.destination,a.translation,a.prepared,a.compact,a.charsets)


if __name__ == "__main__":
    main()
