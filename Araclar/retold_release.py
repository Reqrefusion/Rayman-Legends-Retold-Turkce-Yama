"""Create reversible archive deltas from known-clean and patched game files."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from struct import pack, Struct

import retold_phoenix

ARCHIVES = (
    "sdf-A-0010.sdfdata", "sdf-A-0011.sdfdata", "sdf-A-0013.sdfdata",
    "sdf-A-0068.sdfdata", "sdf-A-0069.sdfdata", "sdf-A-0070.sdfdata",
    "sdf.sdftoc",
)
BLOCK_SIZE = 65536
HEADER = Struct("<8sQQI")
MAGIC = b"RETOLD01"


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


def build(originals: Path, game_data: Path, destination: Path, build_id: str) -> None:
    try:
        report = retold_phoenix.audit(game_data)
    except ValueError as error:
        raise ValueError("The patched archive index cannot read the Phoenix fonts.") from error
    slug_fonts = {
        name: font for name, font in report["fonts"].items()
        if font["format"] == "Slug 7.20"
    }
    if len(slug_fonts) != 4 or any(font["missing_turkish"] for font in slug_fonts.values()):
        raise ValueError("The release requires four Phoenix fonts with all Turkish letters.")
    destination.mkdir(parents=True, exist_ok=True)
    files = [make_delta(originals / name, game_data / name, destination / (name + ".delta"))
             for name in ARCHIVES]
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
    args = cli.parse_args()
    build(args.originals, args.patched, args.destination, args.build_id)


if __name__ == "__main__":
    main()
