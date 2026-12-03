# GOKWORKS geliştirme hedefi · ilerleme kaydı

Kaynak: `gelistirme-hedefi.md` (sac ve profil hattında elle yeniden girilen
bilgiyi azaltma). Her madde ayrı commit dizisi olarak `agent/claude` dalında
ilerler; dal, `agent-integration` iş akışıyla main'e otomatik birleşir.

Test ortamı: Windows, `../gokworks/.venv`, `QT_QPA_PLATFORM=offscreen`,
`pytest --timeout=120`. Bilinen ortam hatası:
`test_native_windows_navigation_preserves_the_main_window_handle` (eski kodda da düşer).

## S1 · Takım ve yedek adedi — bitti
- Dal / PR: `agent/claude`
- Plan: ortak hesap `shared/order_quantity.py` (`OrderQuantity`):
  toplam = ⌈adet × takım × (1 + %yedek/100)⌉ + sabit yedek. Kesirli hesap
  (`Fraction`) yuvarlama hatası vermez. Üç sayfa aynı hesabı kullanır.
- Değişen dosyalar:
  - `shared/order_quantity.py` (yeni), `tests/test_order_quantity.py` (yeni)
  - DXF/DWG: `inventory.py` (`plan_destinations(order=)`), `exporter.py`
    (`export_parts`/`export_selection` `order=`), `table.py` (Montaj adedi +
    Toplam adet sütunu), `ui.py` (Takım adedi, Yedek · %, Yedek · adet; CSV'de
    Toplam adet). Ayarlar kalıcıdır (`dxf_dwg_order_*`).
  - Nesting: `models.py` (`Project.order`, `Part.base_quantity`, `ordered`,
    `apply_order`), `storage.py` (takım/yedek kullanılırsa biçim sürümü 2; eski
    sürüm 1 dosyaları okunur ve kullanılmıyorsa sürüm 1 yazılır),
    `ui.py` (Takım / yedek… düğmesi, Toplam sütunu), `workspace_models.py`.
  - Profil kesim: `models.py` (`Project.sets/spare_percent/spare_fixed`,
    `total`), `optimizer.py`, `cutlist.py`, `storage.py` (sürüm 2 kuralı aynı),
    `ui.py` (Takım ve yedek alanları, Toplam sütunu).
- Testler: `tests/test_order_quantity.py` 5, DXF 490 geçti (+3 yeni),
  profil kesim 173 geçti (+4 yeni), Nesting yeni testleri 4 geçti.
- Uygulanan varsayılanlar: Yedek iki alan (yüzde ve sabit adet), sonuç yukarı
  yuvarlanır, varsayılan 0 — **varsayılan, kullanıcı onayı bekliyor**.
- Davranış notları: Nesting'de "Adet" talep adedi olarak kalır, yerleşim
  "Toplam" ile yapılır. DXF dosya adındaki adet toplam adettir; aynı dosyalar
  Nesting'e alınırken Nesting'de ayrıca takım girilirse ikinci kez çarpılır.
