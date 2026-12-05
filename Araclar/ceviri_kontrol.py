"""Validate editable Turkish strings against the English entries in the user's game."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import retold_sdf as sdf


def unique_keys(pairs):
    items = {}
    for key, value in pairs:
        if key in items:
            raise ValueError(f"Yinelenen metin kimliği veya dosya adı: {key}")
        items[key] = value
    return items


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("translation", type=Path)
    parser.add_argument("--data", type=Path, default=sdf.GAME_DATA)
    args = parser.parse_args()
    translations = json.loads(args.translation.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    _, _, resources = sdf.get_text_files(args.data)
    if not isinstance(translations, dict) or translations.keys() != resources.keys():
        raise SystemExit("Çeviri dosyası dört kaynak metin tablosunu içermeli.")

    errors, count = [], 0
    for name, raw in resources.items():
        source = sdf.texts(name, raw)
        for key, value in translations[name].items():
            count += 1
            if key not in source or not isinstance(value, str):
                errors.append(f"{name} / {key} / Bilinmeyen kimlik veya geçersiz metin")
                continue
            try:
                sdf.validate_text(source[key], value)
            except ValueError as exc:
                errors.append(f"{name} / {key} / {exc}")
    if errors:
        print("\n".join(errors))
        raise SystemExit(f"{len(errors)} satır denetimden geçemedi.")
    print(f"{count} metin kaydı doğrulandı.")


if __name__ == "__main__":
    main()
