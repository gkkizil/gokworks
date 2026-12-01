# Otomatik Teknik Resim — Gerçek SolidWorks kabul senaryoları

Bu belge, otomatik teknik resim modülünün **gerçek SolidWorks** üzerinde nasıl
kabul edileceğini tanımlar. Kabul betiği:
`modules/automatic_drawing/live_acceptance.py`.

## 1 Aralık 2026 standart şablon doğrulaması

Kullanıcı firma şablonu yerine standart SolidWorks şablonlarıyla çalışılmasını
istedi. Windows 11 ve SolidWorks 2025 SP5 33.5.0 üzerinde kurulumun
`Teknik Resim.DRWDOT`, `a3 - iso.slddrt` ve yatay A4 biçimi kullanıldı.

- İç çerçeve ve antet sınırları native eskizden ölçüldü. A3 soldan 20 mm,
  yatay A4 soldan 10 mm; antet üst sınırı 65,25 mm. Başlık, BOM, görünüş
  ve ölçü alanları bu sınırlara göre yerleştirildi.
- A4 üçüncü açı ve A3 birinci açı sembolleri PDF'de görüldü. Altı çizgi,
  iki çember, siyah çizgi biçimi ve açı metni SLDDRW yeniden açılınca
  korundu. Sembolün boyutu pafta ölçeğinden bağımsızdır.
- A4 delik çapı metinleri gerçek ölçü/uzatma çizgileri okunarak yerleştirildi.
  Önceki örnekteki metin/lider çakışması ve antete taşma düzeltildi.
- BOM balonunda daire sınırı kullanıldı; bağlı numaralar yeniden okundu.
  Tablo iç çerçeveye alındı. Sac açınımı başlık ve ölçüleri de native
  sınırlarla yerleştirildi. Büküm notları, metin ve bağlantıları korunarak
  kendi açınımlarının üzerinde bırakıldı.
- Ek paftalardaki yinelenen 4×4 bölge etiketleri düzeltildi. A3'ün
  50 mm merkez dağılımı yeniden açılışta korundu; 8 sütun / 6 satır görüldü.

Teknik resim, Mil, DXF/DWG, CAD dönüştürücü ve kapsam gösterimi grubunda
1.334 test ve 44 alt test geçti, 58 test atlandı. Mil arayüzündeki
`test_keyway_plan_has_round_ends_true_width_and_selects_operation`
Windows %125 ekran ölçeğinde başarısız oldu; değişmemiş `b4f06d7` temel
sürümünde aynı piksel karşılaştırması aynı şekilde başarısız oldu.
Paketleme giriş / veri dosyası grubundaki dört test geçti.

Bu resimler eksik model özellikleri, tanınamayan delik tipleri ve imalat
kontrolü gereksinimleri nedeniyle WARNING olabilir. Bu durum kabul
betiğinin yapısal kontrollerinin geçmesinden ayrıdır. Hole Wizard fixture'ı
oluşturulamadı; canlı kabul verilmedi. Firma şablonu bu turda kullanıcı
talebi doğrultusunda kapsam dışıdır. SolidWorks 2026 canlı kabul edilmedi.
Tam ISO uygunluğu veya imalata serbest bırakma iddiası yoktur.

## 30 Kasım 2026 doğrulaması

Windows 11 ve Türkçe SolidWorks 2025 SP5 (33.5.0) üzerinde güvenli test
kopyalarıyla SLDDRW ve PDF doğrulandı. Önceden açık, salt okunur kontrol
belgesinin etkinliği, kaydetme bayrağı ve dosya özeti korundu.