- Canlı SolidWorks doğrulaması: gerekmez (adlandırma COM'dan bağımsız).

## M1 · Kalınlığa göre kesim ve delme fiyatı — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: `modules/nesting/models.py` (`Operations.price_table`,
  `validate_price_table`), `accounting.py` (fiyat grupları, parça başı kesim/
  delme payı, plaka başı tahmini süre), `storage.py`, `report.py` (Excel:
  Kesim fiyatları sayfası, Saclar'da tahmini süre, tek fiyata düşen parçalar),
  `pdf_report.py`, `price_table_ui.py` (yeni), `ui.py` (maliyet formunda
  "Kalınlığa göre kesim fiyatları…").
- Testler: `modules/nesting/tests/test_price_table.py` 6 geçti; Nesting
  takımı 710 geçti (tek düşen eski-karma testi, yeni isteğe bağlı alanlar
  için güncellendi ve geçiyor).
- Uygulanan varsayılanlar: satır = malzeme, kalınlık mm, TL/m, TL/delme,
  kesim hızı m/dk (boş olabilir); satır bulunmazsa tek fiyat kullanılır ve
  raporda yazılır — **varsayılan, kullanıcı onayı bekliyor**.
- Not: tablosuz projeler kuruşu kuruşuna eski sonucu verir. Tahmini süre
  yalnız kontur uzunluğu / hızdır (delme, ivmelenme, boş hareket dahil değil).
- Canlı SolidWorks doğrulaması: gerekmez.

## S4 · Büküm çizgisi katmanı — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: `shared/dxf_layers.py` (yeni, tek kural),
  `modules/dfm_analyzer/importers/dxf.py` (ortak kuralı kullanır),
  `modules/nesting/dxf_import.py`, `drawing_import.py`, `import_plan.py`,
  `storage.py`, `ui.py` ("Büküm çizgilerini markalama olarak işle").
- Testler: `modules/nesting/tests/test_bend_layers.py` 5 geçti; DFM testleri geçti.
- Davranış: BEND/BÜKÜM içeren katmanlar artık Nesting'de varsayılan olarak
  kesim konturuna alınmaz (önceden açık kontur hatası verirdi); parça notunda yazar.
- Canlı SolidWorks doğrulaması: gerekmez; SOLIDWORKS'ün gerçek katman adları
  (ör. BEND_LINES) bir dışa aktarımla görülebilir.

## K2 · Tonaj ve hat yükü — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: `shared/materials.py` (yeni; S3'ün temeli: ad, eş adlar,
  yoğunluk, Rm aralığı, kaynak), `modules/press_brake/tonnage.py` (yeni),
  `cards.py` (tonaj uyarısı durumu ve çipi), `coverage.py` (tonaj "kısmi"),
  `report.py` (operatör PDF'inde tonaj satırı), `ui.py` (Rm alanı, kartta kN,
  takım verisinde tonaj/sınır).
- Formül: F[kN] ≈ 1,42 · Rm · t² · L / (1000 · V); hat yükü F / L[m];
  sınır = üst bıçak ve alt kalıbın küçük hat yükü beyanı (ton/m → kN/m ×9,80665).
- Testler: `modules/press_brake/tests/test_tonnage.py` 6, `tests/test_material_catalog.py` 2;
  abkant takımı geçti (kart durum testi yeni uyarı için güncellendi).
- Uygulanan varsayılanlar: Rm katalog aralığının üst sınırı (tonaj için
  ihtiyatlı); katalogda olmayan malzemede kullanıcı Rm girer. Malzeme adları ve
  Rm aralıkları standart tablolarından — **varsayılan, kullanıcı onayı bekliyor**;
  sertifika değeri esastır.
- Canlı SolidWorks doğrulaması: SOLIDWORKS'ten okunan malzeme adının katalogla
  eşleştiği bir parçada tonaj satırı görülmeli (ör. S235JR).

## M2 · Parça birim fiyatı — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: `modules/nesting/accounting.py` (örnek başına kesim/delme
  payı M1'den; hazırlık + sabit gider yerleşen adet oranında; kâr ve KDV
  maliyet oranında; `part_summary`'de malzeme, kesim, delme, hazırlık payı,
  ara toplam, kâr, KDV, toplam, birim fiyat), `report.py` (Excel Parça özeti
  sütunları + TOPLAM satırı), `pdf_report.py`.
