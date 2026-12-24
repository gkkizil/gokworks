# Sürüm notları

Her EXE sıradaki **Sürüm 1.x** numarasını alır; sürüm ve derlendiği commit
uygulamada **Hakkında** ekranında görünür. Notlar commit mesajlarından derlenip
elle kısaltılır. **Hakkında → Bu sürümde yenilikler** notları çevrimdışı açar.
"Canlı SolidWorks doğrulaması gerekli" yazan maddeler yalnız
sahte COM nesneleriyle test edildi; deneme listesi
[Aralık 2026 canlı kabul senaryoları](docs/live-checks-2026-12.md).

## Yayımlanmadı (bir sonraki EXE)

Kaynak: `7793f30` sonrası `main`.

**Yeni araç: Güç–devir hesabı** (Makine elemanları)
- 11 makine teknik katalog tarzında, gerçek oranlarla çiziliyor (IEC motor, redüktör, makara,
  halat, kanca bloğu). Hareketler birbirine bağlı: tambur çevre hızı bant hızına eşit, halat sarımı
  kancayı kaldırıyor, sac merdaneden ince çıkıyor. Vinçte ve yürütmede fren anı görünüyor.
- Girişler gruplu ve sahadaki dille yazıldı; ipuçları değerin nereden ölçüleceğini söylüyor.
  Üstte dört ana sonuç kartı (gereken güç, seçilen motor, çıkış devri, çıkış momenti), altta
  değer ve birim sütunları hizalı ayrıntı tablosu.
- Konveyör (parça ve dökme yük), kovalı elevatör, helezon götürücü, döner tabla,
  döner silindir, halatlı kaldırıcı, yürütme (araba/kren), vidalı kaldırıcı, sıvı
  karıştırıcı, soğuk tel çekme ve soğuk haddeleme için motor gücü, redüktör çıkış
  devri ve momenti, önerilen standart motor ve tahvil oranı.
- Kalkış süresi, atalet faktörü ve yük sınıfı (U/M/H); vinç ve yürütmede fren seçimi,
  kalkış ve duruş süresi ile duruş yolu.
- Uygulamalar hareketli şemalı kartlarla seçilir; sağdaki **Canlı şema** makinenin
  hareketini gösterir, *Hareketli şemalar* kutusuyla kapatılır.

**Kayış–kasnak tasarımı**
- Şema teknik katalog tarzında: kanallı/dişli kasnak, göbek, kama ve burç; kızaklı motor ve
  rulman yatağı; kalınlıklı kayış, gergin/gevşek kol ve köşede profil kesiti. Kayış işaretleri
  hesaplanan hızla ilerler, kasnaklar ω = v/R ile döner. D₁, D₂, C, β₁ ölçüleri şemada.
- Girişler sahadaki dille (ör. *Motor kasnağı çapı D₁*, *Mil arası C (merkezden merkeze)*),
  ipuçları ölçünün nereden alınacağını söylüyor. Üstte dört sonuç kartı (çıkış devri, kayış boyu,
  mil arası, kayış hızı), altta Özellik/Değer/Birim sütunları hizalı tablo. Aday ve karşılaştırma
  tablolarında birimler başlıkta, sayılar sağa hizalı.

**Dişli hesabı**
- Sonuçlar değer değiştikçe kendiliğinden güncelleniyor; *Hesapla* düğmesi kalktı. Tür seçimi
  sağ üstte, grubuyla birlikte (*Silindirik · Dış düz*, *Redüktör · Planet dişli sistemi* gibi).
- Üstte dört sonuç kartı (çevrim oranı, eksen arası, çıkış devri, ideal çıkış torku), altta
  açılır *Tüm sonuçlar* tablosu: Özellik/Değer/Birim sütunları hizalı. Seyrek kullanılan girişler
  *Gelişmiş*, hesap varsayımları *Hesap kapsamı ve varsayımlar* altında.
- Şemalar teknik resim gibi: göbek, kama, eksen çizgileri, d₁/d₂/a ölçüleri, dönüş okları ve
  kavrama doğrusu. Yalnız hesap yapılan türlerde boş hareket alanı ve CAD düğmeleri gizli.

**Parametrik mil**
- SolidWorks'te çizim sırasında başka bir belge öne geçerse mil artık *Equation failed* hatasıyla
  yarıda kalmıyor; parça yeniden etkinleştirilip denklem eklenir. SolidWorks denklemleri yine
  reddederse mil girilen ölçülerle tamamlanır; ölçülerin birbirine bağlı olmadığı ve
  SolidWorks'ün neyi reddettiği ekranda yazar.