| Senaryo | Sonuç |
|---|---|
| Kademeli mil ve delikli plaka | A3 birinci açı. Yatay A4 üçüncü açı da delikli plakada doğrulandı. Örneklerde PDF sayfaları ve tek paftalı DXF denetlendi. |
| Basit prizmatik parça | Antetli örnek DRWDOT ile A3 üçüncü açı, 1:1 ve üç görünüş. SLDDRW, PDF ve DXF doğrulandı. |
| Tek ve çok gövdeli sac | Tek gövde için iki, iki gövdeli parça için üç pafta. Her kayıtlı açınım konfigürasyonuna bağlı görünüş yeniden açılışta bulundu. |
| Konfigürasyonlu ve bastırılmış bileşenli montaj | BOM paftası ve adetler yeniden okundu. Balon yerleşimi ve ölçü bulunmayan görünüşler için kontrol bulguları kaydedildi. |
| Eksik referans | İşlem gerekçesiyle reddedildi ve resim yayımlanmadı. |
| İç kademeli mil kesiti | Ayrı paftada ana görünüşe bağlı A-A kesiti, tarama ve iç kademeler SLDDRW ve PDF'de bulundu. İmalat ölçüleri eksik olduğu için kontrol bulguları var. |
| Küçük radyüs detayı | B detay görünüşü ve 2:1 ölçeği doğrulandı. Pafta ölçeği değişince detayın mutlak ölçeği yeniden uygulanır. |

A4 PDF’de 297 × 210 mm, gerçek A4 etiketi, 1:2 pafta ölçeği ve 1:5 izometri
etiketi görsel olarak kontrol edildi. A3 mil PDF’sinde 420 × 297 mm,
1:1 pafta, 1:2 izometri ve üç model ölçüsü doğrulandı. Şablon
alanlarının ve büküm notlarının üretim kabulü ayrıca yapılır.

Montaj balonları ve sac ölçülerinde çakışma / görünüş üzerine gelme bulguları
var. A4 örneğinde çap ölçülerinin liderleri kesişiyor. Bu çizimler işlem
raporunda WARNING durumundadır. Firma şablonları, Hole Wizard delikleri ve
SolidWorks 2026 canlı kabul bekliyor. Hole Wizard test parçası bu oturumda
oluşturulamadığı için bu senaryoya başarı verilmedi.

## 19 Kasım 2026 doğrulaması

Durum (18 Kasım 2026, **gerçek SolidWorks 2025 SP5, revizyon 33.5.0, Türkçe arayüz**,
Windows 11): 19 Kasım itibarıyla 7 senaryo **geçti**, 1 senaryo **çalıştırılmadı** (firma şablonu).
(Çok gövdeli sac fixture'ında iki gövde de 3 mm çıktı; SolidWorks istenen 2 mm'yi uygulamadı.)

| # | Senaryo | Sonuç |
|---|---|---|
| 1 | Kademeli mil | geçti |
| 2 | Delikli plaka | geçti (5 delik → 5 merkez işareti, 5 model ölçüsü) |
| 3 | Tek gövdeli sac | geçti (açınım + gövde başlığı) |
| 4 | Çok gövdeli sac | 18 Kasım: kaldı. 19 Kasım: **geçti** (gövde başına açınım paftası; görünüş kayıtlı açınım konfigürasyonuna bağlanır, yeniden açılışta korunur) |
| 5 | Konfigürasyonlu montaj | geçti (`Konfig-B`, BOM adetleri doğrulandı) |
| 6 | Bastırılmış bileşenli montaj | geçti (bastırılmış bileşen BOM'da sayılmadı) |
| 7 | Eksik referans | geçti (reddedildi, SLDDRW yayımlanmadı) |
| 8 | Firma şablonları | çalıştırılmadı: firma DRWDOT / SLDDRT / BOM şablonu yok |

Aynı senaryolar 19 Kasım 2026'da birleşik kodla (bulut commit'i `ad55ed7` dahil) yeniden
geçti. Antet içeren bir DRWDOT ile mil ve plaka şablonun kendi sayfasında (`template`)
kuruldu ve şablonun anteti korundu.

Arayüzden gerçek SolidWorks'te (19 Kasım 2026, delikli plaka, SolidWorks'te açık belge):

| Yol | Sonuç |
|---|---|
| Masaüstü uygulaması · Üretim → Otomatik Teknik Resim → Aktif dosyayı al → Resimleri oluştur | 18/18 aşama, Uyarılı, SLDDRW + PDF, 5 merkez işareti, 5 ölçü (124,8 sn) |
| SolidWorks eklentisi 2.3.2 (kurulu MSI) · GOKWORKS sekmesi → Otomatik Teknik Resim → Resimleri oluştur | 18/18 aşama, Uyarılı, SLDDRW + PDF, A3 ISO antet, 5 merkez işareti, 5 ölçü (29,6 sn) |

