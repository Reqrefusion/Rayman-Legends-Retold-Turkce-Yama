import csv
from compression import zstd
import json
import struct
from pathlib import Path
import tempfile
import unittest

import ceviri_kontrol as translation
import retold_bounded as bounded
import retold_sdf as sdf
import retold_slot as slot


class TranslationFormattingTests(unittest.TestCase):
    def test_format_preserves_ids_placeholders_and_line_breaks(self):
        data = {name: {} for name in sdf.ASSETS}
        data["menus.locpack"] = {"B": "Çıkış {0}\r\n  Şimdi", "A": "[HIGHLIGHT]ĞğİıŞş[/HIGHLIGHT]"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "turkce.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "--bicimlendir"):
                translation.read_translation(path)
            translation.format_translation(path)
            result = translation.read_translation(path)
            self.assertEqual(result, data)
            self.assertEqual(list(result["menus.locpack"]), ["B", "A"])
            self.assertIn("\n    \"B\": \"Çıkış", path.read_text(encoding="utf-8"))

    def test_formatter_rejects_duplicate_ids_without_writing(self):
        data = {name: {} for name in sdf.ASSETS}
        data["menus.locpack"] = {"id": "first"}
        duplicate = json.dumps(data).replace('"id": "first"', '"id": "first", "id": "second"')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "turkce.json"
            path.write_text(duplicate, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Yinelenen"):
                translation.format_translation(path)
            self.assertEqual(path.read_text(encoding="utf-8"), duplicate)

class ZstandardTests(unittest.TestCase):
    def test_round_trip_of_all_padding_sizes_with_and_without_checksum(self):
        payload=(b"Rayman Turkish localization test" * 150)[:2100]
        p=zstd.CompressionParameter
        for checksum in (0,1):
            frame=zstd.compress(payload,options={p.checksum_flag:checksum})
            for extra in range(70):
                result=sdf.pad_frame(frame,len(frame)+extra)
                if extra in (1,2,5):
                    self.assertIsNone(result)
                else:
                    self.assertEqual(len(result),len(frame)+extra)
                    self.assertEqual(sdf.frames(result,len(payload))[0].payload,payload)
    def test_adjacent_pages_use_a_fixed_outer_extent(self):
        pages=[zstd.compress(b"a"*65536),zstd.compress(b"b"*10)]
        desired=sum(map(len,pages))+40
        packed=bounded.align_pages(pages,desired,0)
        self.assertEqual(len(packed),desired)
        self.assertEqual(b"".join(x.payload for x in sdf.frames(packed,65546)),b"a"*65536+b"b"*10)
        with self.assertRaises(ValueError):
            bounded.align_pages(pages,sum(map(len,pages))-1,0)

class LocalizationTests(unittest.TestCase):
    def test_guard_for_tokens_and_markup(self):
        sdf.validate_text("Press {0} to [HIGHLIGHT]jump[/HIGHLIGHT]","[HIGHLIGHT]Zıplamak[/HIGHLIGHT] için {0} tuşuna bas.")
        with self.assertRaises(ValueError):
            sdf.validate_text("Press {0}","Tuşa bas.")
        with self.assertRaises(ValueError):
            sdf.validate_text("Do not translate\nABC","Çevir")
        with self.assertRaises(ValueError):
            sdf.validate_text("[HIGHLIGHT]text[/HIGHLIGHT]","[/HIGHLIGHT]metin[HIGHLIGHT]")
    def test_legacy_fit_preserves_metadata_and_other_languages(self):
        prefix=struct.pack(">III",2,0,3)
        other_languages=b"\x00\x00\x00\x01 second language bytes"
        original=sdf.make_loc8(prefix,[(1,"Jump now!"),(2,"ENTER_TEXT_HERE"),(3,"An unused caption")],other_languages)
        edited,_=sdf.massage_size("localisation.loc8",original,{"1":"Zıpla!"})
        self.assertEqual(len(edited),len(original))
        header,rows,tail=sdf.read_loc8(edited)
        self.assertEqual(rows[0],(1,"Zıpla!"))
        self.assertEqual(header,prefix)
        self.assertEqual(tail,other_languages)
    def test_csv_keeps_embedded_newlines_and_ids(self):
        base=[["6","","",""],["2","","",""],["guid1","0","0","Use a tool.\r\nBe careful."],["guid2","0","0","PLACEHOLDER"]]
        original=b"".join(sdf.make_csv_rows(base))
        edited,_=sdf.massage_size("menus.locpack",original,{"guid1":"Dikkat et.\r\nAracı kullan."},True)
        self.assertEqual(len(edited),len(original))
        actual=sdf.unprefix_csv(edited)
        self.assertEqual(actual[2][3],"Dikkat et.\r\nAracı kullan.")
        self.assertEqual([row[:3] for row in actual],[row[:3] for row in base])
    def test_host_adds_an_id_absent_in_the_target_locale(self):
        english=b"".join(sdf.make_csv_rows([["6","","",""],["2","","",""],
            ["EXISTING","0","0","Settings"],["ADDED","0","0","Start"]]))
        french=b"".join(sdf.make_csv_rows([["6","","",""],["1","","",""],
            ["EXISTING","0","0","Paramètres"+" "*64]]))
        patched,added=slot.host_csv(french,english,{"EXISTING":"Ayarlar","ADDED":"Başla"})
        actual=sdf.texts("menus.locpack",patched)
        self.assertEqual(len(patched),len(french))
        self.assertEqual(added,1)
        self.assertEqual({k:v.rstrip() for k,v in actual.items()},{"EXISTING":"Ayarlar","ADDED":"Başla"})

    def test_menu_padding_keeps_short_and_key_bearing_records_unchanged(self):
        description="Bu bilgi metni, kısa komutlardan ayrı olarak bir paragrafta görüntülenir."
        english=b"".join(sdf.make_csv_rows([["6","","",""],["3","","",""],
            ["HOLD","0","0","Hold"],["KEY","0","0","Press {0}."],
            ["DESCRIPTION","0","0","An explanatory paragraph about the available control options."]]))
        french=b"".join(sdf.make_csv_rows([["6","","",""],["3","","",""],
            ["HOLD","0","0","Maintenir"],["KEY","0","0","Appuyez sur {0}."],
            ["DESCRIPTION","0","0",description+" "*12]]))
        edits={"HOLD":"Basılı tut","KEY":"{0} tuşuna bas.","DESCRIPTION":description}
        patched,_=slot.host_csv(french,english,edits,protect_ui=True)
        values=sdf.texts("menus.locpack",patched)
        self.assertEqual(values["HOLD"],edits["HOLD"])
        self.assertEqual(values["KEY"],edits["KEY"])
        self.assertEqual(values["DESCRIPTION"].rstrip(" "),description)
        self.assertEqual(len(patched),len(french))

    def test_protects_game_specific_tokens_and_font_probe(self):
        sdf.validate_text("Player [NewPlayer] uses [NewController].",
                          "[NewPlayer] artık [NewController] kullanıyor.")
        with self.assertRaises(ValueError):
            sdf.validate_text("Press [Minus Button Link] to restart.", "Yeniden başlat.")
        with self.assertRaises(ValueError):
            sdf.validate_text("Font probe: ABC[/]_abcdefghijklmnopqrstuvwxyz", "Alfabe")

    def test_host_localization_does_not_change_earlier_language(self):
        original=struct.pack(">I",2)+sdf.make_loc8(struct.pack(">II",0,1),[(89,"Settings")],b"")
        french=sdf.make_loc8(struct.pack(">II",1,1),[(89,"Paramètres")],b"")
        parts=original+french
        result=slot.host_legacy(parts,parts,{"89":"Ayarlar"},1)
        self.assertEqual(len(result),len(parts))
        self.assertEqual(slot.loc8_table(result,0)[1],[(89,"Settings")])
        self.assertEqual(slot.loc8_table(result,1)[1][0][1].rstrip(),"Ayarlar")

    def test_verify_span_reports_outside_changes(self):
        import io
        sdf.compare_span(io.BytesIO(b"abc"),io.BytesIO(b"abc"),3)
        with self.assertRaises(ValueError):
            sdf.compare_span(io.BytesIO(b"abc"),io.BytesIO(b"abe"),3)


class IndexedLocalizationTests(unittest.TestCase):
    def test_csv_preserves_exact_technical_records_and_appends_translations(self):
        import retold_indexed as indexed
        english = b"".join(sdf.make_csv_rows([["6","","",""],["3","","",""],
            ["A","0","0","A long setting description here."],["T","0","0","ENTER_TEXT_HERE"],["B","0","0","Start"]]))
        french = b"".join(sdf.make_csv_rows([["6","","",""],["2","","",""],
            ["A","0","0","Description assez longue de ce paramètre."+" "*70],["T","0","0","ENTER_TEXT_HERE"]]))
        changes = {"A":"Bu ayarın oldukça uzun açıklamasıdır ve örnek olarak yazılmıştır.", "B":"Başla"}
        actual = indexed.csv_payload(french,english,changes,False)
        self.assertEqual(len(actual),len(french))
        records = sdf.texts("menus.locpack",actual)
        self.assertEqual(records["T"],"ENTER_TEXT_HERE")
        self.assertEqual({k:records[k].rstrip(" ") for k in changes},changes)

    def test_loc8_keeps_other_languages_and_technical_rows(self):
        import retold_indexed as indexed
        first=struct.pack(">I",2)+sdf.make_loc8(struct.pack(">II",0,2),[(1,"Settings"),(2,"TBD")],b"")
        french=sdf.make_loc8(struct.pack(">II",1,2),[(1,"Paramètres disponibles"),(2,"TBD")],b"")
        data=first+french
        patched=indexed.loc8_payload(data,data,{"1":"Ayarlar"},1)
        self.assertEqual(len(patched),len(data))
        self.assertEqual(slot.loc8_table(patched,0)[1],[(1,"Settings"),(2,"TBD")])
        self.assertEqual(slot.loc8_table(patched,1)[1][1],(2,"TBD"))
        self.assertEqual(slot.loc8_table(patched,1)[1][0][1].rstrip(),"Ayarlar")

    def test_padding_rejects_overflow_without_mutating_text(self):
        import retold_indexed as indexed
        values=["Ayarlar","ENTER_TEXT_HERE"]
        with self.assertRaises(ValueError):
            indexed.pad_translation(values,-1,[0])
        self.assertEqual(values,["Ayarlar","ENTER_TEXT_HERE"])


if __name__ == "__main__":
    unittest.main()