**Sac hattı ve maliyet**
- DXF/DWG aktarımı çıktı klasörüne artık `GOKWORKS-aktarim.json` yazmıyor;
  aktarım listesi uygulamanın veri klasöründe tutulur, Nesting yine okur.
  Eski listeler klasör yeniden aktarılınca çıktı klasöründen kaldırılır.
- Nesting'de adet artık iki kez çarpılmıyor: DXF/DWG aktarım listesi uygulanan
  takım/yedeği kaydeder, boş Nesting projesi bu ayarı alır.
- Fiyat tablosuna isteğe bağlı **delme süresi (sn)**; kesim süresi tahmini
  delme sayısını da içerir.
- Aynı malzeme iki adla kalmışsa (ör. *304* / *AISI 304*) **Yerleştir** öncesi
  birleştirme önerisi.
- Fiyat tablosu **CSV’den al… / CSV’ye ver…** ile atölyeler arasında paylaşılır.
- DXF/DWG'deki **Nesting'e gönder** düğmesi kaldırıldı; aktarım listesi Nesting'e
  klasör içe aktarılırken okunur.
- Takım ve yedek adedi yalnız Nesting'de girilir: DXF/DWG, BOM ve Profil kesimden
  kaldırıldı. Takım/yedekle kaydedilmiş eski profil projelerinde kesilecek adet
  satırın *Adet* değerine yazılır, plan değişmez.
- Aynı klasöre yeniden DXF/DWG aktarımında değişen, yeni ve aynı kalan dosyalar günlüğe yazılır.
- Nesting parça etiketleri DXF markalama katmanı veya isteğe bağlı QR kodlu
  3 × 8 A4 PDF olarak alınabilir.
- Nesting DXF çıktısında isteğe bağlı giriş çizgisi ve mikro bağlantı önerileri.
- Büküm sayısı aktarım listesine yazılır; Nesting'de **büküm** ve **abkant
  kurulum** fiyatı (canlı SolidWorks doğrulaması gerekli).
- Kesim onayı levha ve artık stok hareketlerini deftere kaydeder. Hareketler
  CSV ve Excel'e aktarılır. Profil stok veritabanı şema yükseltmeden önce yedeklenir.

**Abkant ve büküm**
- Atölye büküm tablosu: K faktörü aracı yazar; K hesabı, Abkant ve Sac açınımı okur.
- Abkant **Sıra öner**, sekiz ve üzeri bükümde iyileşen sıranın komşularını
  yeniden tarar. En iyi üç aday çarpışma kontrolüne alınır.

**Profil kesim, BOM, adlandırma**
- Profil kesimde gönye eşleştirme: aynı açılı uçlar tek kesimi paylaşır,
  çevrilen parça işaretlenir (canlı doğrulama gerekli).
- İsimlendirmede **Parça no şablonu** ve yeni pakete `Parça No` özelliği
  (canlı doğrulama gerekli).