Eklentinin kaynak kopyası, Python'u ve `CommandInProgress` ile kabul senaryoları da masaüstüyle
aynı sonucu verdi. Bir SolidWorks penceresi açıkken ikinci bir SolidWorks örneği başlatılıp
zorla kapatıldığında eklenti işi görünüş oluştururken takıldı; temiz oturumda tekrarlanmadı.

1–7 fixture'ları kullanıcı dosyası değildir; `tools/automatic_drawing/build_live_fixtures.py`
ile API'den sıfırdan üretildi. Varsayılan şablon `Teknik Resim.DRWDOT` (sayfa biçimsiz)
kullanıldı; antet olarak kurulumun `a3 - iso.slddrt` dosyası uygulandı. Modüldeki diğer
testler ham COM taklitleri (fake/mock) kullanır; çağrı sözleşmesini sınar, CAD
doğrulaması değildir. Modülsüz adım adım API denemesi:
`tools/automatic_drawing/sw_drawing_probe.py`.

## Çalıştırma (Windows, lisanslı ve açık SolidWorks)

```bat
set GOKWORKS_DRAWING_LIVE_TEMPLATE=C:\Kabul\sablon\A3.drwdot
set GOKWORKS_LIVE_SHAFT=C:\Kabul\01-mil\kademeli_mil.SLDPRT
rem ... aşağıdaki tablodaki diğer değişkenler
python -m modules.automatic_drawing.live_acceptance --report kabul.json --output C:\Kabul\cikti
```

Ayrıca `pytest modules/automatic_drawing/tests/test_live_solidworks.py -rs`
aynı senaryoları çalıştırır. Eksik senaryo SKIP olur ve nedeni yazılır.

Betik her senaryo için bir rapor satırı yazar:

- **geçti**: Resim üretildi, beklenen kontroller sağlandı ve kaynak klasör değişmedi.
- **kaldı**: Sorunlar `problems` alanında listelenir.
- **çalıştırılmadı**: Fixture, Windows veya SolidWorks oturumu yoktur. Bu durum hiçbir zaman "geçti" sayılmaz.

Betik, raporu yazdıktan sonra üretilen SLDDRW ve PDF dosyalarının bir mühendis
tarafından SolidWorks'te açılıp gözle incelenmesini gerektirir. Otomatik
kontroller resim kalitesini (ölçü yerleşimi, okunabilirlik, standart uygunluğu)
onaylamaz.

## Kaynak dosya güvenliği

- Her fixture **kendi klasöründe** durmalıdır. Montajın bileşenleri de aynı klasörde veya alt klasörlerinde olmalıdır.
- Betik, klasördeki her dosyanın SHA256 değerini çalıştırmadan önce ve sonra karşılaştırır. Bir dosya değişirse, resim sonucu ne olursa olsun senaryo **kaldı** olur.
- Çıktı klasörünü (`--output`) fixture klasörlerinin dışında seçin.
- Kullanıcının gerçek projeleri fixture olarak kullanılmamalıdır. Kopyalarla çalışın; modül kaynak modeli kaydetmez, ama kabul bunu da sınar.

## Fixture listesi

