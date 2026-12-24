<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/GOK_logo_dark_UI_1024.png">
    <img src="assets/GOK_logo_light_UI_1024.png" alt="GOKWORKS" width="360">
  </picture>
</p>

<h3 align="center">SOLIDWORKS'ten atölyeye: tek pencerede Türkçe mühendislik araç kutusu</h3>

<p align="center">
  📧 <a href="mailto:orhan@gokworks.com">orhan@gokworks.com</a> ·
  💼 <a href="https://www.linkedin.com/in/orhan-g%C3%B6kk%C4%B1z%C4%B1l/">LinkedIn · Orhan Gökkızıl</a> ·
  🌐 <a href="https://gokworks.com">gokworks.com</a> ·
  🐙 <a href="https://github.com/gkkizil/gokworks">gkkizil/gokworks</a>
</p>

<p align="center">
  <img alt="Windows 10/11 x64" src="https://img.shields.io/badge/Windows-10%20%7C%2011%20x64-0078D6?logo=windows&logoColor=white">
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white">
  <img alt="Qt 6 · PySide6" src="https://img.shields.io/badge/Qt%206-PySide6-41CD52?logo=qt&logoColor=white">
  <img alt="SOLIDWORKS 2022–2026" src="https://img.shields.io/badge/SOLIDWORKS-2022%E2%80%932026-DA291C">
  <img alt="Arayüz Türkçe" src="https://img.shields.io/badge/aray%C3%BCz-T%C3%BCrk%C3%A7e-E30A17">
</p>

<p align="center">
  <a href="https://gokworks.com/indir"><b>⬇️ GOKWORKS.exe indir</b></a> ·
  <a href="#neler-yapabilirsiniz">Araçlar</a> ·
  <a href="#adım-adım-kullanım">Kullanım</a> ·
  <a href="#lisanslar">Lisanslar</a> ·
  <a href="#sorun-giderme">Sorun giderme</a> ·
  <a href="#kaynak-koddan-çalıştırma">Geliştirici</a>
</p>

---

Teknik resmi PDF'e çevirmek, sac açınımlarını DXF'e dökmek, montajdan ürün
ağacı çıkarmak, sacı levhaya yerleştirip maliyetini görmek, hidrolik üniteyi
boyutlandırmak… Bunların her biri için ayrı bir program, ayrı bir Excel ya da
uzun bir makro gerekmesin diye **GOKWORKS** yazıldı.

GOKWORKS, Windows için Türkçe bir masaüstü uygulamasıdır. Tek bir EXE dosyasıdır:
kurulum ve Python gerekmez. SOLIDWORKS isteyen araçlar bilgisayarınızdaki
lisanslı SOLIDWORKS oturumuna bağlanır. Hesap ve kesim araçları SOLIDWORKS
olmadan da çalışır.

![GOKWORKS · Nesting](docs/readme/nesting.png)

## Neden GOKWORKS?

- ⚡ **Toplu iş tek tıkta.** Bir klasördeki bütün teknik resimler PDF olur.
  Montajdaki bütün sac gövdeleri, kalınlık ve adediyle adlandırılmış DXF/DWG
  dosyalarına dönüşür.
- 🧩 **Tasarımdan üretime kesintisiz.** DXF/DWG aktarımından Nesting'e,
  Nesting'den kesim planı, Excel ve PDF'e kadar aynı uygulamada ilerlersiniz.
- 🧮 **Hesabını gösteren hesaplar.** Hidrolik, cıvata, tolerans ve dişli
  araçları sonucun yanında kabulleri ve uyarıları da gösterir.
- 🔒 **Kaynak dosyalarınıza saygılı.** Envanter taramaları modeli kaydetmez.
  Yeniden adlandırma, yeni klasöre ayrı bir paket kopyalar. Nesting, kaynak
  DWG'yi değiştirmez.
- 🇹🇷 **Baştan sona Türkçe.** Menüler, hata açıklamaları, raporlar ve bu rehber.

## Hemen başlayın