- Testler: `test_price_table.py` M2 testleri dahil 8 geçti; Nesting takımı
  693 geçti (S4'ün değiştirdiği eski büküm katmanı testi güncellendi).
- Kontrol: bütün parça toplamları proje genel toplamına kuruşu kuruşuna eşit
  (aksi hâlde hesap hata verir). Birim fiyat yuvarlanmış bilgidir.
- Canlı SolidWorks doğrulaması: gerekmez.

## K3 · Geri yaylanma — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: `modules/press_brake/springback.py` (yeni; mevcut
  `core/unfolding/forming/mechanics.springback` analitik modelini kullanır),
  `ui.py` ("Geri yaylanma · malzeme verisi": E, Re, H, kaynak), `report.py`
  (operatör PDF'inde yaylanma ve bükerken iç açı satırı), `coverage.py` (kısmi).
- Testler: `modules/press_brake/tests/test_springback_step.py` 5 geçti; abkant
  takımı 228 geçti.
- Davranış: veri girilmezse hiçbir şey tahmin edilmez ("hedef açı nominal").
  Katalogda E/akma değeri tutulmaz; standarttaki asgari akma değeri gerçek
  yaylanmayı olduğundan küçük gösterirdi.
- Canlı SolidWorks doğrulaması: gerekmez; tezgâhta ölçülen açıyla karşılaştırma önerilir.

## A2 · Hata raporu paketi — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: `shared/error_report.py` (yeni, Qt'siz), `gui_qt/about.py`
  ("Hata raporu oluştur…" ve "Kullanıcı adı ve dosya yollarını maskele").
- İçerik: `bilgi.json` (sürüm, kaynak revizyonu, açık sayfa, Python/Windows,
  günlük listesi), `son-gunluk.txt` (açık sayfanın durum ve Günlük metni),
  `gunlukler/` (`%LOCALAPPDATA%\GOKWORKS\logs` içindeki en yeni 10 günlüğün
  son 1 MB'ı), `BENİOKU.txt`. ZIP önce aynı klasörde geçici dosyaya yazılır,
  tamamlanınca yerine taşınır.
- Maskeleme (varsayılan açık): mutlak yollar `<YOL>/dosya-adı`, ev klasörü
  `<EV>`, Windows kullanıcı adı `<KULLANICI>`.
- Testler: `tests/test_error_report.py` 4, Hakkında testleri 4 geçti.
- Canlı SolidWorks doğrulaması: gerekmez.

## S3 · Tek malzeme kataloğu — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: `shared/materials.py` (EN ana ad, eş adlar, yoğunluk, Rm
  aralığı, kaynak, K faktörü ailesi; `map_name`, `same_material`,
  kullanıcı eşleme anahtarı `material_map`), `gui_qt/material_map.py` (yeni
  eşleme tablosu penceresi; DXF/DWG sayfasında "Malzeme eşleme…"),
  `modules/nesting/materials.py` (`resolve`: dosya/SOLIDWORKS adını projedeki
  malzeme kimliğine eş adlarla çözer; EN AW-5754 yeni projelerde 2700 kg/m³),
  `modules/k_factor/rules.py` (`material_for`), `modules/profile_cutting/stock_ui.py`
  (öneri listesi katalogdan).
- Testler: `tests/test_material_mapping.py` 6, `tests/test_material_catalog.py` 2.
- Uygulanan varsayılanlar: EN adı ana ad (`S235JR`, `S355JR`, `DX51D+Z`,
  `1.4301 (AISI 304)`, `1.4401 (AISI 316)`, `EN AW-5754`); eski adlar eş ad;
  yoğunlukta ağırlık modülü esas, farklı değer kayıtta kaynağıyla not edildi —
  **varsayılan, kullanıcı onayı bekliyor**.
- Geri uyumluluk: kayıtlı projelerdeki malzeme kimlikleri ve yoğunlukları
  değiştirilmez (karma ve sonuç aynı; test var). Eş ad eşleştirmesi yeni gelen
  parçalarda (içe aktarma, aktarım listesi) kimlik çözülerek yapılır; yerleşim
  motorundaki ~20 kimlik karşılaştırmasına dokunulmadı.
- Canlı SolidWorks doğrulaması: SOLIDWORKS'teki gerçek malzeme adları
  (ör. "Plain Carbon Steel") eşleme tablosuna girilip aktarım listesinde
  `catalog_material` alanında görülmeli.

## S2 · DXF → Nesting aktarım listesi — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: `shared/transfer_list.py` (yeni; şema
  `gokworks.sheet_export` sürüm 1), `modules/dxf_dwg/exporter.py` (her
  aktarımda `GOKWORKS-aktarim.json`, eski satırlarla birleştirilir; kalınlık
  klasörü artık dosya adıyla aynı yazım: `1.5 mm`), `modules/dxf_dwg/ui.py`
  ("Nesting'e gönder"), `modules/nesting/transfer_import.py` (yeni),
  `import_ui.py`, `ui.py` (içe aktarma penceresi listeyi dosya adının önüne alır).
