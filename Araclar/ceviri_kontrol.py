"""Validate editable Turkish strings against the English entries in the user's game."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import retold_sdf as sdf


def unique_keys(pairs):
    items = {}
    for key, value in pairs:
        if key in items:
            raise ValueError(f"Yinelenen metin kimliği veya dosya adı: {key}")
        items[key] = value
    return items


def parse_translation(text: str) -> dict[str, dict[str, str]]:
    translations = json.loads(text, object_pairs_hook=unique_keys)
    if not isinstance(translations, dict) or translations.keys() != sdf.ASSETS.keys():
        raise ValueError("Çeviri dosyası dört kaynak metin tablosunu içermeli.")
    for name, entries in translations.items():
        if not isinstance(entries, dict) or any(not isinstance(value, str) for value in entries.values()):
            raise ValueError(f"Her kimliğin bir metin değeri olmalı. {name}")
    return translations


def translation_json(translations: dict[str, dict[str, str]]) -> str:
    return json.dumps(translations, ensure_ascii=False, indent=2) + "\n"


def read_translation(path: Path) -> dict[str, dict[str, str]]:
    text = path.read_text(encoding="utf-8-sig")
    translations = parse_translation(text)
    if text != translation_json(translations):
        raise ValueError(f"JSON biçimini düzeltmek için ceviri_kontrol.py dosyasını --bicimlendir ile çalıştır. {path}")
    return translations


def format_translation(path: Path) -> None:
    text = path.read_text(encoding="utf-8-sig")
    formatted = translation_json(parse_translation(text))
    if text == formatted:
        return
    file = NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", newline="\n", delete=False)
    staged = Path(file.name)
    try:
        with file:
            file.write(formatted)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def validate_translation(translations: dict[str, dict[str, str]], resources: dict[str, bytes]) -> int:
    errors, count = [], 0
    for name, raw in resources.items():
        source = sdf.texts(name, raw)
        for key, value in translations[name].items():
            count += 1
            if key not in source:
                errors.append(f"{name} / {key} / Bilinmeyen kimlik")
                continue
            try:
                sdf.validate_text(source[key], value)
            except ValueError as exc:
                errors.append(f"{name} / {key} / {exc}")
    if errors:
        raise ValueError("\n".join([*errors, f"{len(errors)} satır denetimden geçemedi."]))
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("translation", type=Path)
    parser.add_argument("--data", type=Path, default=sdf.GAME_DATA)
    parser.add_argument("--bicimlendir", action="store_true", help="JSON girintisini oyun dosyalarına bakmadan düzenle.")
    args = parser.parse_args()
    if args.bicimlendir:
        format_translation(args.translation)
        print("JSON biçimi doğrulandı.")
        return
    translations = read_translation(args.translation)
    _, _, resources = sdf.get_text_files(args.data)
    count = validate_translation(translations, resources)
    print(f"{count} metin kaydı doğrulandı.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
