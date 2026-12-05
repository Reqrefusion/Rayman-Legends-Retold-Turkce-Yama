"""Install or roll back a Retold text build with a validated backup."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import retold_bounded as bounded
import retold_sdf as sdf
import retold_slot as slot

MANIFEST="retold-audit.json"
BACKUP="retold-turkce-v2-yedek"

def require_closed() -> None:
    listing=subprocess.run(["tasklist.exe","/NH","/FO","CSV"],check=True,capture_output=True)
    if b"raymanlegendsretold_steam.exe" in listing.stdout.lower():
        raise ValueError("Rayman hâlâ açık. Kurulum için oyunu kapatın.")

def hashes(data: Path, names: list[str]) -> dict[str,str]:
    return {n:sdf.sha256(data/n) for n in names}

def read_manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))

def read_report(path: Path, allow_untested: bool=False) -> dict:
    value=read_manifest(path)
    evidence=value.get("game_runtime_test")
    if allow_untested and evidence=="pending":
        return value
    if not isinstance(evidence,dict) or evidence.get("status")!="confirmed" or not evidence.get("menu_turkish") or not evidence.get("level_opened"):
        raise ValueError("Bu arşivler için Türkçe menü ve bölüm açılışı doğrulanmamış.")
    if (value.get("turkish_font") or value.get("native_menu_font") or value.get("bitmap_font")) and not evidence.get("turkish_characters_ok"):
        raise ValueError("Bu paket için Türkçe yazı tipi oyun içinde doğrulanmamış.")
    if value.get("text_profile")=="compatible" and not evidence.get("text_readable"):
        raise ValueError("Uyumlu metnin okunabildiği oyun içinde doğrulanmamış.")
    return value

def manifest_hashes(manifest: dict) -> tuple[list[str],dict[str,str],dict[str,str]]:
    rows=manifest["archives"]
    allowed={"sdf.sdftoc","sdf-A-0068.sdfdata","sdf-A-0070.sdfdata"}
    if manifest.get("turkish_font"):
        allowed.add("sdf-A-0022.sdfdata")
    if manifest.get("bitmap_font"):
        allowed.add("sdf-A-0069.sdfdata")
    if manifest.get("native_menu_font"):
        allowed.add("sdf-A-0074.sdfdata")
    if manifest.get("legacy_menu_characters"):
        allowed.update(("sdf-A-0014.sdfdata","sdf-A-0016.sdfdata"))
    if rows.keys()!=allowed:
        raise ValueError("Yama dosya listesi desteklenen Steam sürümüyle eşleşmiyor.")
    names=sorted(n for n in rows if n!=sdf.TOC)+[sdf.TOC]
    return names,{n:rows[n]["original_sha256"] for n in names},{n:rows[n]["patched_sha256"] for n in names}

def replace_set(source: Path, data: Path, names: list[str], expect: dict[str,str],
                want: dict[str,str], restore_from: Path | None) -> None:
    with tempfile.TemporaryDirectory(dir=data.parent,prefix="retold-gecici-") as workspace:
        staged=Path(workspace)
        for n in names:
            shutil.copy2(source/n,staged/n)
        if hashes(staged,names)!=want:
            raise ValueError("Geçici kurulum dosyaları doğrulanamadı.")
        require_closed()
        if hashes(data,names)!=expect:
            raise ValueError("Oyun dosyaları işlem sırasında değişti.")
        completed=[]
        try:
            for name in names:
                if expect[name]!=want[name]:
                    (staged/name).replace(data/name)
                    completed.append(name)
            if hashes(data,names)!=want:
                raise ValueError("Kurulum sonrası arşiv dosya özetleri eşleşmedi.")
        except BaseException:
            if restore_from is not None:
                for name in reversed(completed):
                    undo=staged/(name+".geri-al")
                    shutil.copy2(restore_from/name,undo)
                    undo.replace(data/name)
            raise

def build_backup(data: Path, backup: Path, names: list[str], expected: dict[str,str], candidate: Path) -> None:
    if backup.exists():
        if hashes(backup,names)!=expected or read_manifest(backup/MANIFEST)!=read_manifest(candidate/MANIFEST):
            raise ValueError("Önceki yedek ve yama sürümü eşleşmiyor.")
        return
    with tempfile.TemporaryDirectory(dir=data.parent,prefix="retold-yedek-") as workspace:
        staged=Path(workspace)/"backup"
        staged.mkdir()
        for n in names:
            shutil.copy2(data/n,staged/n)
        if hashes(staged,names)!=expected:
            raise ValueError("Özgün dosyaların yedeği doğrulanamadı.")
        shutil.copy2(candidate/MANIFEST,staged/MANIFEST)
        staged.replace(backup)

def install(data: Path, candidate: Path, allow_untested: bool=False) -> None:
    require_closed()
    manifest=read_report(candidate/MANIFEST,allow_untested)
    names,clean,patched=manifest_hashes(manifest)
    if hashes(candidate,names)!=patched:
        raise ValueError("Aday arşivler doğrulama raporundaki dosya özetleriyle eşleşmiyor.")
    now=hashes(data,names)
    if now==patched:
        print("Bu sürüm zaten kurulu.")
        return
    if now!=clean:
        raise ValueError("Özgün Steam arşivleri uyumsuz veya dosyalar güncellenmiş.")
    host=manifest.get("host_locale")
    structural=(slot.verify(data,candidate,host,repair_font=manifest.get("turkish_font",False),legacy_menu=manifest.get("legacy_menu_characters",False),
                            native_menu_font=manifest.get("native_menu_font",False),
                            bitmap_font=manifest.get("bitmap_font",False))
                if host else bounded.verify_plan(data,candidate))
    if structural!=manifest["archives"]:
        raise ValueError("Arşiv sınırlarının doğrulaması başarısız.")
    backup=data.parent/BACKUP
    build_backup(data,backup,names,clean,candidate)
    replace_set(candidate,data,names,clean,patched,backup)
    language=manifest.get("locale_menu_label","English")
    print(f"Türkçe yama kuruldu. Oyun metin dili olarak {language} seçin.")

def rollback(data: Path) -> None:
    require_closed()
    backup=data.parent/BACKUP
    names,clean,patched=manifest_hashes(read_manifest(backup/MANIFEST))
    if hashes(backup,names)!=clean:
        raise ValueError("Özgün arşiv yedekleri doğrulanamadı.")
    now=hashes(data,names)
    if now==clean:
        print("Özgün oyun dosyaları zaten etkin.")
        return
    if any(now[n] not in (clean[n],patched[n]) for n in names):
        raise ValueError("Steam dosyaları güncellenmiş. Steam'den dosya bütünlüğünü doğrulayın.")
    replace_set(backup,data,names,now,clean,None)
    print("Özgün dosyalar geri yüklendi ve dosya özetleri eşleşti.")

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=sdf.GAME_DATA)
    sub=parser.add_subparsers(dest="cmd",required=True)
    i=sub.add_parser("install")
    i.add_argument("candidate",type=Path)
    i.add_argument("--allow-untested",action="store_true",
                   help="Yapısal doğrulamadan geçen ve oyun testi bekleyen adayı kur.")
    sub.add_parser("rollback")
    args=parser.parse_args()
    if args.data.is_junction() or args.data.is_symlink():
        raise ValueError("Kurulum yolu bir deneme bağlantısı. Önce özgün Steam konumunu geri yükleyin.")
    data=args.data.resolve(strict=True)
    if args.cmd=="install":
        install(data,args.candidate.resolve(strict=True),args.allow_untested)
    else:
        rollback(data)

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
        raise SystemExit(f"Hata: {exc}") from exc

