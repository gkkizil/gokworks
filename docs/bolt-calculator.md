# Cıvata hesabı

> Eski Tk arayüzü için verilen görsel/rapor komutları tarihîdir. Bu betikler ve
> üretilmiş görseller güncel daldan kaldırılmıştır; yeniden incelemek için
> [temizlik öncesi sürümü](https://github.com/gkkizil/gokworks/tree/6c15dba372c5cee9e1454f28ab47d1d1852f3fc9) kullanın.

**Mühendislik hesapları → Cıvata hesabı**. SolidWorks bağlantısı gerektirmez. Metrik ölçü, kalite sınıfı, yük türü ve kuvvet girildiğinde sonuç canlı güncellenir. Mavi **Güvenli**, kırmızı **Güvensiz** ve yük girilmediğinde **Yük yok** gösterilir. Hatalı girişte önceki sonuç kaldırılır.

- M3–M39 arasındaki 18 metrik çap; **Kaba diş / İnce diş** ve çapa uygun **Diş adımı (mm)** seçimi. Kaba diş adımı sabittir. İnce dişte örneğin M10 için 1,25 / 1,00 / 0,75 mm sunulur. 4.6, 5.6, 8.8, 10.9 ve 12.9 çelik cıvata sınıfları.
- Çekme, kesme veya eşzamanlı birleşik yük. **kg yük / Newton (N) / kN** seçimi açılır listeden yapılır. Birim değişikliği girilmiş yükü dönüştürür; kapasite, yük okları ve pano aynı birimi kullanır. kg yük seçiminde kütle standart yerçekimi ile kuvvete çevrilir: **1 kg yük = 9,80665 N**. Önceki kgf tercihleri aynı kuvvet korunarak kg yük seçimine taşınır.
- Cıvata adedi, tek/çift kesme düzlemi, dişli/dişsiz kesit ve 1–10 arasında emniyet katsayısı. Varsayılan katsayı 2; tüm cıvatalar ve çift kesmedeki düzlemler eşit yük taşır.
- Yük okları, kapasite kullanımı, eşdeğer/izin verilen gerilme, mevcut emniyet ve çekme alanı. Hesap varsayımlarıyla panoya kopyalanabilir. Seçimler kaydedilir.
- Seçili emniyet hedefine göre yük marjı ve eşit yük paylaşımıyla gerekli en az cıvata adedi. Birleşik yükte mevcut diğer kuvvet sabitken toplam çekme/kesme sınırları. Adet otomatik değiştirilmez; gereksinim 1000'i aşıyorsa giriş sınırı belirtilir. Yük yoksa marj/adet önerisi verilmez.
- Somun altıgen yüzeyler, pah ve iç dişlerle çizilir. Büyütülmüş somun detayı açık deliği gösterir; montaj görünümünde dişli cıvata ucu somundan dışarı uzanır. Görsel ölçeksizdir, bir somun ölçü standardını doğrulamaz.

Sol sütunda parametreler ve kısa teknik bilgi, sağda mavi yük sınırı kartı, sonuç ve dinamik cıvata çizimi bulunur. Kart seçilen adet, emniyet katsayısı ve yük birimini kullanır. Birleşik yükte kart kapasite kullanımını gösterir; bağımsız çekme/kesme sınırları birlikte kullanılabilecek değerler değildir.

**Ölçüler** görünümü metrik seçimine göre `d` (nominal çap), `k` (nominal baş yüksekliği), `s` (anahtar ağzı) ve yaklaşık kılavuz deliğini günceller. Baş tablosu ISO 4017 nominal ölçülerini esas alır; DIN 933 ölçüleriyle karıştırılmaz (örneğin ISO M10 anahtar ağzı 16 mm'dir). Cıvata boyu temsili, toleranslar kapsam dışıdır. Yaklaşık `d − P` bir kılavuz deliği ön bilgisidir; bağlantı boşluk deliği ya da kesin matkap seçimi değildir. GitHub geometri tablolarıyla yapılan karşılaştırma ve sürüm farkları [cıvata referans notunda](../modules/bolt/README.md) açıklanır; referans standardı [ISO 4017](https://www.iso.org/obp/ui/#iso:std:iso:4017:ed-5:v1:en).

**Yük gösterimi** seçeneği önceki tek başlı cıvata, somun ve çekme/kesme oklarını korur. Güncel gerçek Tk ekranları: [Arşiv: Koyu](https://github.com/gkkizil/gokworks/blob/6c15dba372c5cee9e1454f28ab47d1d1852f3fc9/modules/bolt/examples/bolt-dimensions-dark.png) · [Arşiv: Açık](https://github.com/gkkizil/gokworks/blob/6c15dba372c5cee9e1454f28ab47d1d1852f3fc9/modules/bolt/examples/bolt-dimensions-light.png).

İnce diş seçimi çekme/diş kökü alanını, kapasiteyi, marjı, gerekli adedi ve
yaklaşık kılavuz deliğini yeniler. Dişsiz gövde kesme alanı nominal çapa bağlıdır.
Çap veya tür değiştiğinde geçerli mevcut adım korunur; uyumsuzsa yeni listenin
ilk adımı seçilir. Seçimler yeniden açılışta korunur; eski tercihler kaba diş
olarak açılır. İnce diş çiziminde baş ölçüleri temsili olarak işaretlenir;
ISO 4017 kaba diş etiketi kullanılmaz.

Adım listesinde kaba değer **Standart**, ISO 262 seçili ince ölçüler
**ISO 262**, diğer sunulan ince geometriler **İnce diş** olarak etiketlenir.
Çapın standart kaba adımı, ince diş seçiliyken de üst satırda görünür;
örneğin **M10 standart (kaba): 1,50 mm**. Etiketler hesap girdisine veya
kaydedilen sayısal adım değerine eklenmez.

İnce diş eklemesinde **26 ilgili kontrol geçti**: 15 hesap, 8 gerçek Tk ve
3 ölçü verisi kontrolü. İnce diş referans alanları, kaba/ince geçişi, geçersiz
adım, çapa uygun listenin yenilenmesi, birim dönüşümü, sayfa önbelleği ve tercihlerin
yeniden açılışta korunması kontrol edildi. Açık/koyu gerçek ekranlar güncellendi.

14 Ekim arayüz revizyonunda **14 ilgili kontrol geçti**: 8 hesap, 4 gerçek Tk
ve 2 ölçü verisi kontrolü. Açık/koyu temada 1240×860 ekran görüntüleri referans
düzenle karşılaştırıldı; ölçü çizimi bu boyutta ilk görünümde tamamen açıktır.
Küçük pencerede çizime ve girişlere sütun kaydırmalarıyla ulaşılır. Kapasite,
birim dönüşümü, birleşik yük, geçersiz giriş ve sayfa önbelleği de kontrol edildi.

GitHub referanslarıyla yapılan hesap iyileştirmesinde **20 ilgili kontrol geçti**:
12 hesap, 6 gerçek Tk ve 2 ölçü verisi kontrolü. Minimum adedin güvenli sonucu
sağlaması ve bir eksik adedin sınırı aşması, tam sayı sınırları, 1000 üzeri
gereksinim, yük marjı, eşzamanlı kapasite, kg/N/kN dönüşümü ve geçersiz girişte
önceki önerinin temizlenmesi doğrulandı. Açık/koyu gerçek ekran görüntüleri
güncellendi; tüm uygulama testleri veya EXE derlemesi çalıştırılmadı.

## Hesap yöntemi

`d` nominal çap, `P` adım (mm); kuvvetler N, alanlar mm², gerilmeler MPa (= N/mm²). `n` cıvata adedi, `m` kesme düzlemi adedi, `s` hedef emniyet katsayısıdır.

```text
Çekme alanı As = π/4 × (d − 0,938194P)²
Dişli kesmede Ak = π/4 × (d − 1,226869P)²
Dişsiz kesmede Ak = πd²/4
σ = Ft / (n As)
τ = Fv / (n m Ak)
σeş = √(σ² + 3τ²)
İzin verilen gerilme = Sp / s
Kullanım = σeş / (Sp / s)
Mevcut emniyet = Sp / σeş
Güvenli koşulu: kullanım ≤ 1
Yük marjı = 1/kullanım − 1 (yük varsa)
Gerekli adet = yukarı yuvarla(√[(Ft/As)² + 3(Fv/(m Ak))²] / (Sp/s))
Mevcut Fv sabitken toplam Ft sınırı = n As √[(Sp/s)² − 3τ²]
Mevcut Ft sabitken toplam Fv sınırı = n m Ak/√3 × √[(Sp/s)² − σ²]
```

Gerekli adet en az 1'dir ve sınırdaki tam sayılar mevcut güvenli/güvensiz hesabıyla karşılaştırılır. Diğer kuvvet tek başına sınırı aşmışsa birleşik yük için geçerli sınır yoktur. Bu sınırlar eklenebilecek yük değildir ve aynı anda kullanılabilecek yeni bir yük çifti oluşturmaz. Marj, seçili deney yükü gerilmesi/emniyet sınırına göredir; akma veya kopma marjı değildir.

Hesapta kullanılan muhafazakâr deney yükü gerilmesi `Sp`:

| Sınıf | Sp (MPa) |
| --- | ---: |
| 4.6 | 225 |
| 5.6 | 280 |
| 8.8, d ≤ 16 mm | 580 |
| 8.8, d > 16 mm | 600 |
| 10.9 | 830 |
| 12.9 | 970 |

Malzeme değerlerinin dayanağı ISO 898-1:2013 kaba diş deney yükü gerilmesi tablosu; kaba diş adımları ISO 261, temel diş geometrisi ISO 68-1 / ISO 724'tür. İnce dişte de aynı muhafazakâr malzeme sınırları korunur. Özellikle 8.8 / M16 ve altı için 580 MPa kullanılır; ince dişe özgü daha yüksek bir değer, ilgili deney yükü tablosu bu ortamda doğrulanmadan uygulanmaz. İnce adımlar BAT geometri verileri ve FreeCAD ISO 262 tablosuyla karşılaştırılmıştır; [kaynak ve kapsam notu](../modules/bolt/README.md). Sp kopma dayanımı değildir. Von Mises gerilmesinin Sp/s ile karşılaştırılması bu uygulamanın ihtiyatlı statik ön kontrol yöntemidir; ISO 898-1 bir bağlantı tasarım standardı değildir. Dişli kesmede çekme alanından daha küçük olan temel diş kök alanı kullanılır; imalat toleransları ayrıca modellenmez.

Referans erişimleri: [ISO 898-1](https://www.iso.org/obp/ui/#iso:std:iso:898:-1:ed-5:v1:en), [ISO 261](https://www.iso.org/obp/ui/#iso:std:iso:261:ed-2:v1:en), [ISO 724](https://www.iso.org/obp/ui/#iso:std:iso:724:ed-2:v1:en). Standartların tam metni depoya dahil değildir. Önceki revizyonda dış teknik tablo erişimi reddedilmişti. 14 Ekim GitHub incelemesinde BAT, ranf_thread_fast ve bolt-analysis kaynakları okunarak hesap varsayımları karşılaştırıldı; bu karşılaştırma tam bir VDI/ECSS/NASA bağlantı analizi veya standart doğrulaması değildir. [İncelenen sürümler ve uygulanan iyileştirmeler](../modules/bolt/README.md).

## Ön yük ve sıkma momenti

İsteğe bağlı bölüm, seçilen çap, sınıf ve diş adımıyla tek tam gövdeli
cıvatanın montaj ön yükünü tahmin eder. Akma yüzdesi montajdaki eşdeğer
çekme ve burulma gerilmesine uygulanır. Diş ve baş altı sürtünmesini ayrı
girin. DKm boşsa, desteklenen çaplarda Bossard'ın standart baş ve orta
boşluk deliği ölçüleri kullanılır.

Sıkma momenti `Ma = Fm × (0,16P + 0,58d2 μG + DKm μK/2)` bağıntısından
hesaplanır. Sıkma faktörü aralığı, beklenen en düşük montaj ön yüklerinin
aralığını verir. Oturma miktarı ve toplam esneklik biliniyorsa tahmini kayıp
çıkarılır. **Hızlı tork** karşılaştırması aynı ön yükü kullanır ve seçilen
K ile bulunan momenti gösterir.

Sonuç ve CSV ön boyutlandırma kapsamını belirtir. Tam VDI 2230 bağlantı
rijitliği, işletme yükü ve yorulma kontrolleri kapsam dışıdır.
[Bossard referans değerleri](https://media.bossard.com/-/media/bossard-group/website/documents/technical-resources/en/f_047_en.pdf)

## Statik hesabın kapsamı

Bu ekran **cıvata gövdesinin statik ön kontrolünü** yapar. Tam yük taşıma kapasitesine sahip, ilgili sınıfa uygun karbon/alaşımlı çelik cıvata ve oda sıcaklığı kabul edilir. Paslanmaz A2/A4, listede bulunmayan özel diş adımları, azaltılmış baş/gövde ve özel bağlantı elemanları kapsam dışıdır.

Girilen çekme kuvveti cıvataların taşıdığı toplam kuvvettir. Ön sıkmalı bağlantıda dış kuvvet doğrudan bu alana girilmemelidir; ön yük ve bağlantı rijitliği ayrıca hesaplanır. Ön sıkma, diş sıyırması, plaka ezilmesi, kenar yırtılması, kayma/sürtünme, eğilme, eksantriklik, yorulma, darbe ve sıcaklık etkileri hesaplanmaz. Güvenli sonucu bağlantının bütün bu kontrolleri geçtiği anlamına gelmez. Seçilen emniyet katsayısı uygulama gereksinimine göre belirlenmelidir.

Ekrandaki çekme/kesme kapasiteleri tek başına etkiyen kuvvetler içindir; birleşik yükte ikisi aynı anda sınır değerlerinde kullanılamaz. Kuvvet dağılımı ve kapasiteye esas kesit **Hesap yöntemi** penceresinde açıklanır.

## Kontrol örnekleri ve görseller

M10 × 1,5 / 8.8 / 1 cıvata / s=2: As ≈ 57,99 mm², Sp=580 MPa, izin verilen gerilme=290 MPa. Yalnız 10 kN çekmede σ ≈ 172,44 MPa ve sonuç güvenlidir; yalnız çekme kapasitesi ≈ 16,82 kN'dir. Diş kökü alanı ≈ 52,29 mm²; tek kesmede 10 kN güvensiz, çift kesmede güvenlidir. 12 kN çekme ve 8 kN kesme ayrı ayrı güvenliyken birlikte σeş ≈ 336,21 MPa ile güvensizdir.

14 hedefli kontrol: 8 hesap testi, 3 gerçek Tk arayüz testi ve 3 sayfa ön yükleme/tema/ölçek testi. Birim dönüşümü, sınırın iki tarafı, geçersiz/sıfır yükler, yeniden açılış, seçimlerin korunması, küçük pencere, tema ve %125 ölçek kapsandı. Linux/Python 3.13/Tk 8.6 kullanıldı; Windows/SolidWorks çalıştırılmadı. [Arşiv: Test çıktısı](https://github.com/gkkizil/gokworks/blob/6c15dba372c5cee9e1454f28ab47d1d1852f3fc9/docs/reports/bolt/test-run.log).

[Arşiv: Açık tema](https://github.com/gkkizil/gokworks/blob/6c15dba372c5cee9e1454f28ab47d1d1852f3fc9/docs/reports/bolt/screenshots/tension-light.png) · [Arşiv: Birleşik yük, koyu tema](https://github.com/gkkizil/gokworks/blob/6c15dba372c5cee9e1454f28ab47d1d1852f3fc9/docs/reports/bolt/screenshots/combined-dark.png) · [Arşiv: 1000×690, güvensiz sonuç](https://github.com/gkkizil/gokworks/blob/6c15dba372c5cee9e1454f28ab47d1d1852f3fc9/docs/reports/bolt/screenshots/unsafe-dark-small.png)

[Arşiv: Cıvata hesabı, birleşik yük](https://github.com/gkkizil/gokworks/blob/6c15dba372c5cee9e1454f28ab47d1d1852f3fc9/docs/reports/bolt/screenshots/combined-dark.png)

Görseller çalışan Tk uygulamasından `docs/report-tools/capture_bolt_gui.py` ile alınır; hesaplar örnek girdilerle çalışır. Ek bağımlılık kurulması gerekmez.
