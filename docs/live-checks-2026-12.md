# Canlı SolidWorks kabul senaryoları · Aralık 2026

Bu kayıt gerçek SolidWorks üzerinde yapılacak denemeler içindir. Her satırın
sonucunu GOKWORKS revizyonu ve SolidWorks sürümüyle birlikte kaydedin.

- Tarih / deneyen
- SolidWorks sürümü, servis paketi ve arayüz dili
- GOKWORKS sürümü veya commit
- Montaj, çıktı klasörü ve kanıt dosyaları

## Deneme montajı

[Deneme montajını hazırlayın](CANLI-SOLIDWORKS-DENEMELERI.md#1-deneme-montajı).
Montaja üç bükümlü bir sac, eşlenecek malzemeli ikinci bir sac, Toolbox
elemanı, kaynaklı gönye profil ve alt montaj ekleyin. Denemeleri bağımsız
kopyada ve boş çıktı klasöründe çalıştırın. DXF/DWG önizleme ve dışa aktarma
değiştirilmiş açık SolidWorks belgelerini kaydedebilir.

## Senaryolar

| Deneme | Adımlar | Beklenen sonuç | Sonuç |
| --- | --- | --- | --- |
| B1 · BOM türü ve özel özellik | Montajı BOM'da okuyun. **Malzeme ve özellikleri oku** seçiliyken `Tedarik; Açıklama` sütunlarını isteyin ve Excel'i kaydedin. Ayrı bir parçada `Tedarik = Satın alma` kullanın. | Toolbox elemanı **Satınalma / standart** ve kanıtı Toolbox. Profilin türü **Profil** ve kanıtı `IsWeldment`. Satın alınan parçanın kanıtı özel özellik. Özellik değerleri, malzeme ve Excel tür sayfaları modelle eşleşir. | |
| S2 · Aktarım listesi ve Nesting | DXF/DWG'de 12 montaj adedi olan parçayı tarayıp aktarın. Çıktı klasörünü boş bir Nesting projesine içe aktarın ve **Takım / yedek…** ile 2 takım, %10 yedek girin. | Çıktı klasöründe yalnız çizimler vardır; `%APPDATA%\GOKWORKS\aktarim` içindeki listede satırda `assembly_quantity` ve `quantity` 12, kalınlık ve dosyanın SHA-256 değeri görünür. Nesting'de *Adet* 12, *Toplam* 27 görünür. | |
| S3 · Malzeme eşleme | Doğru çelik kalitesi bilinen örnekte **Malzeme eşleme…** ile `Plain Carbon Steel` adını `S235JR` ile eşleyin. DXF aktarın ve çıktı klasörünü Nesting'e içe aktarın. | Listede `material` kaynak adı, `catalog_material` S235JR'dir. Nesting'de S235JR görünür ve doğru kalınlıktaki S235JR levha kullanılabilir. | |
| S4/D1 · Büküm katmanı ve DFM | **Büküm çizgilerini ekle** açıkken DXF alın. CAD'de büküm çizgilerinin gerçek katman adını kaydedin. Aynı dosyayı Nesting ve DFM'de açın. | Katman adı büküm katmanı olarak tanınır. Büküm çizgileri Nesting kesim konturuna katılmaz. DFM, büküme yakın delik, kısa flanş ve rahatlatma kesiği kurallarını değerlendirir. | |
| M3 · UiBend sayısı | Üç bükümlü sacda SolidWorks açınım ağacındaki UiBend öğelerini sayın. DXF listesini açın ve Nesting'de büküm fiyatını girin. | UiBend sayısı ve `bend_count` 3'tür. Nesting'deki işlem maliyetinde üç büküm parça başına hesaba katılır. | |
| B2 · Parça No özelliği | İsimlendirme aracında **Parça no şablonu**, proje kodu `DENEME` ve **Parça No özelliğine yaz (yalnız yeni dosyalar)** ile yeni paketi oluşturun. Kaynak ve hedef özelliklerini SolidWorks'te karşılaştırın. | Yeni pakette numaralar montaj konumlarına göre oluşur. Yeni parçalarda `Parça No` yazılıdır. Toolbox parçalarının adı ve kaynak dosyaların özeti korunur. | |
| T2 · ANGLE1/ANGLE2 ve gönye | 40 mm derinlikli kutu profilin bir örneğini iki ucu 45° ve birini farklı uç açılarıyla hazırlayın. Profil kesimde montajı okuyup planı alın. | `ANGLE1` ve `ANGLE2` kesim listesiyle eşleşir. Aynı açılı komşu uçlarda ortak kesim ve ikinci parçayı çevirme notu çıkar. 40 mm derinlik ve 45° için kazanç 40 mm'dir. Uyumsuz uçlar ortak kesilmez. | |

[Otomatik Teknik Resim için ayrı kabul kaydı](automatic-drawing/LIVE_ACCEPTANCE.md)
