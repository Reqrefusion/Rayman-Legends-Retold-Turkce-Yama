# Rayman Legends Retold araçları

Yama aracının son kullanıcı için Python bağımlılığı yoktur. Buradaki geliştirici araçları Windows üzerinde Python 3.14 kullanır.

## Çeviri dosyaları

```powershell
py -3.14 Araclar/retold_sdf.py extract .\cikarilan
py -3.14 Araclar/ceviri_kontrol.py Ceviri/turkce.json
py -3.14 Araclar/retold_review.py Ceviri/turkce.json .\karsilastirma.json
```

Araçlar varsayılan Steam kurulumuna bakar. Başka bir kitaplık için ilgili komutta `--data` ile oyunun `steambot/sdf/pc/data` klasörünü belirt. Metin araçlarının çoğunda bu seçenek alt komuttan önce gelir.

`retold_sdf.py` İngilizce kaynakları kişinin kendi oyun kurulumundan çıkarır. 
`retold_review.py` Türkçe satırları İngilizce, Fransızca, Almanca, İtalyanca, İspanyolca ve Lehçe karşılıklarıyla eşler.
`retold_slot.py` düzenlenmiş Türkçe metni Fransızca yuvası için derler ve arşiv yapısını kontrol eder.

## Yazı tipi ve arşiv araçları

`retold_index.py` SDF arşivindeki tam kaynak yollarını listeler.
`retold_phoenix.py` oyunu çalıştırmadan Phoenix yazı tipi tablolarındaki karakterleri okur.
`retold_phoenix_build.py` altı Türkçe harfi gömülü Slug yazı tiplerine ekler.
`retold_phoenix_package.py` hazırlanan yazı tiplerini SDF’ye paketler ve sıkıştırılmış sayfa tablosunu denetler.

Yazı tipi oluşturma ve eski bitmap araçlarının isteğe bağlı bağımlılıklarını `requirements.txt` dosyasından kurabilirsin.

```powershell
py -3.14 -m pip install -r Araclar/requirements.txt
py -3.14 Araclar/retold_phoenix.py --all-descriptors --report harf-denetimi.json
py -3.14 Araclar/retold_phoenix_build.py .\hazir-fontlar
```

`retold_release.py`, aynı Steam derlemesinin doğrulanmış özgün ve yamalı arşivlerinden yayımlanabilir yama farklarını üretir. Metin arşivlerini güncellerken yamalı Phoenix yazı tipi arşivlerini ve bunlarla eşleşen `sdf.sdftoc` dizinini birlikte kullan. Araç dört Phoenix yazı tipindeki altı Türkçe harfi ve dizinin bu yazı tiplerini okuyabildiğini doğrular. Çıktısı Windows kurucusunun okuduğu `Yama` klasörüdür.

```powershell
py -3.14 Araclar/retold_release.py .\ozgun-arsivler .\yamali-arsivler .\Yama --build-id 26720422
```
