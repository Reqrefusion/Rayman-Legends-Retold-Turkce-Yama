# Rayman Legends Retold araçları

Yama aracının son kullanıcı için Python bağımlılığı yoktur. Buradaki geliştirici araçları Windows üzerinde Python 3.14 kullanır.

## Çeviri dosyaları

```powershell
py -3.14 Araclar/retold_sdf.py extract .\cikarilan
py -3.14 Araclar/ceviri_kontrol.py Ceviri/turkce.json --bicimlendir
py -3.14 Araclar/ceviri_kontrol.py Ceviri/turkce.json
py -3.14 Araclar/retold_review.py Ceviri/turkce.json .\karsilastirma.json
```

Araçlar varsayılan Steam kurulumuna bakar. Başka bir kitaplık için ilgili komutta `--data` ile oyunun `steambot/sdf/pc/data` klasörünü belirt. Metin araçlarının çoğunda bu seçenek alt komuttan önce gelir.

`--bicimlendir` oyun dosyalarına ihtiyaç duymadan JSON'u UTF-8 olarak, iki boşluk girintiyle ve her kayıt ayrı satırda kaydeder. Metin kimlikleri, sıra, denetim simgeleri ve çeviri değerleri korunur. Normal denetim komutu biçimi, kimlikleri, yer tutucuları ve etiketleri kontrol eder.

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

`retold_release.py`, aynı Steam derlemesinin özgün ve yamalı arşivlerinden Windows kurucusunun okuduğu `Yama` klasörünü üretir. Varsayılan çeviri girdisi `Ceviri/turkce.json` dosyasıdır. Başka bir dosya için `--translation` kullan.

```powershell
py -3.14 Araclar/retold_release.py .\ozgun-arsivler .\yamali-arsivler .\Yama --build-id 27387622
```

## Daha önce karşılaşılan sorunlar

- **GitHub’da tek satır JSON.** Eski hazırlama aracı çıktıyı tek satıra sıkıştırıyordu. `retold_tr_prepare.py` artık okunabilir biçimde yazar ve paketleyici bu biçimi denetler. Eski commit’lerde kaydedilen dosya tek satır görünmeye devam eder. [Güncel çeviri](../Ceviri/turkce.json)
- **Türkçe harflerin bozulması.** Bir metin güncellemesi, yamalı Phoenix yazı tipi arşivleriyle özgün `sdf.sdftoc` dizinini bir arada bıraktı. Derlenmiş metin arşivlerini birleştirirken Phoenix yazı tipi arşivlerini ve onlarla üretilen yamalı `sdf.sdftoc` dosyasını birlikte al. Paketleyici dört Slug yazı tipinde `ĞğİıŞş` harflerini ve sıkıştırılmış sayfa uzunluklarının arşiv diziniyle eşleştiğini doğrular.
- **GitHub’daki çeviriyle paketin farklı olması.** Paketleyici, Fransızca dil yuvasındaki dört metin tablosunu seçilen JSON’la karşılaştırır. Depolama için eklenen sondaki boşlukları ve Windows satır sonlarını karşılaştırmada yok sayar. Teknik yazı tipi örneğinde boşluk dolgusuna izin verir. Kaynakta `TBD` olarak kalan LOC8 yer tutucularını ayrı sayar. Başka bir fark varsa arşiv üretimini durdurur.

Yayımlamadan önce aday ZIP’teki `Kur.cmd` ve `Geri-Al.cmd` dosyalarını temiz bir Steam arşivi kopyasında dene. Oyunda deneme yaparken arayüz ve altyazı için **Français** seç. Ana menüde Türkçe harfleri, bir düğme yönergesindeki simgeyi ve bir altyazıyı kontrol et.

## Steam 27387622 derlemesi

Fransızca metin tabloları A-0071 ve A-0073 arşivlerinde. Eski arayüz için gereken bitmap kayıtları A-0072 ve A-0073 arşivlerinin IPK dizininden bulunur. Phoenix aracının ana Chelsea Market yazı tipine yer açmak için eğri dokusunu bir satır büyüttüğü durumda, bant dokusundan aynı alan geri kazanılır ve özgün gliflerin çizimleri doğrulanır. Bu derleme için geri alma yedeği ayrı bir klasöre kaydedilir.

### İndeksli sayfa paketleme

27387622 derlemesinde eski sabit sıkıştırılmış sayfa sınırları LOC8 çevirisine yetmiyor. `retold_indexed.py` yeni sayfa uzunluklarını ve toplam sıkıştırılmış kaynak boyutunu SDF dizinine yazar; kaynak konumları, açılmış boyutları ve arşivlerin toplam boyutları aynı kalır. Diğer kaynakların baytları, teknik altyazı yer tutucuları ve diğer LOC8 dil tabloları değiştirilmez.

Temiz arşivleri ayrı bir klasöre kopyaladıktan sonra, doğrulanmış ve hazırlanmış Phoenix kaynaklarını kullanarak:

```powershell
python Araclar/retold_indexed.py .\ozgun-arsivler .\yamali-arsivler Ceviri/turkce.json --prepared .\hazir-fontlar --compact .\kompakt-fontlar --charsets .\karakter-kumeleri
python Araclar/retold_release.py .\ozgun-arsivler .\yamali-arsivler .\Yama --build-id 27387622
```

Bu derleme için 7645 çeviri kaydı, dört Phoenix Slug yazı tipi, üç karakter kümesi ve yedi arşivin kurulumu/geri alınması temiz bir kopya üzerinde doğrulandı. Oyun içi görüntü testi gerekli.
