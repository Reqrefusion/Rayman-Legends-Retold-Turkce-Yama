"""Create reversible archive deltas from known-clean and patched game files."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from struct import pack, Struct

from ceviri_kontrol import read_translation, validate_translation
import retold_phoenix
from retold_phoenix_package import frame_table
import retold_sdf as sdf
import retold_slot as slot

ARCHIVES = (
    "sdf-A-0010.sdfdata", "sdf-A-0011.sdfdata", "sdf-A-0013.sdfdata",
    "sdf-A-0068.sdfdata", "sdf-A-0069.sdfdata", "sdf-A-0070.sdfdata",
    "sdf.sdftoc",
)
ARCHIVES_BY_BUILD = {
    "26720422": ARCHIVES,
    "26941194": (*ARCHIVES[:3], "sdf-A-0071.sdfdata", "sdf-A-0072.sdfdata", "sdf-A-0073.sdfdata", "sdf.sdftoc"),
    "27387622": (*ARCHIVES[:3], "sdf-A-0071.sdfdata", "sdf-A-0072.sdfdata", "sdf-A-0073.sdfdata", "sdf.sdftoc"),
}
BLOCK_SIZE = 65536
HEADER = Struct("<8sQQI")
MAGIC = b"RETOLD01"
DEFAULT_TRANSLATION = Path(__file__).resolve().parents[1] / "Ceviri" / "turkce.json"


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def make_delta(original: Path, patched: Path, destination: Path) -> dict:
    original_size = original.stat().st_size
    patched_size = patched.stat().st_size
    count = 0
    with original.open("rb") as old, patched.open("rb") as new, destination.open("w+b") as delta:
        delta.write(HEADER.pack(MAGIC, original_size, patched_size, 0))
        for offset in range(0, max(original_size, patched_size), BLOCK_SIZE):
            before, after = old.read(BLOCK_SIZE), new.read(BLOCK_SIZE)
            if before == after:
                continue
            width = max(len(before), len(after))
            diff = (int.from_bytes(before, "little") ^ int.from_bytes(after, "little")).to_bytes(width, "little")
            leading = width - len(diff.lstrip(b"\0"))
            body = diff[leading:].rstrip(b"\0")
            if body:
                delta.write(pack("<QI", offset + leading, len(body)))
                delta.write(body)
                count += 1
        delta.seek(0)
        delta.write(HEADER.pack(MAGIC, original_size, patched_size, count))
    return {
        "name": original.name,
        "source_bytes": original_size,
        "patched_bytes": patched_size,
        "source_sha256": sha256(original),
        "patched_sha256": sha256(patched),
        "delta_sha256": sha256(destination),
    }


def verify_fonts(game_data: Path) -> None:
    report = retold_phoenix.audit(game_data)
    fonts = [font for font in report["fonts"].values() if font["format"] == "Slug 7.20"]
    if len(fonts) != 4 or any(font["missing_turkish"] for font in fonts):
        raise ValueError("Dört Phoenix yazı tipinde de ĞğİıŞş harfleri bulunmalı.")
    _, tree, _ = sdf.decode_index((game_data / sdf.TOC).read_bytes())
    entries = retold_phoenix.index.locate(game_data, {font["path"] for font in fonts})
    for asset in entries.values():
        frames = sdf.frames(sdf.read_range(game_data, asset), asset.expanded)
        frame_table(tree, asset, frames)


def normalized_text(value: str) -> str:
    return re.sub(r"\r+\n", "\n", value).rstrip(" ")


def verify_release_text(originals: Path, game_data: Path, translations: dict[str, dict[str, str]]) -> tuple[int, int]:
    _, _, english = sdf.get_text_files(originals)
    checked = validate_translation(translations, english)
    _, _, packed, _ = slot.get_host(game_data, "french")
    legacy = slot.core.LEGACY
    locale = slot.SUPPORTED["french"][2]
    old_prefix, _, old_suffix = slot.loc8_table(english[legacy], locale)
    prefix, rows, suffix = slot.loc8_table(packed[legacy], locale)
    if (prefix, suffix) != (old_prefix, old_suffix):
        raise ValueError("Fransızca dil yuvasının dışındaki LOC8 verisi değişmiş.")

    stock_tbd = 0
    for name, expected in translations.items():
        source = sdf.texts(name, english[name])
        actual = {str(key): value for key, value in rows} if name == legacy else sdf.texts(name, packed[name])
        for key, value in expected.items():
            stored = actual.get(key)
            if stored is not None:
                before, after = normalized_text(value), normalized_text(stored)
                if before == after:
                    continue
                if name == legacy and after == source[key] == "TBD":
                    stock_tbd += 1
                    continue
                if sdf.PSCRIPT.match(source[key].lstrip()) and re.sub(r" +", " ", before) == re.sub(r" +", " ", after):
                    continue
            raise ValueError(f"Çeviri JSON'u arşivdeki metinle eşleşmiyor. {name} / {key}")
    return checked, stock_tbd


def build(originals: Path, game_data: Path, destination: Path, build_id: str,
          translation: Path = DEFAULT_TRANSLATION) -> None:
    archives = ARCHIVES_BY_BUILD.get(build_id)
    if archives is None:
        raise ValueError(f"Steam derlemesi için arşiv listesi tanımlı değil. {build_id}")
    translations = read_translation(translation)
    try:
        verify_fonts(game_data)
    except (OSError, ValueError) as error:
        raise ValueError(f"Yazı tipi arşivlerini ve yamalı sdf.sdftoc dizinini birlikte doğrula. {error}") from error
    checked, stock_tbd = verify_release_text(originals, game_data, translations)
    print(f"{checked} çeviri kaydı denetlendi. Kaynakta bırakılan LOC8 TBD kaydı: {stock_tbd}.")
    destination.mkdir(parents=True, exist_ok=True)
    files = [make_delta(originals / name, game_data / name, destination / (name + ".delta"))
             for name in archives]
    manifest = {"schema": 1, "steam_app_id": "4084710", "steam_build_id": build_id,
                "language": "Français", "files": files}
    (destination / "surum.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("originals", type=Path)
    cli.add_argument("patched", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--build-id", required=True)
    cli.add_argument("--translation", type=Path, default=DEFAULT_TRANSLATION)
    args = cli.parse_args()
    build(args.originals, args.patched, args.destination, args.build_id, args.translation)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
