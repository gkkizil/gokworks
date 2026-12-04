# GOKWORKS geliştirme hedefi · ilerleme kaydı

Kaynak: `gelistirme-hedefi.md` (sac ve profil hattında elle yeniden girilen
bilgiyi azaltma). Her madde ayrı commit dizisi olarak `agent/claude` dalında
ilerler; dal, `agent-integration` iş akışıyla main'e otomatik birleşir.

Test ortamı: Windows, `../gokworks/.venv`, `QT_QPA_PLATFORM=offscreen`,
`pytest --timeout=120`. Bilinen ortam hatası:
`test_native_windows_navigation_preserves_the_main_window_handle` (eski kodda da düşer).

## Codex teslim özeti · 3 Aralık 2026

- **Tamamlanan 18 madde:** A1–A4, B1–B6, C1–C3 ve D1–D5. Değişiklikler
  `agent/codex` dalında ayrı commitlerde.
  [PR #161](https://github.com/gkkizil/gokworks/pull/161)
- **Kullanıcı onayı bekleyen varsayılanlar:** karışık aktarımda toplam adedi
  koruma ve uyarı (A1), boş delme süresi 0 sn (A3), üç stok yedeği (A4),
  A4 3 × 8 etiket ve QR kapalı (D1), γM2 = 1,25 (D3), güvenilirlik %90
  ve a1 = 1 (D4), αA = 1,6 (D5).
- **Canlı SolidWorks:** Toolbox, IsWeldment ve özel özellikler, malzeme
  eşleme, DXF listesi ve Nesting'e gönder, büküm katmanı ve UiBend sayısı,
  yeni dosyalara Parça No yazımı, ANGLE1/ANGLE2 ve gönye.
  [Adımlar ve sonuç tablosu](docs/live-checks-2026-12.md)
- **Testler:** A aşamasında 5815 geçti, 91 atlandı, 17 hata görüldü.
  B aşamasında Windows yerel tam turunda 5871 geçti, 91 atlandı, 8 hata
  görüldü. B turundaki yedi hata yeniden çalıştırıldı ve altısı geçti.
  Sembolik bağlantı testi bu Windows kullanıcısında gereken izni bulamadı.
  Sparrow zaman aşımı testi yerel tekrar turunda başarısız oldu. B
  aşamasının GitHub Windows doğrulaması üç parçada geçti. Linux Ruff ve
  dar PDF kontrolleri iki GitHub turunda geçti.
  [Windows denetimi](https://github.com/gkkizil/gokworks/actions/runs/47192932086) ·
  [Linux denetimi](https://github.com/gkkizil/gokworks/actions/runs/47194686361)

## Önceki çalışma özeti (3 Aralık 2026)

- **Biten maddeler (18/18):** S1, M1, M2, S4, K2, K3, A2 · S3, S2, D1, B1 · K1, M3,
  T1, T2, B2, K4, P1. Hepsi main'de (Aşama 1–2 PR #156, Aşama 3 + P1 PR #159).
- **Yeni bağımlılık:** pypdf 7.2.0 (BSD-3-Clause), P1 için kullanıcı onayıyla eklendi.
- **Kullanıcı onayı bekleyen varsayılanlar:** yedek iki alan ve yukarı
  yuvarlama (S1); fiyat tablosu satırı ve tek fiyata düşüş (M1); katalog adları,
  eş adlar ve Rm aralıkları, Rm üst sınırı (S3, K2); aktarım listesi adı ve yeri
  (S2); DFM-BUK sınırları (D1); parça no şablonu ve satınalma ayrımı (B2).
- **SOLIDWORKS'te denenmesi gerekenler:** B1 (Toolbox, IsWeldment, özel
  özellikler), M3 (UiBend sayısı = gerçek büküm sayısı), B2 (yeni dosyalara
  "Parça No" yazımı), S2 (gerçek montaj aktarımında liste ve Nesting'e gönder),
  T2 (ANGLE1/ANGLE2 ile çevirme kuralı), S4/D1 (SOLIDWORKS büküm katman adı).
- **Risk notları:** T1 stok veritabanını şema 2'ye yükseltir (eski sürüm açamaz);
  Nesting/Profil kesim proje dosyaları takım/yedek veya fiyat tablosu
  kullanılınca sürüm 2 yazılır (kullanılmıyorsa sürüm 1 kalır).

## Codex A1 · DXF aktarımında takım/yedeğin ikinci kez uygulanması — bitti
- Dal / PR: `agent/codex`, görev tabanı `887b8ba`.
- Değişen dosyalar: `shared/transfer_list.py`, `modules/dxf_dwg/exporter.py`
  ve aktarım testleri; Nesting `transfer_import.py`, `batch_import.py`,
  `models.py`, `storage.py`, `ui.py` ve aktarım testleri.
- Davranış: aktarım listesi sürüm 1'de isteğe bağlı `order` yazar. Boş proje
  ortak takım/yedek ayarını alır ve montaj adedini kullanır. Takım ayarı olan
  proje kendi ayarını korur. Mevcut parçalı ve ayarsız projede gelen toplamlar
  korunur. Eski listeler okunur ve bilinen toplam adetlerde uyarı verilir.
  12 montaj adedi, 2 takım ve %10 yedekle 27 kalır. İçe aktarma sınırı üretim
  adetleri üzerinden denetlenir.
- Uygulanan varsayılan: karışık veya eksik takım/yedek satırları birbirine
  karışmışsa listedeki toplamlar sabit kalır, proje ayarı korunur ve pencere
  uyarır. **Varsayılan, kullanıcı onayı bekliyor.** Sabit adetli projeler
  sürüm 3 kaydedilir. Sürüm 1 ve 2 okunmaya devam eder.
- Testler: Windows ve Qt offscreen, aktarım, takım/yedek, büküm ve üç DXF
  içe aktarma grubu birlikte 39 geçti. Karışık adetlerin kaydet/aç döngüsü doğrulandı.
- Canlı SolidWorks doğrulaması: aktarım listesi yazımı sahte CAD nesneleriyle
  doğrulandı. Gerçek sac parçasında DXF/DWG dışa aktarma ve Nesting'e gönder
  akışı canlı SolidWorks'te ayrıca denenebilir.

## Codex A2 · Nesting'de malzeme eş adı çakışması — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: `shared/materials.py`, Nesting `materials.py`,
  `ui.py`, `stock_library.py` ve Nesting arayüzü ile stok testleri.
- Davranış: otomatik yerleşimden önce eş adlar bulunur. Onayla birlikte servis
  projedeki parça, sac, fiyat ve yeniden içe aktarma kayıtlarını tek malzeme
  kimliğine taşır. Düzenle menüsünden, proje üzerinde sonraki bir değişiklik
  yapılmadan birleştirme geri alınabilir. Stok kütüphanesindeki sac kimlikleri
  korunur ve kesim onayında eş adlı sacın adedi doğru kayıttan düşer.
- Çakışan kayıtlar: stoklu malzeme kaydı ve yoğunluğu önceliklidir. Aynı
  malzeme/kalınlıktaki fiyat çakışmasında korunan malzemenin satırı, yoksa ilk
  satır kullanılır. Onay penceresi bu davranışı gösterir.
- Testler: onay, ret ve çakışmasız yerleşim 3 geçti. Malzeme kataloğu ve
  eşleme, stok kütüphanesi, stok defteri ve fiyat tablosu toplam 33 geçti.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex A3 · Tahmini kesim süresine delme süresi — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: Nesting `models.py`, `accounting.py`, `price_table_ui.py`,
  `report.py`, `pdf_report.py`, `storage.py` ve fiyat tablosu testleri.
- Hesap: nominal kontur uzunluğu / kesim hızı + delme adedi × delme süresi.
  Excel ve PDF açıklaması ivmelenmeyi ve boş hareketi kapsam dışı bırakır.
  Örnekte iki plakanın süreleri 18 ve 30 sn, toplam 48 sn. Maliyet aynı kalır.
- Uygulanan varsayılan: boş delme süresi 0 sn. **Varsayılan, kullanıcı onayı
  bekliyor.** PR #160 ile yayımlanan `pierce_seconds` alanı ve sürüm 2
  korunur. Codex dalının önceki sürüm 4 kayıtları da okunur. Eski fiyat
  tabloları ve özetleri açılır.
- Testler: Nesting fiyat, takım/yedek, büküm ve aktarım 25 geçti.
  PDF testleri yerel Windows Qt eklentisiyle 3 geçti. Offscreen eklentisinde
  iki PDF metin okuma testi boş sonuç verdi.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex A4 · Sac stok hareketleri ve şema yedeği — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: Nesting `stock_movements_ui.py`, `ui.py`, `sheet_ledger.py`,
  `stock_library.py` ve stok testleri. Profil kesim `inventory/db.py`,
  `inventory/repository.py` ve `reports.py`.
- Davranış: stok penceresindeki Hareketler listesi, kesim çıkışı ve artık
  girişini CSV/XLSX olarak verir. Ayarlardaki miktar defterle uyuşmuyorsa her
  iki değer gösterilir. İlk kesimde defter, kesimden önceki stoktan başlatılır.
  Ayarlar dosyası sac stoğunun kaynağı olmaya devam eder.
- Her disk veritabanı şema yükseltmesinden önce SQLite yedekleme API'siyle
  `profile_stock.v<eski>.bak.db` yazılır ve bütünlüğü denetlenir. Yedek
  yayımlanamazsa şema değişmez. En fazla üç yedek tutulur. **Varsayılan,
  kullanıcı onayı bekliyor.**
- Testler: Nesting stok penceresi ve envanter 46 geçti. İlk kesim ve dışa
  aktarımlar, adet farkı, WAL verisiyle açılabilen yedek, yedek sınırı ve
  başarısız yedekte yükseltmenin durması doğrulandı.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex B1 · Tek atomik dosya yazıcısı — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: `shared/files.py`, `shared/settings.py`,
  `gui_qt/projects.py`, tolerans ve sac açınımı `storage.py` dosyaları,
  ağırlık ve hidrolik raporları, DXF/DWG dışa aktarımı, Nesting ve Profil
  kesimde proje/rapor yazımı, stok veritabanı yedeği ve ortak yazıcı testleri.
- Davranış: tek yazıcı hedefe kardeş geçici dosyayı tamamlayıp diske yazar,
  iptali denetler ve sonucu atomik yayımlar. Üzerine yazma kapalıysa araya
  giren dosya korunur. Mevcut çağrı imzaları ve iptal davranışları korunur.
- Testler: proje, ayar, DXF, stok ve ortak yazıcı grubunda 141, yerel Windows
  PDF ve ağırlık/hidrolik raporlarında 24 geçti. Yarım yazımın yeni hedef
  oluşturmadığı ve var olan hedefi değiştirmediği doğrulandı.
- Uygulanan varsayılanlar: yeni kullanıcı seçeneği eklenmedi.
- Canlı SolidWorks doğrulaması: gerekmez. DXF yazıcı sınırı sahte CAD ile
  doğrulandı.

## Codex B2 · Ruff hata kuralları ve Linux doğrulaması — CI bekliyor
- Dal / PR: `agent/codex`.
- Değişen dosyalar: `ruff.toml`, `.github/workflows/linux-checks.yml` ve
  Ruff uyarısı veren uygulama/test dosyaları. Agent integration akışı
  değiştirilmedi.
- Davranış: F821, F841, F811, F401, B023 ve E9 açık. Testlerde F811 kapalı.
  Anında tüketilen kimi kapanışlar işaretlendi, saklanabilen kapanışlar ilgili
  döngüye bağlandı. Dışarı açılan adlar ve pytest fixture'ları korundu.
- Testler: tüm depo `ruff check .` temiz. Önceki büküm adımına ait örnekleme
  işlevi sonradan çağrıldığında kendi adım ve fazını koruyor. Profil planının
  stok/alım maliyeti testiyle birlikte 2 geçti. İlk Linux turunda 1883 test
  geçti, 5 atlandı. Altı hata ayar testlerinin ortak yazıcıya taşınan yeniden
  deneme bağlantısından ve paralel çalışan testlerdeki tanı nesnelerinden
  kaynaklandı. Test bağlantıları ve tanı etiketleri güncellendi. Sonraki
  GitHub Linux turunda Ruff, taşınabilir testler ve dar PDF kontrolleri geçti.
- Uygulanan varsayılanlar: yeni kullanıcı seçeneği eklenmedi.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex B3 · Ekranda SolidWorks marka yazımı — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: `gui_qt/material_map.py`, `modules/weight/cad.py`,
  `modules/dxf_dwg/ui.py`, `modules/shaft_generator/bridge.py` ve
  `modules/shaft_generator/drawing/planner.py`.
- Malzeme eşleme, ağırlık hatası, DXF araç ipucu ve mil çiziminde kullanıcıya
  gösterilen dokuz mesajda marka adı SolidWorks olarak yazıldı.
- Testler: ilgili arayüz, ağırlık, DXF ve mil çizimi gruplarında 106 geçti.
  Canlı CAD veya kurulu interop gerektiren dört koşullu test atlandı.
- Uygulanan varsayılanlar: yeni kullanıcı seçeneği eklenmedi.
- Canlı SolidWorks doğrulaması: metin düzeltmeleri için gerekmez.

## Codex B4 · PDF kaynak sütununda yatay taşma — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: `modules/pdf/ui.py`, PDF arayüz regresyonu ve
  `.github/workflows/linux-checks.yml`.
- Neden: geniş yazı tipinde 195 px olan seçenek, iki yandaki 20 px iç boşluk
  ve 6 px dış boşlukla 220 px görünümde 221 px genişlik oluşturuyordu.
  PDF kaynak sütununda yinelenen boşluk kaldırıldı, iç boşluk tasarım
  sisteminin küçük aralığına çekildi.
- Testler: Windows Qt'de 8 geçti. Aynı ölçülerle yeniden denemede yatay
  kaydırma aralığı kapalı listede 1'den 0'a, açık listede 11'den 0'a indi.
  Mevcut test eşikleri korunuyor. İki dar pencere testi Linux işine eklendi.
- Uygulanan varsayılanlar: yeni kullanıcı seçeneği eklenmedi.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex B5 · Ortak sayı ayrıştırıcısı — bitti
- Dal / PR: `agent/codex`.
- Taşımadan önce adayların mevcut davranışı karşılaştırıldı. Tablo, kullanıcı
  metni ile dosya protokolü ve biçimlendirme yollarını ayırır.

| Aday | Mevcut davranış | Bu maddede |
| --- | --- | --- |
| `weight/rules.py` | Ondalık virgül/nokta, iç boşlukları kaldırır. `1.500,5` geçerli, `1.500` belirsiz diye reddedilir. | Belirsizlik ve hata mesajları korunur. |
| `weight/cad.py` | CAD'den sayıya çevrilen değeri doğrular ve SolidWorks alan hatasını bildirir. | CAD sınırı korunur. |
| `bolt_torque/rules.py` | Kenar boşlukları kırpılır, ondalık virgül/nokta geçerli, binlik gruplama kapalı, sonlu olmayan değer reddedilir. | Ortak varsayılanla aynı, taşınır. |
| `dfm_analyzer/profiles` | JSON sayı türü ister. Pozitiflik ve sonluluk kuralları var. | Protokol korunur. |
| `dfm_analyzer/ui.py` ve `reporting` | Sayı biçimlendirir. | Ayrıştırıcı bağlanmaz. |
| `nesting/pdf_report.py` | Sayı biçimlendirir. | Ayrıştırıcı bağlanmaz. |
| `nesting/packing_solver.py` | Sertifikada yalnız sonlu JSON sayısı kabul eder. | Protokol korunur. |
| `profile_cutting/reports.py` | Defter metnini `Decimal` olarak dener. Sayım dosyasında adet ayrı okunur. | Her iki dosya davranışı korunur. |
| `shaft_generator/drawing/ui.py` | Virgülü noktaya çevirir, geçersiz girdide `None` döner. | Formun mevcut hata akışı korunur. |

- Değişen dosyalar: `shared/numbers.py`, `modules/bolt_torque/rules.py` ve
  ortak ayrıştırıcı testleri. Noktayla binlik gruplama çağıran açıkça istediğinde
  etkin olur. Tork girdileri önceki ondalık ve hata davranışını korur.
- Testler: ortak ayrıştırıcı, tork ve ağırlıkta toplam 208 geçti.
- Uygulanan varsayılanlar: yeni kullanıcı seçeneği eklenmedi.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex B6 · Büküm sırası ve eski teknik resim PDF'i — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: Abkant `sequence.py`, BOM `drawing_set.py` ve iki
  modülün ilgili testleri.
- Sekiz ve üzeri bükümde tek taşıma adayları her iyileşen sıranın çevresinde
  yeniden aranır. En fazla 5040 farklı sıra puanlanır. Yedi ve altı büküm
  tam taranır. Katı hareket kontrolü en iyi üç adayı kullanmayı sürdürür.
- Teknik resim seti kapağında, aynı adlı teknik resimden önce kaydedilen PDF
  için “PDF eski” görünür. Teknik resim model klasörlerinden veya PDF'nin
  bulunduğu klasörden aranır. Eşit tarihli PDF'ye uyarı yazılmaz.
- Testler: Abkant sıra, BOM seti ve montajdan resim bulma testlerinde 15
  geçti. Dokuz bükümde tek taşıma grubundaki en iyi skordan daha düşük
  skor bulundu. Eski, eşit tarihli ve teknik resmi bulunamayan PDF'ler sınandı.
- Uygulanan varsayılanlar: yeni kullanıcı seçeneği eklenmedi.
- Canlı SolidWorks doğrulaması: hesap ve kapak için gerekmez.

## Codex C1 · Adım adım kullanım — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: `README.md`.
- Ana montajdan gelen 12 braketin iki takım ve %10 yedekle 27 parçaya
  dönüşmesi, aktarım önizlemesi, fiyat ve kesim stoğu tek akışta anlatıldı.
  Çizim komutları, eski resim PDF'i, stok hareketleri ve hata raporu
  adımları eklendi. Mevcut hesap, DFM, BOM, isimlendirme ve profil
  gönye başlıkları bu akışı tamamlıyor.
- Doğrulama: kullanılan menü adları kaynak kodundan, 27 adet örneği ortak
  hesap ve aktarım testlerinden kontrol edildi. Yeni ekran görüntüsü eklenmedi.
- Uygulanan varsayılanlar: örnekte boş Nesting projesi kullanılıyor.
- Canlı SolidWorks doğrulaması: örnek akış C3 listesiyle canlı denenebilir.

## Codex C2 · Sürüm notları — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: `CHANGELOG.md`, `gui_qt/about.py`, Windows
  paketleme betiği ve Hakkında/paketleme testleri.
- Türkçe notlar 1.0, 1.1 ve yayımlanmamış değişiklikleri kapsar.
  **Hakkında → Bu sürümde yenilikler** aynı dosyayı kaydırılabilir,
  salt okunur bir pencerede açar. Windows paketine dosya eklenir.
- Testler: Hakkında, hata raporu ve paket verisi testlerinde 11 geçti.
  Üç bölümün pencerede açıldığı doğrulandı.
- Uygulanan varsayılanlar: notlar çevrimdışı açılır.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex C3 · Canlı SolidWorks deneme listesi — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: `docs/live-checks-2026-12.md`, deneme montajı
  kılavuzu, README ve sürüm notu bağlantıları.
- B1, S2, S3, S4/D1, M3, B2 ve T2 adımları ve beklenen sonuçlar aynı
  tabloda. Sonuç hücreleri canlı deneme için boş bırakıldı.
- Doğrulama: yedi satır, boş sonuç hücreleri, kaynak bağlantıları ve
  adımlardaki alan adları denetlendi.
- Uygulanan varsayılanlar: denemeler ayrı montaj kopyasında ve boş çıktı
  klasöründe yürütülecek.
- Canlı SolidWorks doğrulaması: senaryoların tamamı canlı deneme bekliyor.

## Codex D1 · Nesting parça etiketi — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: Nesting `labels.py`, `labels_pdf.py`, `marking.py`,
  DXF giriş/çıkış ve arayüz dosyaları, etiket testleri, bağımlılık ve lisans kaydı.
- **Etiketli plaka DXF’i…** kodu, sıra/toplamı, malzemeyi, kalınlığı ve
  proje adını `ETIKET` katmanında tek çizgiyle yazar. Kontur, delik ya
  da mevcut markalamaya yaklaşan metin atlanır. Sonuç `ETIKETLER.csv`'de
  parça başına görünür. Standart DXF içe aktarmada bu katman kesim sayılmaz.
- **Parça etiketleri PDF** yerleşimdeki her örneği kendi hücresine basar.
  QR kodu seçildiğinde aynı kimlik bilgileri Segno ile yazılır.
- Uygulanan varsayılan: A4, 3 × 8, QR kapalı. **Varsayılan, kullanıcı onayı
  bekliyor.** DXF yazı yüksekliği 2,5 mm, kesim konturundan ek pay 1 mm.
- Testler: 37 geçti. Döndürülmüş ve delikli parçada kontur kesişimi,
  sığmayan kayıt, DXF geri okuma, 25 etikette sayfa bölünmesi ve QR
  kapalıyken Segno'nun içe aktarılmadığı doğrulandı.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex D3 · Kaynak dikişi hesabı — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: `modules/weld` hesap, arayüz ve testleri, menü kaydı,
  Linux doğrulaması, README ve sürüm notları.
- Hesaplar'daki bağımsız sayfa EN 1993-1-8:2005 §4.5 yönsel ve basit
  yöntemlerini, ayrı dik çekme gerilmesi sınırını ve iki kullanım oranını
  gösterir. S235JR, S275JR ve S355JR ortak katalogdan gelir. Etkin boy,
  3 mm boğaz alt sınırı ve eş kollu kaynak üst sınırı ayrıntıda görünür.
- Uygulanan varsayılan: γM2 = 1,25. **Varsayılan, kullanıcı onayı bekliyor.**
  Sertifika değeri boşsa katalog alt sınırı alınır. Girilen boy etkin
  dikiş boyudur. Sonuç ekranı ve CSV kapsamı açıkça gösterir.
- Testler: 18 geçti. JRC Örnek 7'nin oda sıcaklığındaki 1570 N/mm
  dayanımı, çekme sınırı, boğaz uyarıları, menü ve CSV doğrulandı.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex D4 · Rulman ömrü — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: `modules/bearing_life` hesap, arayüz ve testleri,
  menü kaydı, Linux doğrulaması, README ve sürüm notları.
- Hesaplar'daki sayfa ISO 281:2007 temel nominal ömrü milyon devir ve
  saat olarak verir. Kullanıcının X/Y değerleriyle eşdeğer yük bulunur,
  seçilen güvenilirliğe ait a1 çarpanı ayrıca gösterilir. Sonuç ve CSV
  aISO'nun kapsam dışında olduğunu belirtir.
- Uygulanan varsayılan: %90, a1 = 1. **Varsayılan, kullanıcı onayı
  bekliyor.** Başlangıç yükleri NSK radyal örneğinden alınır.
- Testler: 17 geçti. NSK 6208 radyal ve birleşik katalog örnekleri,
  makaralı rulman üssü, P=0, n=0, güvenilirlik ve CSV denetlendi.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex D5 · Ön yük ve sıkma momenti — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: Cıvata `preload.py`, statik sayfanın isteğe bağlı
  bölümü, Hızlı torkun ortak `T = K × F × d` işlevi, testler ve kılavuz.
- Ön yükte montajın çekme ve diş burulması hesaba katılır. Diş ve baş
  altı sürtünmeleri ayrı girilir. Sıkma faktörü aralığı montajın en düşük
  ön yükünü sınırlar. Girilen oturma ve esneklikten tahmini kayıp
  çıkarılır. Hızlı tork karşılaştırması aynı ön yükü kullanır.
- Uygulanan varsayılan: αA = 1,6. **Varsayılan, kullanıcı onayı bekliyor.**
  DKm boşsa mevcut çapta Bossard F.046 nominal geometrisi kullanılır.
  Tam VDI 2230 bağlantı rijitliği ve yorulma ekran ve CSV kapsamı dışındadır.
- Testler: 111 geçti. Bossard M8 ve M12 satırlarının hem ön yükü hem
  momenti ±%3 içinde kaldı. Statik sonuç, CSV, oturma, αA ve Hızlı tork
  eşdeğer K karşılaştırması doğrulandı.
- Canlı SolidWorks doğrulaması: gerekmez.

## Codex D2 · DXF giriş ve mikro bağlantı önerileri — bitti
- Dal / PR: `agent/codex`.
- Değişen dosyalar: Nesting `cut_advice.py`, DXF giriş/çıkış, arayüz,
  geri içe aktarma testleri, README ve sürüm notları.
- **Kesim önerili plaka DXF’i…** düz kenarın hurda tarafından giriş
  çizgisi ve dış konturda seçilen sayıda mikro bağlantı önerisi üretir.
  Düz kenarı olmayan konturda giriş atlanır. Uygun yer bulunamayan
  öneri sayısı kesim notlarında görünür.
- `GIRIS_ONERI` ile `MIKRO_BAGLANTI_ONERI` ayrı katmanlardadır.
  Nominal kontur ve özgün DXF eğrileri eksiksiz yazılır. Geri içe
  aktarmada iki öneri katmanı kesim geometrisine katılmaz.
- Uygulanan varsayılan: standart DXF'te kapalı. Öneri komutunun başlangıcı
  dış kontur başına 3 adaydır. İşaretlenen boşluk 1 mm'dir. CAM uygulamayı
  ve süreç parametrelerini belirler.
- Testler: 39 geçti. Dışta dış yaklaşım, delikte iç yaklaşım, düz kenar,
  dairede giriş atlaması ve değişmeyen geri içe aktarım doğrulandı.
- Canlı SolidWorks doğrulaması: gerekmez.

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

## K1 · Atölye büküm tablosu — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: yeni `shared/bend_table.py` (malzeme × kalınlık × V × R →
  iç R, K, BD, yaylanma, ölçen, tarih; ayarlarda `workshop_bend_table`),
  `modules/k_factor/ui.py` (Hesap yardımında "Malzeme kalitesi", "Ölçülen
  yaylanma", "Ölçen"; BA ölçümüyle kalibre edilen kupon "Atölye tablosuna yaz"
  ile kaydedilir; Tablo yönteminde eşleşen satır genel bandın önüne geçer),
  yeni `modules/press_brake/workshop.py` + `ui.py`/`report.py` (takım verisi ve
  operatör PDF'inde atölye satırı), `modules/sheet_unfolding/forming.py` + `ui.py`
  ("Atölye tablosundan doldur" → BD tablosu, `core/unfolding/forming` doğrular).
- Tablo satırı yoksa her çıktı "Atölye tablosunda … ölçüm yok; genel bant
  kullanıldı" yazar.
- Testler: `tests/test_workshop_bend_table.py` 4.
- Canlı SolidWorks doğrulaması: gerekmez; atölyede bir kupon ölçümüyle
  tablo → abkant → açınım zinciri denenmeli.

## M3 · Büküm maliyeti — bitti (canlı SolidWorks doğrulaması gerekli)
- Dal / PR: `agent/claude`
- Değişen dosyalar: `modules/dxf_dwg/sheetmetal.py` (`bend_count`: gövdenin
  Flat-Pattern'i altındaki UiBend sayısı; okunamazsa bilinmiyor), `exporter.py`
  ve `shared/transfer_list.py` (aktarım listesinde `bend_count`),
  `modules/nesting/models.py` (`Part.bend_count`, `Operations.bend_price`,
  `bend_setup`), `accounting.py` (büküm başı fiyat × adet + bükümlü parça türü
  başına bir abkant kurulumu; M2 parça fiyatına dahil), `report.py`,
  `pdf_report.py`, `transfer_import.py`, `ui.py` (maliyet formunda "Büküm ·
  TL/büküm", "Abkant kurulumu · TL/parça türü"; parça özelliklerinde büküm sayısı).
- Not: Abkant modülünün `press_brake/solidworks.py` okuyucusu tam parça
  geometrisi ister ve DXF taramasının içinde çalıştırılmadı; DXF taraması aynı
  UiBend kaynağını (Flat-Pattern alt özellikleri) doğrudan sayar.
- Büküm sayısı bilinmeyen parçaya büküm bedeli eklenmez ve raporda adıyla yazılır.
- Testler: `modules/nesting/tests/test_bend_cost.py` 4.
- Canlı SolidWorks doğrulaması gerekli: kenar flanş, taban flanş ve çizimden
  büküm içeren parçalarda UiBend sayısının gerçek büküm sayısına eşit olduğu denenmeli.

## T1 · Sac stok defteri — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: `modules/profile_cutting/inventory/db.py` (şema 2: `sheets`
  tablosu), `repository.py` (`sheet` durumu, `insert_sheet`), yeni
  `modules/nesting/sheet_ledger.py`, `modules/nesting/stock_library.py`
  (kaydetme ve kesim onayı veritabanına da yazılır), `ui.py`.
- Davranış: Nesting sac kütüphanesi ayarlarda kalır (sayfa eskisi gibi okur);
  her değişiklik ve onaylanan kesim, profil stoğuyla aynı `profile_stock.db`
  içinde levha/artık satırı ve defter hareketi olarak tutulur. Ayarlardaki
  kütüphane ilk açılışta bir kez taşınır; ayar anahtarı değiştirilmez.
  Deftere yazılamazsa ayar kaydı yine yapılır ve hata durum satırında yazar.
- Risk: veritabanı şeması 1 → 2 yükseltilir; eski bir GOKWORKS sürümü bu
  dosyayı "daha yeni sürüm" diye açmaz (mevcut sürüm denetimi).
- Testler: `modules/nesting/tests/test_sheet_ledger.py` 5; profil kesim takımı geçti.
- Canlı SolidWorks doğrulaması: gerekmez.

## T2 · Gönye eşleştirme — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: yeni `modules/profile_cutting/miter.py`, `optimizer.py`
  (`Cut.flip`, `Cut.saving`; çubuk içinde tamamlayıcı açılı uçlar yan yana,
  ikinci parça çevrilir; `validate_plan` kazancı yeniden hesaplar), `cutmap.py`
  (↻ ve "ÇEVİR"), `printing.py` (föyde "Çevir"), `reports.py` (Çevir, Gönye kazancı mm).
- Kural: kazanç = profil derinliği × tan(açı), 0,01 mm'ye yuvarlanır. Derinlik
  yalnız kare (A×A×t) ve yuvarlak (ØD×t) kesitlerde bilinir; diğer kesitlerde
  gönye düzlemi kayıtlı olmadığından eşleştirme yapılmaz.
- Testler: `modules/profile_cutting/tests/test_miter_pairing.py` 5.
- Canlı SolidWorks doğrulaması: SOLIDWORKS ANGLE1/ANGLE2 işaret yönünün
  çevirme kuralıyla uyuşması gerçek bir kaynaklı yapıda denenmeli.

## B2 · Parça numaralandırma — bitti (canlı SolidWorks doğrulaması gerekli)
- Dal / PR: `agent/claude`
- Değişen dosyalar: yeni `modules/naming/part_numbers.py`, `exporter.py`
  (`Rules.template`, `Rules.project`; Pack and Go sonrası isteğe bağlı
  "Parça No" yazımı), `ui.py` ("Parça no şablonu" yöntemi, proje kodu,
  "Parça No özelliğine yaz").
- Kural: `{proje}-{montaj:02}-{sira:03}`; montaj 0 = ana montaj, alt
  montajlar BOM sırasıyla; birden çok yerde geçen parça ilk konumunu alır;
  Toolbox/SOLIDWORKS Data klasöründeki satınalma parçaları atlanır —
  **varsayılan, kullanıcı onayı bekliyor**.
- "Parça No" yalnız yeni paketteki dosyalara yazılır; kaynak dosyalar açılmaz.
- Testler: `modules/naming/tests/test_part_numbers.py` 5. İsimlendirme
  takımında tek düşen test sembolik bağlantı izni isteyen ortam testidir.
- Canlı SolidWorks doğrulaması gerekli: OpenDoc6/Add3/Save3 ile yeni dosyalara
  yazım ve Pack and Go sonrası referansların korunması denenmeli.

## P1 · Resim seti PDF'i — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: yeni `modules/bom/drawing_set.py`, `modules/bom/ui.py`
  ("Resim seti PDF…"), `requirements.txt` (pypdf==7.2.0, kullanıcı onayıyla),
  `packaging/licenses/pypdf-LICENSE.txt`, `README.md` (BOM bölümü ve lisans
  tablosu), `docs/THIRD_PARTY_NOTICES.md`.
- Davranış: PDF aktarımı klasöründeki `<resim adı>.pdf` dosyaları, aynı adlı
  parça/montajla eşlenip ürün ağacı sırasıyla birleştirilir (ana montaj önce;
  birden çok yerde geçen parça ilk konumunda bir kez). İlk sayfa içindekiler
  kapağıdır; PDF'i olmayan konum "PDF yok" yazar; her resim yer imi alır.
  Dosya geçici adla yazılıp tamamlanınca yerine taşınır.
- Testler: `modules/bom/tests/test_drawing_set.py` 4; BOM takımı 71 geçti;
  paketleme ve sürüm testleri geçti.
- Canlı SolidWorks doğrulaması: gerekmez; gerçek bir PDF aktarımı klasörüyle denenmeli.

## K4 · Büküm sırası önerisi — bitti
- Dal / PR: `agent/claude`
- Değişen dosyalar: yeni `modules/press_brake/sequence.py`, `ui.py` ("Sıra öner").
- Yöntem: 7 büküme kadar bütün sıralar (üstünde mevcut sıra ve tek taşımalar)
  takım değişimi, çevirme ve "dış flanşlar bükülmeden iç büküm" cezasıyla
  sıralanır; en iyi 3 aday "Hareketi kontrol et" ile aynı OCCT katı kontrolünden
  geçer; ilk çarpışmasız aday uygulanır. Öneridir; kartlar sürüklenerek veya
  ok tuşlarıyla elle değiştirilebilir.
- Testler: `modules/press_brake/tests/test_sequence.py` 3; abkant takımı 231 geçti.
- Canlı SolidWorks doğrulaması: gerekmez; gerçek parçada önerinin atölye
  pratiğiyle uyumu kontrol edilmeli.

## 3 Aralık 2026 geliştirme raporu (gelistirme-raporu-2026-12-03.md)

Hedef dosyasının dışında, inceleme raporundaki öneriler. Hepsi `agent/claude`.

| Madde | Durum | Not |
| --- | --- | --- |
| H1 · adet iki kez çarpılıyor | bitti | Aktarım listesi `order` kaydeder; boş Nesting projesi bu ayarı alır, kendi takım/yedeği olan projede montaj adedi kullanılır, diğer durumda uyarı. |
| H2 · malzeme eş adları | bitti | Yerleştir öncesi birleştirme sorusu; motor değişmedi. |
| H3 · kesim süresi | bitti | İsteğe bağlı delme süresi (sn); boş hareket katsayısı eklenmedi, rapor notu dahil olmadığını söylüyor. |
| H4 · kod artıkları | kısmen | Kullanılmayan değişkenler ve gölgeleme düzeltildi. COM nesnesi bırakma atamaları (`= None`) bilerek kaldı; B023 kapanışları gözden geçirilmedi. |
| A2 · tek atomik yazıcı | bitti | `shared/files.atomic_write`; Hidrolik ve DXF/DWG `_publish` kopyaları (devam eden işler) dokunulmadı. |
| A3 · sayı ayrıştırıcı | başladı | `shared/numbers.py` ve testleri; yalnız Ağırlık geçti. |
| D1 · README | bitti | Araç paragrafları ve uçtan uca sac hattı. |
| D2 · sürüm notu | bitti | `CHANGELOG.md`; Hakkında ekranında gösterim yapılmadı. |
| D3 · canlı deneme listesi | bitti | `docs/CANLI-SOLIDWORKS-DENEMELERI.md`. |
| D4 · İLERLEME özeti | bitti | Bu dosyanın başı. |
| U1 · "SOLIDWORKS" yazımı | bitti | Ekrandaki metinler. |
| U2 · çizim komut yardımı | bitti | Komut satırında `?`. |
| Y2 · aktarım farkı | bitti | DXF/DWG günlüğünde değişen/yeni/aynı. |
| Y5 · fiyat tablosu CSV | bitti | İçe/dışa aktarma. |
| T-1 / T-2 · Linux CI, lint | bekliyor | Ortak CI ve yeni geliştirme bağımlılığı (ruff); kullanıcı kararı. |
| U3 · PDF 1 px taşma | yapılmadı | Windows CI yeşil; Linux yazı tipi farkı olasılığı. |
| T-4, A1, Y1, Y3, Y4 | yapılmadı | Sırası gelince. |
