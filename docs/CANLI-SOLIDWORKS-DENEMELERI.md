# Canlı SolidWorks deneme listesi

Bu sayfa, yalnız sahte COM nesneleriyle test edilmiş özellikleri gerçek
SolidWorks'te bir kez denemek içindir. Hepsi tek bir deneme montajıyla 1–2
saatte bitirilebilir. Bulduğunuz farkı "Sonuç" sütununa yazın; kod tarafında
düzeltme gerekirse bu sayfa ile birlikte bildirin.

**Kaynak dosyaları korumak için:** Denemeleri montajın bir **kopyası**
üzerinde yapın. GOKWORKS kaynak SolidWorks dosyalarını kaydetmez; yalnız Pack
and Go ile oluşturulan yeni paket dosyalarına ve seçilen çıktı klasörüne yazar.

## 1. Deneme montajı

Yeni bir klasörde `DENEME-MONTAJ.SLDASM` oluşturun. İçinde:

| Bileşen | Nasıl | Neyi dener |
| --- | --- | --- |
| Toolbox cıvatası (ör. ISO 4017 M8×25), 4 adet | Design Library → Toolbox | B1 tür kanıtı, B2 atlama |
| Sac parça, 2 mm, en az 3 büküm, malzeme "AISI 304" | Sheet Metal → Base Flange + Edge Flange | S2, S3, S4/D1, M3 |
| Sac parça, 1,5 mm, 1 büküm, malzeme "Plain Carbon Steel" | aynı | S3 eşleme |
| Kaynaklı profil: 40×40×3 kutu, iki ucu 45° gönye | Weldments → Structural Member | B1 `IsWeldment`, T2 |
| Talaşlı parça (ör. delikli blok), malzeme "1060 Alloy" | Extrude + Hole | B1 talaşlı tür |
| Alt montaj: sac parça + 2 cıvata | yeni SLDASM | B2 montaj numarası |

Bir parçaya özel özellik ekleyin: `Tedarik = Satın alma` (B1 make/buy kanıtı).
Sac parçalara `Kod`/`Açıklama` gibi kullandığınız özellikleri girin.

## 2. Denemeler

### B1 · BOM tür, kanıt, özel özellik ve malzeme

1. BOM aracında montajı seçin, "Malzeme ve özellikleri oku" açık, özellik adı olarak
   `Tedarik`, `Açıklama` yazın; Excel'e aktarın.
2. Kontrol:
   - Cıvata: tür **Satınalma / standart**, kanıt Toolbox (`ToolboxPartType`).
   - Profil: tür **Profil**, kanıt "Kaynaklı yapı / profil (IsWeldment)".
   - Sac: tür **Sac**; talaşlı blok: **Talaşlı**.
   - `Tedarik = Satın alma` yazılan parça: kanıt özel özellik.
   - Malzeme sütunu SolidWorks malzeme adıyla aynı.
   - Excel'de tür sayfaları ve "Toplam adet" doğru.

### S3 · Malzeme eşleme

1. DXF/DWG aracında **Malzeme eşleme…** penceresine
   `Plain Carbon Steel → S235JR` satırını girin.
2. Aktarımdan sonra `GOKWORKS-aktarim.json` içinde ilgili parçanın
   `catalog_material` alanı `S235JR` olmalı.

### S2 · Aktarım listesi ve "Nesting'e gönder"

1. DXF/DWG aracında montajı tarayın, takım adedi 2, yedek %10 girip aktarın.
2. Çıktı klasörünün kökünde `GOKWORKS-aktarim.json` oluşmalı; her dosya için
   kalınlık, `quantity` (toplam), `assembly_quantity` (montaj adedi), `order`
   (takım/yedek) ve SHA-256 olmalı.
3. **Nesting'e gönder** ile boş bir Nesting projesine aktarın. Kontrol:
   - Takım/yedek ayarı listeden alınmış (2 takım · %10 yedek).
   - Adet sütunu montaj adedi, Toplam sütunu DXF dosya adındaki adetle aynı.
   - Nesting'de aynı takım/yedek tekrar girilince toplam **değişmemeli** (H1).
   - Malzeme ve kalınlık doğru.

### S4 / D1 · Büküm katmanı

1. Aktarımda "Büküm çizgilerini ekle" açık olsun. Bir DXF'i not defteriyle veya
   bir CAD programıyla açıp büküm çizgilerinin **katman adını** yazın.
2. GOKWORKS adında `BEND`, `BUKUM` veya `BÜKÜM` geçen katmanları büküm sayar
   (`shared/dxf_layers.py`). Gerçek ad bunlardan birini içermiyorsa bildirin.
3. Aynı DXF'i Nesting'e alın: büküm çizgileri kesim konturu sayılmamalı.
   DFM aracında BUK-001…003 kuralları değerlendirilmeli.

### M3 · Büküm sayısı

1. 3 büküm yaptığınız sac parçanın aktarım listesindeki `bend_count` değeri
   **3** olmalı (Flat-Pattern altındaki UiBend sayısı).
2. Nesting'de büküm fiyatı girildiğinde maliyette büküm satırı görünmeli.

### B2 · Parça numarası

1. Adlandırma aracında yöntem **Parça no şablonu**, proje `DENEME`,
   "Parça No özelliğine yaz (yalnız yeni dosyalar)" açık; yeni bir klasöre paketleyin.
2. Kontrol:
   - Yeni dosya adları `DENEME-00-001…`, alt montaj parçaları `DENEME-01-…`.
   - Toolbox cıvataları yeniden adlandırılmamış.
   - **Yeni** paket dosyalarında `Parça No` özel özelliği yazılı; kaynak
     dosyalar değişmemiş (değiştirilme tarihi aynı).

### T2 · Gönye eşleştirme

1. Profil kesim aracında, iki ucu 45° kutu profilden 4 adet ekleyin
   (SolidWorks kesim listesinden `ANGLE1`/`ANGLE2` okunur).
2. Kesim planında aynı açılı uçların eşleştiği ve kazanç (derinlik × tan açı)
   yazıldığı görülmeli. Gerçek parçayı testereyle bu sırayla kesip ölçün;
   çevrilen parçanın uç yönü planla aynı olmalı.

## 3. Sonuç

| Deneme | Tarih | SolidWorks sürümü | Sonuç | Not |
| --- | --- | --- | --- | --- |
| B1 | | | | |
| S3 | | | | |
| S2 | | | | |
| S4 / D1 | | | | |
| M3 | | | | |
| B2 | | | | |
| T2 | | | | |
