# Sürüm notları

Her EXE sıradaki **Sürüm 1.x** numarasını alır; sürüm ve derlendiği commit
uygulamada **Hakkında** ekranında görünür. Notlar commit mesajlarından derlenip
elle kısaltılır. "Canlı SolidWorks doğrulaması gerekli" yazan maddeler yalnız
sahte COM nesneleriyle test edildi; deneme listesi
[docs/CANLI-SOLIDWORKS-DENEMELERI.md](docs/CANLI-SOLIDWORKS-DENEMELERI.md).

## Yayımlanmadı (bir sonraki EXE)

Kaynak: `7793f30` sonrası `main`.

**Sac hattı ve maliyet**
- Nesting'de adet artık iki kez çarpılmıyor: DXF/DWG aktarım listesi uygulanan
  takım/yedeği kaydeder, boş Nesting projesi bu ayarı alır.
- Fiyat tablosuna isteğe bağlı **delme süresi (sn)**; kesim süresi tahmini
  delme sayısını da içerir.
- Aynı malzeme iki adla kalmışsa (ör. *304* / *AISI 304*) **Yerleştir** öncesi
  birleştirme önerisi.
- Fiyat tablosu **CSV’den al… / CSV’ye ver…** ile atölyeler arasında paylaşılır.
- DXF/DWG'deki **Nesting'e gönder** düğmesi ve BOM'daki takım/yedek alanları
  kaldırıldı; aktarım listesi Nesting'e klasör içe aktarılırken okunur.
- Aynı klasöre yeniden DXF/DWG aktarımında değişen, yeni ve aynı kalan dosyalar günlüğe yazılır.
- Büküm sayısı aktarım listesine yazılır; Nesting'de **büküm** ve **abkant
  kurulum** fiyatı (canlı SolidWorks doğrulaması gerekli).
- Nesting levha ve artık stoku profil kesimle aynı stok veritabanında; kesim
  onayı defter hareketi olarak işlenir.

**Abkant ve büküm**
- Atölye büküm tablosu: K faktörü aracı yazar; K hesabı, Abkant ve Sac açınımı okur.
- Abkant **Sıra öner**: takım değişimi ve çevirmeye göre adaylar, en iyi üçü
  çarpışma kontrolünden geçer.

**Profil kesim, BOM, adlandırma**
- Profil kesimde gönye eşleştirme: aynı açılı uçlar tek kesimi paylaşır,
  çevrilen parça işaretlenir (canlı doğrulama gerekli).
- İsimlendirmede **Parça no şablonu** ve yeni pakete `Parça No` özelliği
  (canlı doğrulama gerekli).

**Diğer**
- Nesting çizim sekmesinde `?` komutu bütün komutları ve kısayolları listeler.
- Hidrolik ünitede faz basıncı, pompa/yağ dengesi ve sayısal taşma düzeltmeleri.
- Kullanıcı sayıları için tek kural (`shared/numbers.py`; ağırlık aracı kullanıyor).
- Dosya yazımı tek ortak atomik yazıcıda toplandı; ekrandaki "SOLIDWORKS"
  metinleri "SolidWorks" yazımına getirildi.

## Sürüm 1.1 · 3 Aralık 2026

Kaynak: `7793f30`.

- **Takım ve yedek adedi** DXF/DWG, Nesting ve Profil kesimde.
- **Kalınlığa göre kesim/delme fiyatı** ve kesim hızıyla plaka süresi tahmini;
  Nesting raporunda **parça birim fiyatı**.
- **DXF/DWG → Nesting aktarım listesi** (`GOKWORKS-aktarim.json`) ve
  **Nesting'e gönder**; tek malzeme kataloğu ve SolidWorks **malzeme eşleme** tablosu.
- Büküm katmanı kuralı tek yerde; Nesting büküm çizgilerini konturdan ayırır,
  DFM büküm kuralları (delik–büküm mesafesi, kısa flanş, rahatlatma kesiği).
- Abkant adımlarında **tonaj, hat yükü, takım sınırı** ve **geri yaylanma** tahmini.
- BOM'da özel özellik sütunları, malzeme ve kanıtlı üretim türü (canlı doğrulama gerekli).
- Hakkında ekranından tek ZIP **hata raporu**.
- Nesting **Çizim** sekmesi (CAD komutları, Ortho, nesne yakalama, XY cetvelleri,
  tutamaçla düzenleme) ve **elle yerleşim**.
- DXF önizlemede 2D açınım aç/kapa; açılış ekranı küçültüldü.

## Sürüm 1.0 · 2 Aralık 2026

Kaynak: `c3349ac`. Sürüm 1.x numaralandırmasının ilk EXE'si.
