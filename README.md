# Rayman Legends Retold Türkçe Yama

Rayman Legends Retold için Türkçe menü ve altyazı yaması. Bu sürüm, gözden geçirilen çeviriyi ve Türkçe harf düzeltmesini birlikte kurar. Paket, Türkçe metinlerle birlikte oyunun hazırladığı Phoenix yazı tiplerine eklenen **ĞğİıŞş** harflerini içerir.

Bu sürüm yeni Parti Karışımı menülerinin çevirisini de içerir. Steam PC derlemesi **27387622** için hazırlandı. Herhangi bir arşiv farklıysa kurulum aracı dosyaları değiştirmeden durur.

## Kurulum

Steam’i derleme **27387622**’e güncelledikten sonra bu paketi kur. Steam zaten bu derlemeyi kullanıyorsa ve kurucu bir arşiv uyuşmazlığı bildirirse önce Steam’den oyun dosyalarının bütünlüğünü doğrula.

1. GitHub Releases bölümünden yama ZIP’ini indir ve bir klasöre çıkar.
2. Oyun kapalıyken **Kur.cmd** dosyasını çalıştır. Araç Steam kitaplıklarında oyunu arar.
3. Oyunu açıp **Ayarlar → Dil** bölümünde arayüz ve altyazı dilini **Français** seç. Ses dili ayrı seçilebilir.

Yamayı kaldırmak için oyunu kapatıp aynı paketteki **Geri-Al.cmd** dosyasını çalıştır. Kurulum öncesindeki dosyalar geri yüklenir.

Kurucu, dağıtım paketindeki ikili farkları kendi Steam kurulumuna uygular.

## Çeviriye katkı

Düzenlenebilir çeviri [Ceviri/turkce.json](Ceviri/turkce.json) dosyasında. Dosyada menü, altyazı ve oyun içi metin tabloları bulunur. Türkçe metinleri UTF-8 olarak düzenleyebilirsin.

- Metnin sağdaki Türkçe karşılığını değiştir. Dosya adlarını ve soldaki metin kimliklerini koru.
- `{0}`, `%s`, `[HIGHLIGHT]` ve düğme simgesi yer tutucularını koru. Bunlar oyun tarafından doldurulur.
- Aynı terimin başka satırlarda nasıl çevrildiğine bak. Anlamı belirsizse İngilizce veya diğer özgün dillerle karşılaştır.
- Düzenlemeyi bir pull request ile gönder. Sorun bildireceksen ekranı ve göründüğü ifadeyi yaz. Kimliği biliyorsan ekle.

Yalnızca çeviri düzeltmek için Python gerekmez. Efektlerin ve değişkenlerin biçimini otomatik denetlemek istersen Python 3.14 ile çalıştır.

```powershell
py -3.14 Araclar/ceviri_kontrol.py Ceviri/turkce.json
```

Alternatif bir Steam kitaplığı için bu komuta `--data` ile oyunun `steambot/sdf/pc/data` klasörünü ekle.

## Araçlar

[Araclar](Araclar) klasöründe metin çıkarma, diller arası karşılaştırma, paketleme ve Phoenix yazı tipi denetim araçlarının kaynak kodu var. Kurulum komutları ve yazı tipi araçları hakkında ayrıntılar ayrı kılavuzda. [Araç kılavuzu](Araclar/OKU.md)