| # | Senaryo | Ortam değişkeni | Hazırlanacak fixture | Otomatik kontrol |
|---|---|---|---|---|
| 1 | Kademeli mil | `GOKWORKS_LIVE_SHAFT` | Tek gövde, en az 3 çap kademesi, 1 pah, 1 kama kanalı; kaydedilmiş ve tam yeniden oluşturulmuş SLDPRT | Sınıf `shaft`; SLDDRW + PDF; pafta kaydı |
| 2 | Delikli plaka | `GOKWORKS_LIVE_HOLED_PLATE` | 100×50×10 plaka, 4 adet Ø8 geçme deliği, 1 adet M6 Hole Wizard dişli delik, 1 havşa | Sınıf `plate`/`block`; merkez işaretleri istenir; SLDDRW + PDF |
| 3 | Tek gövdeli sac | `GOKWORKS_LIVE_SHEET` | 2 mm, 2 büküm, FlatPattern bastırılmamış, açınım konfigürasyonu hazır | 1 sac gövdesi; açınım görünüşü |
| 4 | Çok gövdeli sac | `GOKWORKS_LIVE_MULTIBODY_SHEET` | En az 2 sac gövdesi, farklı kalınlık; her gövde için mevcut açınım konfigürasyonu, güncel Cut List | Her gövde için ayrı açınım paftası |
| 5 | Konfigürasyonlu montaj | `GOKWORKS_LIVE_ASSEMBLY` + `GOKWORKS_LIVE_ASSEMBLY_CONFIGURATION` | En az 2 konfigürasyon; seçilen konfigürasyonda farklı bileşen adedi | Montaj okunur; istenen konfigürasyon kullanılır; BOM tablosu |
| 6 | Bastırılmış bileşenli montaj | `GOKWORKS_LIVE_SUPPRESSED_ASSEMBLY` | Etkin konfigürasyonda en az 1 bastırılmış bileşen | Bastırılmış bileşen ağaçta; BOM tablosu (adet elle kontrol edilir) |
| 7 | Eksik referans | `GOKWORKS_LIVE_MISSING_REFERENCE` | Bir bileşen dosyası silinmiş / yeniden adlandırılmış montaj kopyası | Durum `FAIL`, gerekçe bildirilir, **SLDDRW yayımlanmaz** |
| 8 | Firma şablonları | `GOKWORKS_LIVE_COMPANY_SOURCE`, `GOKWORKS_LIVE_COMPANY_DRWDOT`, `GOKWORKS_LIVE_COMPANY_SLDDRT`, `GOKWORKS_LIVE_COMPANY_BOM` | Firmanın gerçek DRWDOT, SLDDRT ve BOM şablonu + bir montaj | Şablonlarla SLDDRW + PDF; BOM tablosu (antet alanları elle kontrol edilir) |
| 9 | Hole Wizard delikli plaka | `GOKWORKS_LIVE_HOLED_PLATE_WIZARD` | Aynı eksende en az birkaç geometrik olarak ayrı Wizard deliği. Mümkünse eş delikler, diş ve karşı havşa | Tekrar açıldığında doğrulanabilir native delik bilgisi, gruplanmış ölçü notu veya delik tablosu |
| 10 | İç kademeli mil | `GOKWORKS_LIVE_BORED_SHAFT_SECTION` | Ana eksene hizalı, ortak uçlu farklı çaplarda iç silindirlerden oluşan mil | Kayıtlı kesit A-A ve ana görünüş bağı |
| 11 | Küçük radyüs detayı | `GOKWORKS_LIVE_SMALL_RADIUS_DETAIL` | Ana görünüşte okunabilen 0,3–2,9 mm arası modellenmiş radyüs | 1:1 ana paftadan 2:1, 5:1 veya 10:1 ölçekli kayıtlı detay B |

1–7 ve 9–11 numaralı senaryolar `GOKWORKS_DRAWING_LIVE_TEMPLATE` ile verilen DRWDOT'u kullanır.
9–11 için belirtilen geometriyi taşıyan ayrı test parçaları kullanılır.
3 ve 4 numaralı senaryoların kayıtlı açınım konfigürasyonları önkoşuldur.

## Elle incelenecekler (rapora eklenmeli)

- Ölçülerin okunabilirliği, çakışma, eksik imalat ölçüsü.
- Delik / diş / havşa açıklamaları ve delik tablosu. Tip, sayılar ve seçilen
  görünüş modelle karşılaştırılır.
- Kesit çizgisinin iç kademeyi kesmesi, A-A etiketi, detay B'nin dairesi ve ölçeği.
- Büküm çizgileri ve büküm notları.
- BOM adetleri: Bastırılmış bileşen sayılmamalıdır.
- Firma antetindeki özellik bağlantıları.
