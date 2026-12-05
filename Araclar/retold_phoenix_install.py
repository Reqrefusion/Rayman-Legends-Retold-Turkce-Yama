"""Install or remove the verified Phoenix Turkish font overlay."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import retold_install as install
import retold_sdf as sdf

AUDIT = "retold-phoenix-audit.json"
ARCHIVES = ["sdf-A-0010.sdfdata", "sdf-A-0011.sdfdata", "sdf-A-0013.sdfdata", sdf.TOC]
BACKUP = "retold-phoenix-harf-yedek"


def verify_existing_translation(data: Path) -> None:
    manifest = install.read_manifest(data.parent / install.BACKUP / install.MANIFEST)
    if manifest.get("host_locale") != "french":
        raise ValueError("Kurulu Türkçe metin paketinin Fransızca dil yuvası doğrulanamadı.")
    names, _, patched = install.manifest_hashes(manifest)
    text_files = [name for name in names if name != sdf.TOC]
    if install.hashes(data, text_files) != {name: patched[name] for name in text_files}:
        raise ValueError("Kurulu Türkçe çeviri beklenen sürümle eşleşmiyor.")


def create_backup(data: Path, backup: Path, source: Path, originals: dict[str, str]) -> None:
    with TemporaryDirectory(dir=data.parent, prefix="retold-phoenix-") as temp:
        staged = Path(temp) / "backup"
        staged.mkdir()
        for name in ARCHIVES:
            shutil.copy2(data / name, staged / name)
        shutil.copy2(source / AUDIT, staged / AUDIT)
        if install.hashes(staged, ARCHIVES) != originals:
            raise ValueError("Kurulum öncesi yedek dosyalar doğrulanamadı.")
        staged.replace(backup)


def run(data: Path, source: Path, remove: bool) -> None:
    backup = data.parent / BACKUP
    if any(path.is_symlink() or path.is_junction() for path in (data, backup)):
        raise ValueError("Steam klasörü veya yedeği farklı bir konuma yönlendiriyor.")
    install.require_closed()

    manifest = install.read_manifest((backup if remove else source) / AUDIT)
    entries = manifest["files"]
    if set(entries) != set(ARCHIVES) or manifest.get("turkish") != "ĞğİıŞş":
        raise ValueError("Arşiv listesi doğrulanmış Phoenix paketiyle eşleşmiyor.")
    originals = {name: entries[name]["base_sha256"] for name in ARCHIVES}
    patched = {name: entries[name]["patched_sha256"] for name in ARCHIVES}
    current = install.hashes(data, ARCHIVES)
    if any(current[name] not in (originals[name], patched[name]) for name in ARCHIVES):
        raise ValueError("Steam arşivleri beklenen sürümle eşleşmiyor.")
    if backup.exists():
        if install.hashes(backup, ARCHIVES) != originals or install.read_manifest(backup / AUDIT) != manifest:
            raise ValueError("Önceki Phoenix arşivlerinin yedeği doğrulanamadı.")

    if remove:
        if current != originals:
            install.replace_set(backup, data, ARCHIVES, current, originals, None)
        print("Önceki yazı tipi arşivleri geri yüklendi ve doğrulandı.")
        return

    verify_existing_translation(data)
    if install.hashes(source, ARCHIVES) != patched or any(
        (source / name).stat().st_size != entries[name]["size"] for name in ARCHIVES
    ):
        raise ValueError("Hazır Phoenix arşivleri doğrulama kaydıyla eşleşmiyor.")
    if not backup.exists():
        if current != originals:
            raise ValueError("Kurulu dosyalar özgün arşivlerle eşleşmediği için yedek oluşturulamadı.")
        create_backup(data, backup, source, originals)
    if current != patched:
        install.replace_set(source, data, ARCHIVES, current, patched, backup)
    print("Phoenix Türkçe harf arşivi Steam'e kuruldu ve dosyalar doğrulandı.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("install", "rollback"))
    cli.add_argument("source", type=Path, nargs="?")
    args = cli.parse_args()
    if args.action == "install" and args.source is None:
        cli.error("Kurulum için doğrulanmış arşiv klasörünü belirtin.")
    run(sdf.GAME_DATA, args.source, args.action == "rollback")