- Satır alanları: yol, kaynak, konfigürasyon, gövde, kod, malzeme, katalog
  malzemesi, biçim, kalınlık, toplam adet, montaj adedi, SHA-256.
- Testler: `modules/dxf_dwg/tests/test_transfer_list.py` 3,
  `modules/nesting/tests/test_transfer_import.py` 3.
- Davranış: SHA-256 tutmayan satır kullanılmaz, pencerede uyarı olarak yazılır
  ve değer dosya adından okunur. Listede olmayan dosyalar eskisi gibi dosya
  adından okunur. Nesting'in eski "1,5 mm" klasör/dosya adlarını okuması
  değişmedi (ayrıştırıcıya dokunulmadı).
- Uygulanan varsayılanlar: dosya adı `GOKWORKS-aktarim.json`, çıktı klasörünün
  kökü — **varsayılan, kullanıcı onayı bekliyor**.
- Canlı SolidWorks doğrulaması gerekli: gerçek bir montaj aktarımında listenin
  yazıldığı ve "Nesting'e gönder"in değerleri doğru taşıdığı denenmeli.

## D1 · DFM büküm kuralları — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: `modules/dfm_analyzer/importers/dxf.py` (büküm katmanı
  çizgileri atılmaz, `Drawing.bend_lines` olarak saklanır; kesim konturuna
  yine katılmaz), `models.py`, yeni `rules/bending.py` (DFM-BUK-001 delik–büküm
  mesafesi, 002 kısa flanş, 003 rahatlatma kesiği), `profiles/laser_generic.json`.
- Sınırlar profilde `factor_t` / `min_mm`: BUK-001 max(2 mm, 2,5·t),
  BUK-002 max(4 mm, 4·t), BUK-003 büküm ucundan iç köşeye max(0,5 mm, 0,5·t);
  örnek profilde "doğrulanmamış" yazar — **varsayılan, kullanıcı onayı bekliyor**.
- Büküm çizgisi olmayan DXF'te üç kural "Değerlendirilemedi: DXF'te büküm
  çizgisi yok" der; bulgu uydurulmaz.
- Testler: `modules/dfm_analyzer/tests/test_bending_rules.py` 8; DFM takımı
  41 geçti (iki lazer testi yeni "değerlendirilemedi" sonuçları için güncellendi).
- Canlı SolidWorks doğrulaması: gerekmez; SOLIDWORKS açınım DXF'inin büküm
  katman adı bir örnekle kontrol edilmeli.

## B1 · BOM özel özellikler, malzeme, üretim türü — bitti (canlı SolidWorks doğrulaması gerekli)
- Dal / PR: `agent/claude`
- Değişen dosyalar: yeni `modules/bom/attributes.py` (Get6 ile konfigürasyon,
  yoksa dosya özelliği; `GetMaterialPropertyName2`; tür kararı ve kanıtı),
  `exporter.py` (`collect(read_attributes=, property_names=)`, Part'a malzeme/
  tür/kanıt/özellikler; Excel'de ek sütunlar, türe göre ayrı sayfalar, takım/
  yedek ile Toplam adet), `ui.py` ("Malzeme, özel özellik ve üretim türünü
  oku", "Özel özellik sütunları", Excel'de Takım adedi/Yedek).
- Tür ve kanıt sırası: Toolbox parçası → make/buy özel özelliği (Tedarik,
  Satınalma, Make/Buy… değeri satın/buy/standart içerirse) → sac metal gövdesi
  (IsSheetMetal) → kaynaklı yapı (IsWeldment) → değilse talaşlı (varsayıldığı
  kanıt sütununda yazar). Lightweight parçada "okunamadı" notu.
- Testler: `modules/bom/tests/test_attributes.py` 6 (COM sahte nesneleriyle);
  BOM takımı 67 geçti. Varsayılan okuma ve işçi çağrıları değişmedi.
- Canlı SolidWorks doğrulaması gerekli: Toolbox cıvatası, sac parça, weldment
  profil ve talaşlı parça içeren bir montajda tür/kanıt, özel özellik ve
  malzeme sütunları kontrol edilmeli; `ToolboxPartType` ve `IsWeldment`
  erişimleri canlı denenmedi.