- İsimlendirme: SolidWorks "GetPackAndGo başlatılamadı · Parametre seçime
  bağlı değil" hatasında Pack and Go artık SolidWorks'ün tür kitaplığıyla
  doğrudan, program içinden açılır. PowerShell'i grup ilkesiyle engelleyen
  bilgisayarlarda da çalışır (SolidWorks 2025 SP5'te tarama ve kayıt denendi).

**Diğer**
- İletişim e-postası **orhan@gokworks.com** oldu (Hakkında / İletişim ve README).
- **Yeni sürüm uyarısı:** EXE açılışta gokworks.com'daki en yeni sürümü sorar;
  daha yenisi varsa sağ altta *Yeni sürüm mevcut* düğmesi çıkar, kullanıcı
  istediği zaman indirme sayfasını açar. Yalnız sürüm sorulur; bu sürümden
  sonraki EXE'lerde çalışır.
- **Uygulama içinden güncelleme:** *Yeni sürüm mevcut → Şimdi güncelle* yeni EXE'yi
  ilerleme çubuğuyla aynı klasöre indirir, boyutunu ve dosya türünü denetler, eski
  EXE'nin yerine koyar ve isterseniz GOKWORKS'ü yeniden başlatır (kaydedilmemiş işler
  önce sorulur). İndirme yarım kalırsa ya da klasör yazmaya kapalıysa eski EXE
  yerinde kalır ve indirme sayfası önerilir.
- Köşe kaynağı için yönsel ve basitleştirilmiş ön boyutlandırma. Kaynak ölçüsü
  boğaz a veya bacak z, dikiş sayısı ve yük kN veya kg olarak *dikiş boyunca / dikişe
  dik* girilir. Kesit ve üstten görünüş çizimi, sade dilde “yeterli / yetersiz” sonucu,
  taşınabilecek yük ve yetmezse önerilen boğaz ya da dikiş boyu gösterilir.
  Kaynak yöntemi (MAG, MIG, örtülü elektrot, TIG, tozaltı, lazer, lazer hibrit, plazma)
  ISO 4063 numarasıyla seçilir; EN 1993-1-8'e göre köşe kaynağı dayanımını değiştirmez,
  çizime ve rapora yazılır, yönteme özgü notları gösterir.
- Rulmanlarda ISO 281 temel nominal ömür, devirden saate dönüşüm ve a1 katsayısı.
  Sayfada yükleri gösteren şematik rulman kesiti, güvenilirliğe göre ömür
  grafiği, alan açıklamaları, formüller ve yıl karşılığı bulunur.
- Rulman ömrü sayfasına **rulman seçici**: mil çapı, çeşit ve istenen ömre göre
  SKF standart serilerinden (7 çeşit, 298 rulman, delik 10-100 mm) uygun
  rulmanları önerir; seçileni C ve X/Y katsayılarıyla hesaba aktarır. Rulman türü
  bilyalı/makaralı yerine sabit, eğik, oynak, eksenel bilyalı ile silindirik,
  konik, oynak makaralı olarak seçilir.
- Cıvata hesabında isteğe bağlı montaj ön yükü, oturma kaybı ve sıkma momenti.
- Nesting çizim sekmesinde `?` komutu bütün komutları ve kısayolları listeler.
- Nesting çizim sekmesine LibreCAD 2.2.1 davranışıyla **Kırp, İki öğeyi kırp, Uzat,
  Boy değiştir, Ötele, Pah, Böl, Taşı/kopyala, Döndür, Ölçekle, Aynala, Gerdir, Çokgen,
  Ölçü, Yazı ve Bilgi**, çizgi yöntemleri (açılı, yatay/dikey, dik, açıortay, teğet) ve
  köşede "Kırp" seçeneği (ölçü/yazı DXF'te ayrı katmanda, kesime girmez);
  LibreCAD komut adları (TM, T2, LE, MO, CH, DI, MV, RO, SZ, MI, SS…), araç grupları
  ve yalnız etkin adımın seçenekleri. Karşılaştırma: [docs/nesting-cizim-librecad.md](docs/nesting-cizim-librecad.md).
- Nesting çizimine **Eğri** aracı: elips (`EA`), eliptik yay (`AE`), dört çizgiye teğet elips (`EI`),
  kutuya elips (`EB`),
  odaklardan (`EF`), merkez ve üç nokta (`E3`), dört nokta (`E4`)
  ve spline (`SPL`, `SP`); DXF'e tam ELLIPSE/SPLINE yazılır, delik olarak aktarılabilir.
  Elips Özellikler (`MP`) penceresinde düzenlenebilir.
- Daire yöntemleri: 2 nokta ve yarıçap (`CC`), teğet ve 2 nokta (`TD`), iki teğet ve
  nokta (`TR`), üç öğeye teğet (`T3`), yaydan daire (`CBA`).
- Ölçekle'de X/Y ayrı çarpan (`F 2;0,5`; daire ve yay elipse dönüşür) ve yazıda `\P` ile
  çok satır (DXF MTEXT).
- Çoklu çizgi düzenleme (`PD`, `PR`, `PT`, `PE`), tarama (`HA`), bloklar (`BC`, `IB`) ve
  açıklama katmanlarını gizleme (`LA`, Katmanlar menüsü).
- Köşe yuvarlatma yay ve dairelerle de çalışır; `JO` doğrusal çizgileri ve aynı çemberdeki yayları birleştirir.
- Yazıya açı alanı; Bilgi'de nokta–öğe mesafesi (`IP`) ve seçimde toplam uzunluk (`II`);
  açıortayda çizgi sayısı (açıyı eşit parçalara böler).
- Seçimde `SI` (çizginin kestiği öğeleri seç) ve `TN` (seçimi kaldır); sola dönük kılavuzda
  yazı sağa hizalı.
- Blok eklemede ayrı açı ve ölçek alanı; blok yeniden adlandırma (`BR`) ve kitaplıktan silme (`BD`).
- Katman kilidi (`LK`, Katmanlar menüsü): kilitli katmandaki öğeler değişmez, DXF'te kilitli yazılır.
- `EI` LibreCAD 2.2.1 yapısıyla (köşegen kesişimi ve kaçış noktalarından teğet noktaları); yazıda yazı tipi ve
  9 konumlu hiza; blok eklemede sütun/satır dizisi; dar pencerede seçenek satırı düğmeleri kesmez.
- Çizimde LibreCAD katman ve kalem nitelikleri: kullanıcı katmanı ekle/güncel/düzenle/sil (`LAN`, `LAC`, `LAR`,
  `LAD`), öğeler katman renginde ve çizgi tipiyle çizilir; Özellikler (`MP`) ve Nitelikler (`MA`) katman, renk,
  çizgi tipi ve kalınlık değiştirir; DXF'e öğe nitelikleriyle yazılır.
- Blok ekleri bloğa bağlı: Blok düzenle (`BE`) bütün ekleri yeniden çizer, Patlat (`XP`) eki ayırır.
- Çizim LibreCAD 2.2.1.6 ile karşılaştırıldı: blok dizisi açıyla dönmez, noktayla ölçekte hedef merkez–referans
  doğrusuna izdüşürülür, aynı köşe yeniden yuvarlatılınca eski yay silinir, gizlenen güncel katmanın yerine Kesim güncel olur.
- Çizim komut adları LibreCAD 2.2.1.6 listesiyle düzeltildi: `DA` açı ölçüsü, `DS` hizalı ölçü, `II` nokta–öğe mesafesi,
  `OR` çizgiye dik daireye teğet (yeni; dik çizgi `LO`), `SI` kesişim yakalama, `LA` açılı çizgi (`LA <katman>` katman),
  `RE`/`RECT`, `PA`/`LL`, `CI`, `AR` ve uzun `mod…` adları; `SE/SM/SC/NP/SO` yakalama, `RR/RN` Ortho, `K`, `ZA`, `UN`, `R/RD`.
  `A`/`ARC` GOKWORKS'teki gibi 3 noktalı yay kalır. Uzun adlarla değişen eski kısayollar: toplam uzunluk `LEN`,
  kesişen seçimi `KESİŞENSEÇ`, blok silme `BLOKSİL`.
- Köşesi yuvarlatılmış konturda tarama (`HA`) bölgeyi bulamıyordu; düzeltildi.
- Çizime LibreCAD 2.2.1.6'nın kalan araçları: yıldız (`ST`), tek noktadan ölçülü dikdörtgen (`RE1`), noktadan
  çizgiye (`P2L`), serbest çizim (`FH`), eksen değiştiren zincir (`SL/SLX/SLY`), 4 noktalı ve odaklı parabol
  (`PL4`, `PLFD`), çizgi üzerinde noktalar (`LPOINTS`), artı işareti (`CX`), kır/böl ve boşluk (`BD`, `GL`),
  dilimle (`SLL/SLC`), çizgileri birleştir (`LJ`; önceden `T2` ile aynıydı), çoğalt (`DUP`), harflere ayır (`XT`).
  Görünüm: pencereyle yakınlaştır (`ZW`), kaydır (`ZP`), önceki görünüm (`ZV`), yeniden çiz (`RG`). Yakalama:
  ızgara (`SG`), mesafe (`SD`), elle orta oranı (`SMM`), yalnız-bu (`SNAPEXCL`), yatay/dikey kısıt (`RH/RV`),
  çizim tercihleri (`DP`). Artı ve dilim işaretleri Yardımcı çizgi katmanında; Nesting bu katmanı kesmez.
- Dar pencerede çok seçenekli araçlarda (ör. `RE1`, `SLL`, Blok ekle) seçenekler ezilmek yerine ikinci satıra geçer.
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

- SolidWorks PDF, DXF/DWG ve 3D aktarımı ile ürün ağacı ve Excel raporu.
- Sac yerleşimi, profil kesim, sac açınımı ve mühendislik hesapları.