**En kolay yol:** [gokworks.com/indir](https://gokworks.com/indir) adresinden
`GOKWORKS.exe`'yi indirip çift tıklayın. Son başarılı CI paketinin kaydı:

<!-- windows-release:start -->
**Son başarılı Windows EXE · Sürüm 1.10:** [GOKWORKS.exe indir](https://github.com/gkkizil/gokworks/releases/download/windows-onefile-51534778966-1/GOKWORKS.exe)

**GOKWORKS.exe** tek başına çalışır; yanında klasör gerekmez. Windows 10/11 x64; Python kurulumu gerekmez.

Uygulama kodu: `ec1c59b` · [Derleme kaydı](https://github.com/gkkizil/gokworks/actions/runs/51534778966) · [Paket bilgisi](packaging/latest-windows.json)

Derleme no: `51534778966` · Derlenen commit: `c9cfb81` (uygulama koduna yalnız derleme isteği eklenmiş hali) · Paketteki araç sayısı: 26 · EXE doğrulaması: yalnız paket açılış kontrolü (regresyon test paketi bu EXE üzerinde çalıştırılmadı)

EXE, yukarıdaki uygulama kodundan derlenmiştir; kaynak koddaki daha yeni değişiklikleri içermez. Yeni EXE yalnız derlemesi ve açılış kontrolü başarılı olunca bu bağlantının yerini alır.
<!-- windows-release:end -->

**Yeni sürüm uyarısı:** EXE açılırken gokworks.com'a yalnız en yeni sürümü sorar.
Daha yeni bir EXE yayındaysa sağ altta **Yeni sürüm mevcut** düğmesi çıkar;
istediğiniz zaman tıklayıp **Şimdi güncelle** dersiniz: yeni EXE aynı klasöre iner,
eskisinin yerine geçer ve GOKWORKS isterseniz yeniden başlar (kaydedilmemiş işler önce
sorulur). Klasör yazmaya kapalıysa indirme sayfası açılır. Kişisel veya kullanım
verisi gönderilmez; çevrimdışıyken uyarı çıkmaz.

Bu rehber güncel kaynak kodu anlatır. İndirdiğiniz paketin sürümünü uygulamadaki
**Hakkında** ekranında görebilirsiniz. Daha yeni özellikleri denemek için
[kaynak koddan çalıştırın](#kaynak-koddan-çalıştırma). Sürümler arasındaki değişiklikler
[CHANGELOG.md](CHANGELOG.md) dosyasındadır.

| Yapacağınız işlem | Gerekenler |
| --- | --- |
| EXE'yi çalıştırmak | Windows 10/11, 64 bit. Python ve kurulum gerekmez. |
| SOLIDWORKS dosyalarını okumak, CAD çıktısı almak | Kurulu SOLIDWORKS ve aynı Windows kullanıcı oturumunda açık SOLIDWORKS. |
| Hesap araçları, manuel profil kesimi, DXF nesting | SOLIDWORKS gerekmez. |
| Nesting'e veya Akıllı Parça Bölme'ye DWG eklemek | Ek kurulum gerekmez; DWG, paketteki LibreDWG ile okunur. Bilgisayarda ODA File Converter kuruluysa önce o kullanılır. |
| Excel raporu almak | Microsoft Excel gerekmez. |

**SOLIDWORKS desteği:** Kaynak kodun destek hedefi **2022, 2023, 2024, 2025 ve
2026**'dır. Beş yılın API ve C# derleme kontrolü CI'da çalışır; canlı CAD
doğrulaması **2025 SP5** üzerinde yapılır. Sürüme bağlı sac API'leri ve Service
Pack sınırları [uyumluluk kaydında](tools/solidworks_compatibility/README.md)
yazılıdır.

## Neler yapabilirsiniz?

Kaynak kodda sol menüde dört grupta 26 araç bulunur. Bir aracı açmak için sol
menüden seçin ya da `Ctrl+K` ile adını yazın.

### 📦 Aktarım ve Montaj

| Araç | Ne işe yarar? | SOLIDWORKS |
| --- | --- | :---: |
| **PDF aktarımı** | Klasördeki bütün teknik resimleri tek seferde PDF'e çevirir. | ✔ |
| **DXF / DWG** | Sac gövdelerini 3D ve açınım önizlemesiyle inceler, kalınlık ve adet adıyla DXF/DWG'ye aktarır. | ✔ |
| **3D dönüştürücü** | Parça ve montajları STEP, Parasolid, IGES ve STL olarak kaydeder. | ✔ |
| **BOM · Ürün ağacı** | Montaj ağacını, adetleri ve ağırlıkları okur; görselli Excel raporu üretir. | ✔ |
| **İsimlendirme aracı** | Montajı bağlantılarını koruyarak yeni adlarla ayrı bir pakete kopyalar. | ✔ |

### 🧮 Mühendislik Hesapları

| Araç | Ne işe yarar? | SOLIDWORKS |
| --- | --- | :---: |
| **K faktörü / yarıçap** | Büküm hesabı yapar, montajdaki saclara K ve R değerlerini toplu atar. | Atama için |
| **ISO geçme toleransları** | Delik–mil geçmesinin limitlerini, boşluk ve sıkılık aralığını verir. | — |
| **Geometrik toleranslar** | Tolerans çerçevesini, datumları ve şemayı açıklamalarıyla gösterir. | — |
| **Tolerans yığılması** | Ölçü zincirinin toplam toleransını ve her ölçünün katkısını hesaplar. | Resimden okuma için |
| **Cıvata hesabı** | Cıvatalı bağlantının statik dayanımını ve emniyetini kontrol eder. | — |
| **Hızlı tork hesabı** | Sıkma torkunu ve ön yükü hesaplar. | — |
| **Kaynak dikişi hesabı** | Köşe kaynağını yönsel ve basitleştirilmiş yöntemle ön boyutlandırır. | — |
| **Rulman ömrü** | Yedi rulman çeşidinde nominal ömrü ve güvenilirlik etkisini hesaplar; SKF kataloğundan uygun rulmanları önerir. | — |
| **Ağırlık hesabı** | Kesit ve malzemeden toplam ağırlığı verir. | — |
| **Nesting · Sac maliyeti** | DXF/DWG parçalarını levhalara yerleştirir; fire, maliyet, DXF, Excel ve PDF çıktısı verir. | — |
| **Akıllı parça bölme** | Levhaya sığmayan flanş ve halkaları delikleri koruyarak segmentlere böler. | — |
| **Hidrolik ünite** | Silindirden yola çıkıp motor, pompa, hat, tank ve soğutucu ihtiyacını hesaplar. | — |
| **Profil kesim** | Profil kesimlerini eldeki çubuk ve artıklara dağıtır, kesim listesi hazırlar. | Modelden liste için |

### 🏭 Üretim

| Araç | Ne işe yarar? | SOLIDWORKS |
| --- | --- | :---: |
| **Parametrik mil** | Kademeli mili kama, segman, pah ve radyüsüyle tasarlayıp katı modelini çizer. | Katı model için |
| **İmalat uygunluğu** | DXF çizim hatalarını ve seçilen ayarlara göre kesim ile büküm ölçülerini kontrol eder. | — |
| **Sac açınımı** | Silindir, koni, redüksiyon, dirsek, kanal gibi şekillerin açınımını hesaplar. | — |
| **Abkant simülasyonu** | Büküm sırasını, takımları ve hareket çarpışmalarını 3B olarak inceler. | Aktif parça için |
| **Otomatik teknik resim** | Parça veya montajdan ölçülü, düzenlenebilir SLDDRW üretir. | ✔ |

### ⚙️ Makine Elemanları

| Araç | Ne işe yarar? | SOLIDWORKS |
| --- | --- | :---: |
| **Dişli hesabı** | Dişli geometrisini hesaplar, hareketini gösterir, DXF/STEP çıktısı verir. | — |
| **Kayış–kasnak tasarımı** | Kayış boyu, sarım açısı ve kasnak çaplarını hesaplar; otomatik öneri sunar. | — |
| **Güç–devir hesabı** | Konveyör, elevatör, helezon, vinç, yürütme, karıştırıcı gibi 11 uygulamada motor gücünü, redüktör devrini ve momentini hesaplar; kalkış ve fren süresini verir. | — |

<p align="center">
  <img src="docs/readme/hydraulic_unit.png" alt="Hidrolik ünite" width="49%">
  <img src="docs/readme/dxf_dwg.png" alt="DXF / DWG" width="49%">
</p>

## Ekranı tanıma

- **Sol menü:** Araçlar dört grupta listelenir; arama kutusuyla bulunur.
- **Kaynak ve ayarlar:** Dosyaları, ölçüleri ve seçenekleri girersiniz.
- **Önizleme ve sonuçlar:** Parçayı, yerleşimi veya hesabı görürsünüz. Paneller
  arasındaki ayırıcıları sürükleyebilirsiniz.
- **Alt durum çubuğu:** İlerlemeyi ve hataları gösterir. Uzun açıklamalar
  **Ayrıntı**, aktarım kayıtları **Günlük** bölümündedir.

| Kısayol / komut | İşlevi |
| --- | --- |
| `Ctrl+K` | Araç aramasına geçer. |
| `Ctrl+B` | Sol menüyü daraltır veya genişletir. |
| `Ctrl+PgUp` / `Ctrl+PgDown` | Önceki veya sonraki araca geçer. |
| Tema listesi | Açık ve koyu tema arasında geçer. |
| Durdur | Yürüyen işi durdurur. Süren SOLIDWORKS çağrısının bitmesi beklenebilir. |

## Adım adım kullanım

Her başlığa tıklayarak açın.

<details>
<summary><b>Sac hattı: DXF'ten Nesting'e</b></summary>

Örnekte ana montajda 1,5 mm S235JR braketten 12 adet var. Sipariş için iki
takım ve %10 yedek gerekiyor.

1. **DXF / DWG → Aktif montajı tara** ile parçayı bulun. **Malzeme eşleme…**
   penceresinde SolidWorks adını doğrulanmış katalog malzemesine bağlayın.
   Tabloda montaj adedi 12 görünür.
2. **Seçili parçaları dışa aktar** ile DXF dosyalarını kaydedin. Ardından çıktı klasörünü boş bir
   Nesting projesine içe aktarın. **Takım / yedek…** penceresinde takım
   adedine 2, yedek yüzdesine 10 yazın. Parça listesinde *Adet* 12 ve
   *Toplam* 27 görünür.
3. **Sac ve fiyat yönetimi…** menüsünde 1,5 mm S235JR levhayı ve stok adedini
   seçin. **Kalınlığa göre kesim fiyatları…** tablosuna levhanın metre ve
   delme fiyatlarını, varsa kesim hızını ve delme süresini yazın.
4. **Yerleştir** ile plakaları oluşturun. **Dışa aktar** menüsünden Excel veya
   PDF alın ve parça birim fiyatı ile tahmini plaka kesim süresini inceleyin.
   Fiziksel kesim tamamlanınca **Kesimi stoğa işle…** ile levha çıkışını ve
   artık girişini kaydedin. **Hareketler…** penceresinden defteri kontrol edin.

[Canlı SolidWorks deneme listesi](docs/live-checks-2026-12.md)

</details>

<details>
<summary><b>📄 PDF aktarımı</b></summary>

![PDF aktarımı](docs/readme/pdf.png)

1. **PDF aktarımı** ekranında kaynak ve çıktı klasörünü seçin.
2. Alt klasörler de okunacaksa **Alt klasörleri tara** seçeneğini açın.
3. **Klasörü tara** ile bulunan `.SLDDRW` dosyalarını kontrol edin.
4. Mevcut PDF'leri yenileyecekseniz **Üzerine yaz** seçeneğini açın.
5. **Aktarımı başlat** düğmesine basın; sonuçları ve günlüğü inceleyin.

Her teknik resim için ayrı PDF oluşur; bir resmin bütün sayfaları aynı PDF'tedir.
Üst özette aktarılan, atlanan ve hatalı dosya sayıları, **Günlük** bölümünde dosya
bazlı açıklamalar bulunur.

</details>

<details>
<summary><b>📐 Otomatik teknik resim</b></summary>

1. **Üretim → Otomatik Teknik Resim** ekranında kayıtlı `.SLDPRT` veya `.SLDASM`
   dosyalarını ekleyin ya da **Aktif dosyayı al** komutunu kullanın. Kaynak
   modeli SOLIDWORKS'te güncelleyip kaydedin.
2. **Analiz et** ile modeli ve konfigürasyonu okuyun. **Taslak pafta**
   önizlemesinde görünüş yerlerini, ölçeği ve antet alanını inceleyin.
3. Pafta boyutunu, izdüşüm açısını, ölçeği ve çıktı klasörünü seçin. Firma
   şablonu varsa `.DRWDOT` şablonu ve `.SLDDRT` sayfa biçimini belirtin.
4. **Resimleri oluştur** ile düzenlenebilir `.SLDDRW` ve JSON raporu alın. PDF ve
   tek paftalı DXF isteğe bağlıdır.

Resim, modelde çizim için işaretlenen ölçüleri ve isteğe bağlı geometrik referans
ölçülerini kullanır. Kör ve kademeli delikler için kesit, küçük ayrıntılar için
detay görünüşü planlanır. Montajlara BOM ve balon eklenebilir. Çok gövdeli
saclarda her doğrulanmış gövde ayrı paftaya yerleşir.

Modül kaynak modeli otomatik kaydetmez. Ölçüleri, toleransları ve anteti
SOLIDWORKS'te kontrol edin.
[Canlı kabul kaydı](docs/automatic-drawing/LIVE_ACCEPTANCE.md) ·
[Bilinen sınırlar](docs/automatic-drawing/KNOWN_LIMITATIONS.md)

</details>

<details>
<summary><b>✂️ DXF ve DWG açınımı</b></summary>

![DXF / DWG](docs/readme/dxf_dwg.png)

1. Montaj adetleri kullanılacaksa SOLIDWORKS'te ana montajı ve doğru
   konfigürasyonu etkinleştirin.
2. **Aktif montajı tara**, **Dosya seç…** veya **Klasörü tara** ile sac
   gövdelerini listeleyin.
3. Kalınlıkları ve adetleri kontrol edin. Aynı dosyadaki farklı sac gövdeleri
   ayrı aktarılabilir.
4. Bir satıra tıklayıp **3D görünüş ve açınım önizlemesini** inceleyin. CAD
   dosyasını değiştirdiyseniz **Yenile** ile tekrar okuyun.
5. Çıktı klasörünü ve türü seçin; **Büküm çizgilerini ekle**, **Kalınlığa göre
   klasörle** ve adlandırma seçeneklerini ayarlayın.
6. Gövdeleri işaretleyip **Seçili parçaları dışa aktar** düğmesine basın.

Çıktı adı kalınlık ve adet içerebilir; örneğin `BRAKET - 1.5 mm - 12 adet.dxf`.
Bu dosyalar doğrudan Nesting'e eklenebilir. Çok gövdeli parçada her gövde ayrı
dosyaya gider.

**Malzeme eşleme…** SolidWorks'teki malzeme adını (ör. *Plain Carbon Steel*)
katalogdaki ada (ör. *S235JR*) bağlar; eşleme bir kez girilir, sonraki
aktarımlarda kullanılır.

**Aktarım listesi:** Her aktarım, çıktı klasörü için bir aktarım listesi tutar:
dosya başına kaynak, konfigürasyon, kalınlık, malzeme, adet, büküm sayısı ve
SHA-256. Liste çıktı klasörüne değil uygulamanın veri klasörüne
(`%APPDATA%\GOKWORKS\aktarim`) kaydedilir; çıktı klasöründe yalnız çizimler
görünür. Eski sürümlerin çıktı klasörüne yazdığı `GOKWORKS-aktarim.json`
okunmaya devam eder ve klasör yeniden aktarılınca oradan kaldırılır. Takım ve
yedek yalnız Nesting'de girilir. Nesting'e içe aktarırken bu liste dosya
adından önce okunur. Çıktı klasörü taşınır veya başka bilgisayara kopyalanırsa
liste bulunamaz ve değerler dosya adından okunur. Aynı klasöre yeniden
aktarınca değişen dosyalar günlükte listelenir.

Envanter taraması kaynakları kaydetmez. Önizleme ve aktarım, değiştirilmiş açık
SOLIDWORKS belgelerini ve ilgili montaj parçalarını kaydedebilir; kaydedilemeyen
belgenin sebebi günlükte yazar.

</details>

<details>
<summary><b>🧊 3D dosya aktarımı</b></summary>

![3D Dönüştürücü](docs/readme/cad_converter.png)

1. **Dosyaları seç…** veya **Kaynak klasörü seç…** ile `.SLDPRT` ve `.SLDASM`
   dosyalarını ekleyin.
2. Çıktı klasörünü ve STEP, Parasolid, IGES veya STL biçimlerini seçin.
3. Aktif, bütün ya da seçilen konfigürasyonları belirleyin.
4. Montajı tek dosya ya da bileşenleri ayrı aktarmayı seçin.
5. **Aktarımı başlat** düğmesine basın; her biçim kendi klasörüne kaydedilir.

STEP AP242, SOLIDWORKS MBD desteği ve uygun lisans gerektirir. Aktarım için açılan
pencereler işlem sonunda kapanır; önceden açık pencereleriniz korunur.

</details>

<details>
<summary><b>🌳 BOM ve Excel</b></summary>

![BOM · Ürün ağacı](docs/readme/bom.png)

1. SOLIDWORKS'te ana montajı etkinleştirin.
2. **Okuma modu** seçin: **Hızlı liste · ağırlıksız** ya da **Ağırlıklarla birlikte**.
3. **Montajı oku** ile parça listesini, ağacı ve uyarıları kontrol edin.
4. İzometrik görseller için **Excel’e parça görsellerini ekle** kutusunu işaretleyin.
5. **Excel kaydet** ile raporu kaydedin.

Excel, okunan montajın tamamını kapsar; ekrandaki filtreler raporu daraltmaz.

**Malzeme ve özellikleri oku** açıksa her parça için malzeme, istediğiniz özel
özellikler (*Özel özellik sütunları*, `;` ile ayrılır) ve kanıtıyla üretim türü
(sac, profil, satınalma/standart, talaşlı) okunur. Excel'de türe göre ayrı
sayfalar bulunur.

</details>

<details>
<summary><b>🏷️ Montaj dosyalarını yeniden adlandırma</b></summary>

![İsimlendirme aracı](docs/readme/naming.png)

1. Montaj klasörünü seçin; **Montajları bul** veya **Aktif montajı kullan** ile
   kaynak montajı belirleyin.
2. **Yeni paket klasörü** için yeni ya da boş bir klasör seçin.
3. **Dosyaları oku**, ardından ön/son ek, numaralandırma veya bul–değiştir
   kurallarını girip önizlemeyi kontrol edin.
4. **Paketi oluştur** ile montaj ve teknik resim bağlantıları korunmuş yeni
   paketi kaydedin.

**Parça no şablonu** yöntemi parçalara ürün ağacı konumuna göre numara verir;
varsayılan şablon `{proje}-{montaj:02}-{sira:03}` (ör. `PRJ-01-004`). Toolbox ve
kütüphane parçaları yeniden adlandırılmaz. **Parça No özelliğine yaz** açıksa
numara yalnız yeni paketteki dosyaların `Parça No` özelliğine yazılır; kaynak
dosyalara dokunulmaz.

</details>

<details>
<summary><b>🧩 Nesting ve sac maliyeti</b></summary>

![Nesting · Sac maliyeti](docs/readme/nesting.png)

1. **DXF ekle** ile DXF veya DWG seçin. Klasörü topluca okumak için
   **DOSYA → Klasör ve alt klasörlerden ekle…** komutunu kullanın.
2. Dosya adından önerilen kalınlık, adet, malzeme ve birimi kontrol edip
   **Kontrol ettim · İçe aktar** ile kabul edin.
3. **Sac ve fiyatlar…** bölümünde levha ölçüsünü, malzemesini, stok adedini ve
   fiyatını tanımlayın. Parça ve sacın malzeme–kalınlığı eşleşmelidir.
4. Kenar payını, parça aralığını, döndürmeyi ve kaliteyi ayarlayıp **Yerleştir**
   düğmesine basın. Arama sürerken en iyi doğrulanmış planı, levha sayısını,
   verimi ve fire alanını izleyin. **Durdur** son geçerli planı korur.
5. Plakaları inceleyin; **Dışa aktar** menüsünden DXF, Excel veya PDF alın.
   Projeyi **DOSYA → Kaydet…** ile saklayın.

**Dışa aktar → Kerf telafili takım yolu DXF’i…** her levha için doğrulanmış
kesici merkez yolunu yazar. Yerleşimde kullanılan kesim genişliğiyle dış hat
fireye doğru, delikler içe doğru ötelenir. Giriş ve çıkış çizgi veya yay olabilir.
Mikro bağlantılar dış yolda açık aralık olarak bırakılır. Ortak kesim seçilirse
karşılıklı telafili düz hat, iki tarafta da girilen kayma sınırına uyuyorsa
tek yola birleştirilir.

`KESIM-YOLU.csv` hareket yönünü, iç kontur önceliğini ve delme başlangıçlarını
gösterir. Sıra, uygun konturlar içinde yakın kesimleri ayırıp boş hareketi
kısaltmayı hedefler. `KESIM-HESABI.csv` levha başına yazılan kesim uzunluğunu,
delme sayısını, süreyi ve maliyeti verir. Kesim hızı ve delme süresi malzeme ve
kalınlık tablosundan alınır. CAM aktarımında telafili yola ikinci kerf telafisi
uygulamayın. Bitmiş ölçüler için nominal DXF komutu da kullanılabilir.

Ana yerleşim aramasını Sparrow yürütür. GOKWORKS özgün konturlarla sonucu
doğrular. NFP iyileştirmesi sol-alt temasları ve delik içlerini değerlendirir.
Kalan süre içinde benzetimli tavlama, parça sırası ve izinli açı adaylarını dener.
Çerçeveli toplu çizimlerde
parçalar ve adetler çizimden okunur. Nesting çıktısı doğrudan makine programı
değildir; CAM hazırlığında kontrol edin.

- **Takım / yedek…** talep adedinden üretim adedini hesaplar. *Adet* talebi,
  *Toplam* yerleştirilecek miktarı gösterir. Ortak ayar içeren bir DXF/DWG
  listesi boş projede bu ayarı kurar. Mevcut proje farklı ayar kullanıyorsa
  uygulama uyarı gösterir. Listede birden fazla ayar varsa gelen toplamlar
  sabit adet olarak alınır.
- **Parça özellikleri** bölümünde dönüş biçimini, ayna iznini, yerleşim önceliğini
  ve hadde eksenini belirleyebilirsiniz. Stok yetmediğinde yüksek öncelik önce
  değerlendirilir. Hadde ekseni DXF'in X yönünden, sac ekseni levhanın en
  yönünden ölçülür. Projedeki döndürme kapalıysa bütün parçalar 0° ile sınırlıdır.
- **Kalınlığa göre kesim fiyatları…** her malzeme–kalınlık için TL/m, TL/delme,
  kesim hızı ve isteğe bağlı delme süresi (sn) tutar. Satırı olmayan parça tek
  fiyatı kullanır ve raporda belirtilir. Hız girilince plaka başına tahmini
  kesim süresi raporlanır (hızlanma ve boş hareket dahil değildir). Tablo
  **CSV’den al… / CSV’ye ver…** ile başka bir bilgisayara taşınabilir.
- **Büküm · TL/büküm** ve **Abkant kurulumu** girilirse büküm sayısı bilinen
  parçalara büküm maliyeti eklenir. Raporda her parçanın birim fiyatı vardır;
  parça fiyatları kuruşu kuruşuna proje toplamını verir.
- Aynı malzeme iki adla (ör. *304* ve *AISI 304*) projede kalmışsa **Yerleştir**
  öncesinde birleştirmeyi önerir. Birleştirmeyi projede sonraki değişiklikten
  önce **Düzenle** menüsünden geri alabilirsiniz.
- **Çizim** sekmesinde `L` çizgi, `C` daire, `A` yay, `REC` dikdörtgen
  ve `F` radyüs komutudur. Noktalar `X,Y`, `@X,Y` veya `@mesafe<açı`
  olarak girilebilir. **F3** nesne yakalamayı, **F8** Ortho'yu, **F12** dinamik
  girişi açıp kapatır. **Ctrl+Z / Ctrl+Y** geri alır ve yineler. Komut
  satırında `?` ile kılavuzu açın, kapalı konturu **Nesting’e aktar** ile
  parça listesine ekleyin.
- **Kesimi stoğa işle…** kullanılan levhaları ve kalan artıkları deftere yazar.
  **Sac ve fiyat yönetimi… → Hareketler…** defteri CSV veya Excel olarak verir.
  Ayarlardaki stok ile defter bakiyesi farklıysa iki miktar da gösterilir.
- **Etiketli plaka DXF’i…** parça kodu, sıra/toplam, malzeme, kalınlık ve
  proje adını `ETIKET` markalama katmanına yazar. Sığmayan etiketler
  `ETIKETLER.csv` dosyasında görünür. **Parça etiketleri PDF → A4 etiketler…**
  aynı bilgileri 3 sütun × 8 satır olarak basar. QR kodu için ayrı komut vardır.
- **Kesim önerili plaka DXF’i…** düz kenara giriş çizgisi ve seçilen sayıda
  mikro bağlantı işareti ekler. Öneri katmanları `GIRIS_ONERI` ve
  `MIKRO_BAGLANTI_ONERI` adını taşır. Kesim konturları açık boşluk olmadan
  yazılır. Önerileri CAM'de kontrol edip uygulayın.

</details>

<details>
<summary><b>🔪 Akıllı parça bölme</b></summary>

![Akıllı Parça Bölme](docs/readme/smart_splitting.png)

1. **DXF/DWG ekle…** ile dosya seçin ya da Nesting'deki parçayı **Nesting’den al**
   ile getirin.
2. Segment sayısını, bölme yöntemini ve merkezi seçin; gerekirse delik mesafesi
   ve yasaklı bölgeleri girin.
3. **Parçayı Böl** veya **Tümünü Böl** ile bölün. **Fireyi Optimize Et** farklı
   bölmeleri gerçek yerleşimde karşılaştırır.
4. Segmentleri **DXF Dışa Aktar** ile kaydedin ya da **Nesting’e Aktar** ile gönderin.

Sonuç geometrik bir ön kontroldür; bağlantı dayanımı hesaplanmaz.

</details>

<details>
<summary><b>📏 Profil kesim</b></summary>

![Profil kesim](docs/readme/profile_cutting.png)

1. **Parça ekle** ile profil, malzeme, boy ve adedi girin.
2. Çubuk boyunu (6 metre için **6000 mm**), testere payını ve uç düzeltmesini tanımlayın.
3. **Stok** sekmesine eldeki çubukları ve artıkları ekleyin. Plan önce artıkları,
   sonra tam boyları kullanır; eksikleri **Satın alınacak** olarak listeler.
4. **Kesim planını hesapla** ile sonucu inceleyin. Kesim bitince **Kesildi:
   stoğu güncelle** artanları stoğa ekler.
5. Kesim listesini PDF, Excel veya CSV olarak alın.

İlk deneme için **Örnekle dene**: 1200 mm'den 4 ve 800 mm'den 6 adet, 6000 mm
çubuk ve 3 mm testere payıyla 2 çubuk eder.

İki ucu aynı açıda
gönyeli parçalar ard arda gelince ikinci parça çevrilerek tek testere kesimi
paylaşılır; kazanç plana ve kesim listesine yazılır, çevrilen parçalar işaretlenir.

</details>

<details>
<summary><b>🔩 Parametrik mil</b></summary>

![Parametrik mil](docs/readme/shaft_generator.png)

1. Kademeleri soldan sağa çap ve boylarıyla tanımlayın.
2. Segman, kama, pah, radyüs gibi işlemleri seçip **İşlemi ekle**'ye basın.
3. **Toplu pah / radyüs…** ile bütün uç ve omuzlara tek seferde uygulayın.
4. Önizlemeyi kontrol edip **SOLIDWORKS'TE ÇİZ** ya da **SLDPRT oluştur ve kaydet…**
   komutunu kullanın.

</details>

<details>
<summary><b>↩️ K faktörü ve yarıçap</b></summary>

![K faktörü / yarıçap](docs/readme/k_factor.png)

1. Bağımsız büküm hesabı ya da montaja atama işlemini seçin.
2. **Manuel K / R** bölümünde kalınlık, K faktörü ve iç yarıçapı tanımlayın.
3. **Montajı tara** ile eşleşmeleri kontrol edip **Montaja K/R uygula** ile atayın.

Kaydetme seçeneği başlangıçta kapalıdır; yalnız eşleşen sac parçalar işlenir.

**Atölye tablosuna yaz**, ölçtüğünüz K faktörü, iç yarıçap ve geri yaylanma
değerini malzeme–kalınlık–V açıklığı için atölye büküm tablosuna kaydeder. Sac
açınımı ve Abkant simülasyonu aynı tabloyu okur; tabloda satır yoksa
yaklaşık hesap kullanılır ve bu belirtilir.

</details>

<details>
<summary><b>📊 Tolerans yığılması</b></summary>

![Tolerans yığılması](docs/readme/tolerance_stack.png)

1. Ölçüleri elle girin ya da teknik resimden okuyun.
2. Ölçüleri **+ Topla** ve **− Çıkar** ile zincire alın; yönleri ve referansı kontrol edin.
3. **Hesapla** ile sonuçları ve katkıları inceleyin; PDF/Excel raporu alın.

</details>

<details>
<summary><b>🌀 Sac açınımı</b></summary>

![Sac Açınımı](docs/readme/sheet_unfolding.png)

1. Silindir, koni, redüksiyon, kare–yuvarlak geçiş, dirsek, kanal gibi şekil
   ailelerinden birini seçin.
2. Ölçüleri, ölçü yüzeyini, malzemeyi, kalınlığı ve birleşim tipini girin.
3. Açınım ölçüsünü, alanı, kesim boyunu ve kütleyi 3D ve açınım görünümüyle inceleyin.
4. **DXF, PDF, STEP** veya **Toplu ZIP** olarak kaydedin ya da **Nesting'e gönder**.

</details>

<details>
<summary><b>🛠️ Abkant simülasyonu</b></summary>

1. **Demoyu aç** ile örnek seçin ya da **Aktif SolidWorks Parçasını Al** ile sac modeli okuyun.
2. Bükümleri sıraya koyun; her adıma üst bıçak ve alt kalıp atayın. Kendi
   kesitinizi **DXF takım ekle…** ile yükleyin.
3. **Hareketi kontrol et** ile yaklaşma, büküm ve geri çekilme pozlarını, çarpışmaları inceleyin.
4. **Büküm Föyü PDF** veya **Video MP4** olarak kaydedin.

Her büküm kartında **tonaj ve hat yükü** (yaklaşık formül; Rm boşsa katalogdaki
üst sınır) ile **geri yaylanma** tahmini görünür; takım sınırı aşılırsa kart
uyarı verir. **Sıra öner** takım değişimi ve parça çevirmeye göre adayları
sıralar, en iyi üçünü çarpışma kontrolünden geçirir; öneri kabul edilmeden
sıranız değişmez.

</details>

<details>
<summary><b>🔍 DFM ve imalat uygunluğu</b></summary>

![İmalat uygunluğu](docs/readme/dfm_analyzer.png)

1. DXF'i seçin. Dosya birim içermiyorsa **Birim yoksa** alanından belirtin.
2. **Çizim hataları** ile başlayın. Kesim ve büküm ölçülerini görmek için örnek
   ayarları seçin veya **Ayrıntılı ayarlar** bölümünden atölyenizin JSON ayarlarını açın.
3. **Kontrol et** ile başlayın. Bir bulgu seçip ölçülen yeri, kullanılan sınırı ve
   ölçüm yöntemini inceleyin. **Kontroller** sekmesinde eksik veri nedeniyle
   yapılamayan kontrolleri görün. Sonucu JSON veya CSV olarak kaydedebilirsiniz.

- **Çizim** açık, kopya, üst üste binen ve kesişen hatları arar. Kısa çizgi ve
  kontrol sırasında birleştirilen uçlar için seçili ayarlardaki mesafeleri gösterir.
- **Kesim** yuvarlak delik çapını, iç boşlukları, kenara ve diğer deliklere en kısa
  mesafeleri, ince çıkıntıları, dar çentikleri ve tablaya sığmayı kontrol eder.
  Malzeme listesi ve kalınlık aralığı varsa girilen bilgilerle karşılaştırılır.
- **Büküm** `BEND` / `BÜKÜM` katmanındaki geçerli düz büküm çizgilerini kullanır.
  Deliğe olan en kısa mesafeyi, düz açınımdaki flanş boyunu ve büküm ucuna yakın
  içbükey kenarları ölçer. Kalıp V açıklığı, iç yarıçap, malzeme ve büküm açısı
  üretim öncesinde ayrıca değerlendirilir.

`min_mm` sabit alt sınırı, `factor_t` sac kalınlığıyla çarpılan katsayıyı belirtir.
İkisi birlikte tanımlıysa büyük değer kullanılır. `reference` alanı sınırın
kaynağını gösterir. Paketteki örnek sınırlar ve tabla ölçüsü kontrolün nasıl
çalıştığını gösterir. Üretim kararı için makine, takım ve malzemeye ait sınırlar gerekir.

</details>

<details>
<summary><b>💧 Hidrolik ünite</b></summary>

![Hidrolik ünite](docs/readme/hydraulic_unit.png)

1. **Pratik hesap** ekranında piston çapını, mil çapını ve stroku girin.
2. İtme kuvvetini, ileri–geri sürelerini ve bekleme süresini yazın.
3. **Ünite ihtiyacını hesapla** ile motor gücünü, pompa debisini, basıncı, tank
   hacmini, hat çapını ve soğutma ihtiyacını görün; PDF veya Excel alın.

Burkulma kontrolü narinliğe göre Euler ya da Tetmajer ile yapılır; hat kayıpları
Darcy–Weisbach ile hesaplanır. Çok silindirli projeler, pompa, yağ, tank ve
akümülatör seçenekleri **Ayrıntılı ayarlar** görünümündedir. Projeler `.gwhyd`
olarak kaydedilir. Sonuçlar ön boyutlandırma içindir.

</details>

<details>
<summary><b>⚙️ Dişli hesabı</b></summary>

![Dişli Hesaplama](docs/readme/gear_calculator.png)

1. Dişli türünü seçin; başlangıç için **Dış düz · Evolvent** uygundur.
2. Modül, diş sayıları, genişlik, delik çapları ve işletme değerlerini girin.
3. **Hesapla / Güncelle** ile sonuçları ve 2D hareketi inceleyin.
4. **Gerçek katıdan 3D önizleme**, **DXF kaydet** veya **STEP kaydet** komutlarını kullanın.

</details>

<details>
<summary><b>🔁 Kayış–kasnak tasarımı</b></summary>

![Kayış–Kasnak Tasarımı](docs/readme/belt_drive.png)

1. Kayış türünü (V, triger/senkron vb.) seçin.
2. **Manuel** sekmesinde kasnak çaplarını, devri ve eksen mesafesini girin.
3. **Otomatik tasarım** sekmesi güç ve devirlerden kasnak çapı ile kayış boyu önerir.

</details>

<details>
<summary><b>⚡ Güç–devir hesabı</b></summary>

1. Üstteki hareketli kartlardan uygulamayı seçin (konveyör, kovalı elevatör, helezon, döner tabla,
   döner silindir, halatlı kaldırıcı, yürütme, vidalı kaldırıcı, sıvı karıştırıcı, tel çekme, haddeleme).
2. Sol tarafta yalnız o uygulamanın değerleri görünür; her alanın ipucunda ne girileceği yazar.
3. Sağda gereken motor gücü, redüktör çıkış devri ve momenti, önerilen motor ve devir oranı çıkar.
   **Hesap ayrıntıları ve rapor** bölümünde değer ve birim ayrı sütunlardadır.
   **Canlı şema** örnek bir çalışma çevrimi gösterir. Vinç ve yürütmede kırmızı işaret freni gösterir.
   Hareketi *Hareketli şemalar* kutusuyla kapatabilirsiniz.
4. *Motor ve fren* bölümünde motor gücünü, devrini ve freni elle seçerek kalkış süresini ve duruş yolunu
   karşılaştırın. Formüller ve kabuller için [docs/power-drive.md](docs/power-drive.md).

</details>

<details>
<summary><b>🧰 Diğer hesap araçları</b></summary>

| ISO geçme toleransları | Geometrik toleranslar |
| --- | --- |
| ![ISO geçme toleransları](docs/readme/iso_fits.png) | ![Geometrik toleranslar](docs/readme/geometric_tolerances.png) |

| Cıvata hesabı | Hızlı tork hesabı | Ağırlık hesabı |
| --- | --- | --- |
| ![Cıvata hesabı](docs/readme/bolt.png) | ![Hızlı tork hesabı](docs/readme/bolt_torque.png) | ![Ağırlık hesabı](docs/readme/weight.png) |

- **ISO geçme:** Nominal çap ve delik/mil sınıflarını seçin; limitleri ve geçme aralığını okuyun.
- **Geometrik toleranslar:** Özelliği, değeri ve datumları girin; çerçeveyi ve açıklamayı inceleyin.
- **Cıvata hesabı:** Çap, sınıf, adet ve yükleri girin; emniyet sonuçlarını inceleyin.
  **Ön yük ve sıkma momenti** bölümünde sürtünme, sıkma faktörü ve oturma
  girdileriyle montaj ön yükünü ve momenti tahmin edin.
- **Hızlı tork:** Çap, sınıf, diş tipi ve bağlantı koşullarını seçin; tork ve ön yükü okuyun.
- **Kaynak dikişi:** Malzemeyi, kaynak yöntemini (MAG, MIG, örtülü elektrot, TIG,
  tozaltı, lazer, lazer hibrit, plazma; ISO 4063 numarasıyla), kaynak ölçüsünü (boğaz a veya bacak z), dikiş
  boyunu ve sayısını, yükü de kN veya kg olarak *dikiş boyunca* ve *dikişe dik* girin.
  *Kaynak ve yükler* çizimi kesiti ve kuvvet yönlerini, *Sonuç* sekmesi dikişin
  gücünün ne kadarının kullanıldığını, taşıyabileceği yükü ve yetmezse hangi boğaz
  ya da dikiş boyunun yeteceğini sade dille gösterir.
- **Rulman ömrü:** Dinamik yük kapasitesini, radyal/eksenel yükleri, üreticinin
  X/Y katsayılarını ve devri girin. Nominal ömrü ve seçilen güvenilirlikteki
  ömrü saat ve yıl olarak okuyun. *Rulman ve yükler* çizimi yüklerin yönünü ve
  eşdeğer yükün C'ye oranını, *Güvenilirlik ve ömür* grafiği her güvenilirlik
  düzeyindeki ömrü gösterir. Alanların üzerine gelince değerin nereden
  alınacağı yazar; *Nasıl kullanılır?*, *Değerler nereden alınır?*,
  *Formüller* ve *Rulman çeşitleri* bölümleri sayfada açılır.
  **Rulman seçici:** Mil çapını, rulman çeşidini (ya da *Tümü*) ve istenen ömrü
  girin. *Uygun rulmanlar* sekmesi aynı yük, devir ve güvenilirlikle SKF standart
  serilerini (sabit bilyalı 60/62/63, eğik bilyalı 72/73 B, oynak bilyalı 12/22,
  silindirik makaralı NU 2/NU 3, konik makaralı 302/303/322, oynak makaralı
  222/223, eksenel bilyalı 511/512; delik 10-100 mm) karşılaştırır. Ömrü ve sınır
  devri yeten rulmanlar en küçük dış çaptan başlayarak üstte, yetmeyenler
  nedeniyle altta listelenir. Seçili rulman *hesaba aktar* ile türü, C değeri ve
  bu yüklere göre X/Y katsayılarıyla hesaba yazılır. Statik güvenlik, yağlama ve
  karşı rulmandan gelen eksenel kuvvet ayrıca denetlenmelidir.
- **Ağırlık:** Malzeme, kesit, ölçü ve adedi girin.

</details>

> ⚠️ **Önemli:** Hesap ve CAD çıktıları ön boyutlandırma ve kontrol içindir.
> Ölçüleri, birimleri ve kabulleri üretimden önce kontrol edin; cıvata ve tork
> hesaplarında üretici şartnamelerini, kesim çıktılarında CAM hazırlığını esas alın.

<details>
<summary><b>Hata raporu ZIP'i</b></summary>

1. Sorunun yaşandığı sayfa açıkken **Hakkında** penceresini açın.
2. **Hata raporu oluştur…** ile ZIP dosyasını kaydedin. Kullanıcı adı ve
   dosya yollarını maskeleyen seçenek başlangıçta açıktır.
3. ZIP, uygulama sürümünü, açık sayfayı ve son günlükleri içerir. Bildirime
   sorunu yeniden oluşturmak için izlediğiniz adımları ekleyin.

</details>

## Projeler ve kaydedilen tercihler

Klasör seçimleri, görünüm tercihleri, Nesting sac tanımları ve profil stok listesi
hatırlanır. Nesting, Profil kesim, Parametrik mil, Tolerans yığılması, Sac
açınımı, Hidrolik ünite ve Kayış–kasnak çalışmaları proje dosyası olarak
kaydedilir. Kaydedilmemiş değişiklik varsa çıkarken sorulur; beklenmedik
kapanıştan sonra kurtarma kopyası önerilir.

Windows hata günlükleri `%LOCALAPPDATA%\GOKWORKS\logs` klasöründedir.

## Sorun giderme

| Karşılaşılan durum | Kontrol edilecekler |
| --- | --- |
| SOLIDWORKS bağlantısı kurulamıyor | SOLIDWORKS'ün açık olduğunu ve iki uygulamanın aynı Windows kullanıcısı ve yetki seviyesinde çalıştığını kontrol edin. Alt çubuktaki **Bağlantıyı kontrol et** komutunu kullanın. |
| Yanlış parça, adet veya konfigürasyon okunuyor | Doğru ana montajı ve konfigürasyonu etkinleştirip yeniden tarayın. |
| DXF/DWG'de parça sac olarak tanınmıyor | Konfigürasyonda gerçek sac gövdesi ve açınım olduğunu kontrol edin; modeli **Ctrl+Q** ile güncelleyip tekrar tarayın. |
| Aynı dosya yeniden aktarılmıyor | Çıktı klasöründe dosya olup olmadığını ve **Üzerine yaz** seçimini kontrol edin. |
| Nesting'de bazı parçalar yerleşmiyor | Malzeme–kalınlık eşleşmesini, levha ölçüsünü, stok adedini ve payları kontrol edin. |
| DWG eklenemiyor veya kontur eksik | Durum satırındaki hatayı okuyun. Bazı yeni DWG nesneleri atlanabilir; dosyayı CAD programında DXF olarak kaydedip ekleyin. |
| BOM Excel'inde görsel yok | **Excel’e parça görsellerini ekle** seçeneğini ve ilgili satırdaki açıklamayı kontrol edin. |
| Durdur'a bastıktan sonra bekliyor | Süren SOLIDWORKS çağrısının bitmesi gerekebilir; durum çubuğunu izleyin. |
| Python bir modülü bulamıyor | Doğru `.venv` yorumlayıcısını kullandığınızı kontrol edip bağımlılıkları yeniden kurun. |

Hata bildirirken modülü, **Hakkında** ekranındaki sürümü, yaptığınız işlemi ve
**Ayrıntı / Günlük** metnini [e-postayla](mailto:orhan@gokworks.com)
gönderin.

## Kaynak koddan çalıştırma

Windows'ta **Python 3.13, 64 bit** gerekir. Depoyu klonlayın ya da
**Code → Download ZIP** ile indirin. Proje klasöründe sırayla çalıştırın:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Sonraki açılışlarda yalnız son komut yeterlidir. `spyrrow` bağımlılığı kaynaktan
derlendiği için Git, Rust 1.90+ ve Windows C++ derleme araçları gerekir.

**PyCharm:** Yorumlayıcı olarak `.venv\Scripts\python.exe`, çalıştırma
ayarında **Script path** olarak `main.py`, **Working directory** olarak proje
klasörünü seçin.

**Güncelleme:**

```powershell
git pull origin main
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### EXE oluşturma

```powershell
.\.venv\Scripts\python.exe -m pip install -r packaging\windows-requirements.txt
.\.venv\Scripts\python.exe packaging\build_windows.py
```

Çıktı **`dist\GOKWORKS.exe`** olur; tek başına taşınabilir. Bu işlem bir yere yayın yapmaz.

### Testler

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest modules/hydraulic_unit/tests -q
```

Gerçek SOLIDWORKS senaryoları [canlı kabul rehberinde](docs/automatic-drawing/LIVE_ACCEPTANCE.md) anlatılır.

## Lisanslar

### GOKWORKS

**© 2026 Orhan Gökkızıl — GOKWORKS.** Uygulama ücretsiz indirilip kullanılabilir.
GOKWORKS'ün kendi kaynak kodu için bu depoda bir açık kaynak lisans dosyası
(`LICENSE`) **yoktur**; bu nedenle kodun telif hakları geliştiriciye aittir.
Kodu kopyalamak, değiştirmek veya yeniden dağıtmak için önce
[iletişime geçin](mailto:orhan@gokworks.com).

Yazılım garanti verilmeden sunulur. Hesapların, teknik verilerin ve CAD
çıktılarının doğruluğunu kontrol etmek kullanıcının sorumluluğundadır.

### Üçüncü taraf bileşenler

Uygulamayla dağıtılan bileşenler kendi lisanslarına tabidir ve bu lisansların
size tanıdığı haklar (kaynak koda erişim, LGPL kitaplıklarını değiştirme dahil)
GOKWORKS tarafından kısıtlanmaz. Lisans metinleri uygulamadaki **Lisanslar**
ekranından okunabilir ve dışa aktarılabilir; depoda
[`packaging/licenses/`](packaging/licenses) klasöründedir.

| Bileşen | Sürüm | Lisans | Kullanım |
| --- | --- | --- | --- |
| Python | 3.13 | PSF | Çalışma zamanı (EXE içinde) |
| PySide6 / Qt (Core, Gui, Widgets, PDF) | 6.10.3 | LGPL-3.0 | Arayüz ve PDF önizleme |
| ezdxf | 1.4.3 | MIT | DXF okuma/yazma |
| Shapely / GEOS | 2.1.2 | BSD-3-Clause / LGPL-2.1 | Geometri, nesting, bölme |
| openpyxl | 3.1.5 | MIT | Excel raporları |
| [Segno](https://pypi.org/project/segno/1.6.6/) | 1.6.6 | BSD-3-Clause | Nesting etiket PDF'inde isteğe bağlı QR kodu |
| Pillow | 13.0.0 | MIT-CMU | Görseller |
| pywin32 | 312 | PSF tarzı | SOLIDWORKS COM bağlantısı |
| cadquery-ocp-novtk / OCCT | 8.0.1.1.0 / 8.0.1 | Apache-2.0 / LGPL-2.1 + OCCT istisnası | STEP ve katı model işlemleri |
| spyrrow / Sparrow | 0.10.0 / 0.3.0 | MIT | Sac yerleşimi başlangıç planı |
| jagua-rs | 1.0.0 | MPL-2.0 | Sparrow'un geometri çekirdeği (kaynak arşivi pakette) |
| PackingSolver | `51ea17c` | MIT (bağlı kütüphaneler: EPL-1.0, Boost, HiGHS vb.) | Sonlu levha araması; ayrı süreç olarak çalışır |
| GNU LibreDWG (`dwg2dxf`) | 0.13.3 | GPL-3.0-or-later | DWG okuma; ayrı program olarak çalışır, GOKWORKS koduna bağlanmaz ([bildirim](packaging/licenses/LibreDWG-NOTICE.txt)) |
| Hershey Roman Simplex | — | Hershey bildirimi | Nesting parça markalama yazı tipi ([bildirim](packaging/licenses/HERSHEY-NOTICE.txt)) |
| PyInstaller | 6.16.0 | GPL-2.0+ ve bootloader istisnası | Yalnız EXE oluşturma; uygulamayı GPL yapmaz |
| pytest, pytest-qt, pytest-timeout | — | MIT | Yalnız geliştirme ve test |

Sac açınımı ve abkant takım tanıma gibi bazı yordamlar MIT lisanslı açık kaynak
projelerden uyarlanmıştır; telif bildirimleri ilgili lisans klasörlerinde korunur.
Kaynak sürümleri, hash'ler ve ayrıntılar
[üçüncü taraf bildirimlerinde](docs/THIRD_PARTY_NOTICES.md) yazılıdır.

### Markalar

SOLIDWORKS, Dassault Systèmes'in veya bağlı şirketlerinin tescilli markasıdır.
GOKWORKS, Dassault Systèmes ile bağlantılı değildir ve onun tarafından
onaylanmamıştır. SOLIDWORKS gerektiren işlevler kullanıcının kendi lisanslı
kurulumunu kullanır; GOKWORKS SOLIDWORKS dağıtmaz. GÖK markası, CAD dosyaları ve
standart metinlerinin hakları ilgili sahiplerindedir; uygulama ISO/ASME
standartlarının tam metnini dağıtmaz.

## İletişim

Soru, öneri ve hata bildirimleri için:

- 👤 **Geliştirici:** Orhan Gökkızıl
- 📧 **E-posta:** [orhan@gokworks.com](mailto:orhan@gokworks.com)
- 💼 **LinkedIn:** [Orhan Gökkızıl](https://www.linkedin.com/in/orhan-g%C3%B6kk%C4%B1z%C4%B1l/)
- 🌐 **Web:** [gokworks.com](https://gokworks.com)
- 🐙 **GitHub:** [gkkizil/gokworks](https://github.com/gkkizil/gokworks)

Bu bağlantılar uygulamanın sol altındaki **İletişim** bölümünde de bulunur.
