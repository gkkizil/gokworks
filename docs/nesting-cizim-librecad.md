# Nesting → Çizim ve LibreCAD 2.2.1.6 karşılaştırması

Amaç: LibreCAD kullanan biri, Nesting'in **Çizim** sekmesinde bildiği 2B
çizim ve düzenleme araçlarını aynı mantıkla kullanabilsin.

Kaynaklar:

- LibreCAD 2.2.1 kaynak kodu (`v2.2.1` etiketi):
  - `rs_modification.cpp` (trim, trimAmount, offset, bevel, cut, stretch,
    move/rotate/scale/mirror)
  - `rs_line.cpp`, `rs_arc.cpp`, `rs_atomicentity.cpp` (getTrimPoint,
    prepareTrim)
- LibreCAD kullanım kılavuzu (komut takma adları).

- LibreCAD `v2.2.1.6` etiketi (4 Aralık 2026'da `git ls-remote` ile görüldü): `v2.2.1` ile
  arasındaki fark ilgili dosyalarda tek tek karşılaştırıldı. Komut takma adları (`rs_commands.cpp`,
  310 ad) aynı; `rs_modification.cpp` farkları büyük ölçüde yeniden adlandırma. Davranış değişen
  yerler 2.2.1.6'ya göre uygulandı: blok dizisi açıyla dönmez (`RS_Insert::update`), ölçekte hedef
  nokta merkez–referans doğrusuna izdüşürülür (`rs_actionmodifyscale.cpp`), aynı köşe yeniden
  yuvarlatılınca eski yay silinir (`isOldFillet`), gizlenen güncel katmanın yerine görünür katman
  güncel olur (`ensureActiveLayerIsVisible`). Hiperbol eklenmesi GOKWORKS'te karşılığı olmayan yeni
  bir öğe türüdür.

Kılavuz ile kaynak ayrıştığında **2.2.1.6 kaynağının davranışı** esas alındı.
Ayrıntılar "Davranış notları" bölümünde.

**Durum anlamları:**

- **Tamam:** davranış uygulandı ve aşağıdaki testlerle doğrulandı.
- **Kısmi:** temel davranış var, alt seçenekler eksik.
- **Yok:** henüz uygulanmadı.

Testler `modules/nesting/tests/` altındadır. Qt'siz geometri testleri
`test_sketch_modify.py` ve `test_sketch_transform.py` dosyalarındadır.

## Arayüz

| Gereksinim | Durum | Not / test |
| --- | --- | --- |
| Araç grupları: Çizim, Düzenleme, Ölçülendirme, Seçim, Yakalama | Tamam | Şerit iki sıra. Dar (yalnız simge) şeritte grup başlığı düğmelerin genişliğine sığmazsa kısa ada (Ölçü, Düzen…) iner, sığmazsa yalnız ipucunda kalır; böylece şerit genişliği yazı tipine bağlı taşmaz. `test_manual_layout` (Windows fontlarıyla ve yedek fontla) |
| Alt yöntemler aracın açılır menüsünde | Tamam | Düğme seçili yöntemin simgesini gösterir. `test_sketch_drafting`, `test_sketch_trim_ui` |
| Yalnız etkin adımın seçenekleri | Tamam | Alt satırda yalnız etkin araca ait alanlar görünür (radyüs, mesafe, öteleme, pah 1/2, kopya, orijinali koru, Konturu kapat). `test_sketch_modify_ui` |
| Komut satırı, canlı X/Y, Ortho/Yakalama durumu | Tamam | Hepsi çizim sırasında görünür. F3/F8/F12 kısayolları çalışır. `test_sketch_drafting`, `test_sketch_snap`, `test_sketch_narrow_options` |
| 820×560'ta kırpılmayan komutlar | Tamam | Dar pencerede yalnız simge ve ipucu; adlar şerit ölçülen genişliğe (~1090 px) sığınca görünür. Şeridin minimumu ikon modu kadar, böylece yan panel (Özellikler) daraltılabilir. Açık/koyu tema, 820×560 ve 1500×900 ekran görüntüleri kontrol edildi (ölçü, açı ölçüsü, kılavuz, nokta, çok satırlı not, tarama, elips ve spline içeren çizimle; son turda dört çizgiye teğet elips, üçlü açıortay, açılı yazı, sola dönük kılavuz ve delikli tarama ile tekrarlandı; Katmanlar/Bloklar düğmeleri 820 px'te görünür; Eğri aracı eklenince Nokta, kesime girmediği için Ölçülendirme grubuna taşındı ve şerit genişliği değişmedi). Seçenek satırı sığmazsa Katmanlar/Bloklar/Sığdır yalnız simgeye geçer, yine sığmazsa seçenekler kendi satırına iner; 29 aracın her biri iki temada 820×560'ta kontrol edilir. `test_manual_layout`, `test_sketch_narrow_options`, `test_fusion_workbench` |
| Türkçe etiketler, LibreCAD komut adları | Tamam | GOKWORKS komutları korunur. `?` bütün listeyi gösterir. `test_sketch_librecad_commands`, `test_sketch_trim_ui` |
| Önizleme, Esc, geri al/yinele | Tamam | Esc önce noktaları, sonra seçili öğeleri / sınırı, sonra aracı bırakır. `test_sketch_librecad_commands`, `test_sketch_trim_ui`, `test_sketch_selection` |

## Kabul testleri

| Senaryo | Sonuç | Test |
| --- | --- | --- |
| Delikli parça (dış kontur, Ø20 delik, R5 köşe) çiz → Kırp ve Uzat ile düzelt → DXF kaydet → yeniden aç | Geçti: 4 LINE, 1 ARC (R5, merkez 95;55), 1 CIRCLE (R10). Sınırlar 0;0–100;60, bir delik, alan beklenenle aynı. | `test_sketch_acceptance::test_holed_part_edited_with_trim_and_extend_survives_a_dxf_round_trip` |
| Aynı delikli parça + ölçü, kılavuz, yazı, yardımcı çizgi, nokta ve tarama → DXF → yeniden oku | Geçti: açıklamalar kendi katmanlarında (DIMENSION/LEADER `GOKWORKS-OLCU`, TEXT `GOKWORKS-YAZI`, XLINE `GOKWORKS-YARDIMCI`, POINT `GOKWORKS-NOKTA`, HATCH `GOKWORKS-TARAMA`); okunan parçanın alanı, sınırları ve tek deliği açıklamasız çizimle aynı. Bu senaryo yuvarlatılmış köşede taramanın bölge bulamadığı hatayı ortaya çıkardı (uç noktalardaki yuvarlama farkı); düzeltildi. | `test_sketch_acceptance::test_holed_part_edited_with_trim_and_extend_survives_a_dxf_round_trip` |
| Trim/Extend Qt'siz: seçim yönü, teğetlik, kesişimsizlik, çoklu kesişim, çoklu çizgi parçası | Geçti: tıklanan taraf kalır; birden çok kesişimde tıklamaya en yakın; paralel/teğet uç/aynı öğe reddedilir; dairede teğet sınır reddedilir; Uzat ilk sınıra gider, teğet daireye değer; kapalı zincirde yalnız tıklanan parça değişir. | `test_sketch_modify` (12 test) |
| Çizim satırları: fare = komut satırı, Esc, geri al/yinele | Geçti: `L`, `LO`, `OR`, `LT`, `REC`/`RE`/`RE3`, `CI`, `C2`, `C3`, `A3`, `AR`, `PP`, `PA`=`MO`. Fare tıklamasının ürettiği nokta komut satırına yazılınca aynı öğe çıkar; son girişten önce Esc öğe eklemez; geri al çizimi siler, yinele geri getirir. | `test_sketch_librecad_commands` |
| Açık kontur aktarılmaz, Uzat ile kapanınca aktarılır | Geçti | `test_sketch_acceptance::test_open_contour_is_refused_on_transfer_until_extended` |
| Fare ve komut satırı aynı sonucu verir | Geçti: Kırp, İki öğeyi kırp, Taşı, Döndür, Bilgi, teğet yay, nokta, elips, üç öğeye teğet daire | `test_sketch_trim_ui`, `test_sketch_modify_ui` |
| Ölçü ve yazı kesim geometrisine girmez | Geçti: ölçü, açı ölçüsü, kılavuz, yazı ve noktalar ayrı listede tutulur. DXF'te `GOKWORKS-OLCU` / `GOKWORKS-YAZI` / `GOKWORKS-NOKTA` katmanlarında DIMENSION, LEADER, TEXT, POINT olarak yazılır. Nesting okuyucusu bunları atlar; aktarılan parçanın alanı ölçüsüz parçayla aynı. Sığdır bunları da kadraja alır. | `test_sketch_annotation` |
| Tarama, katman ve blok kesime girmez | Geçti: taranan bölge, gizli yazı katmanı ve blok tanımı olan çizimde aktarılan alan taramasız/bloksuz çizimle aynı; HATCH ve blok tanımı DXF'te, modelde INSERT yok. | `test_sketch_hatch`, `test_sketch_blocks` |
| Elips ve spline delikli parça DXF gidiş-dönüş | Geçti: dış kontur, elips delik, döndürülmüş elips delik, spline+çizgi delik → 2 ELLIPSE, 1 SPLINE, 5 LINE; yeniden okununca tek parça, 3 delik, alan beklenenle %1 içinde. | `test_sketch_curve::test_holed_part_with_ellipse_and_spline_round_trip` |
| Yardımcı (inşa) çizgileri kesime girmez | Geçti: Çizgi › Yardımcı çizgi (`XL`) sonsuz çizgi olarak ayrı listede tutulur, yakalamaya katılır, Sığdır'ı büyütmez. DXF'te `GOKWORKS-YARDIMCI` katmanında XLINE; Nesting okuyucusu XLINE/RAY'i atlar. Aktarılan parça 0;0–100;60. | `test_sketch_annotation::test_construction_lines_snap_but_never_reach_the_cut_or_the_fit` |

## Düzenleme araçları

Geometri türleri: Ç = çizgi, Y = yay, D = daire.

| LibreCAD aracı (komut) | GOKWORKS | Durum | Türler | Alt seçenekler ve eksikler | Test |
| --- | --- | --- | --- | --- | --- |
| Trim (`tm`, `modtrim`) | Kırp › Sınıra göre kırp (`TM`, `TRIM`, `KIRP`) | Tamam | Ç, Y, D | Tıklanan taraf kalır. Sınırın uzantısı da kullanılır, gerekirse öğe uzar. Çoklu kesişimde tıklamaya en yakın nokta seçilir. Kırpılan daire yaya dönüşür. Sınır sonraki kırpmalar için seçili kalır. | `test_sketch_modify`, `test_sketch_trim_ui` |
| Trim Two (`t2`, `tm2`) | Kırp › İki öğeyi birbirine kırp (`T2`) | Tamam | Ç, Y, D | Kesişmeyen öğeler ortak noktaya uzatılır. | aynı |
| Lengthen (`le`) | Uzat › Mesafe kadar (`LE`), Toplam uzunluğa (`BOYT`) | Tamam | Ç, Y | Eksi mesafe kısaltır. Yay açıyla uzar, 360°'yi aşamaz. Daire reddedilir. | aynı |
| — (Trim ile uzatma) | Uzat › Sınıra kadar (`EX`, `UZAT`) | Tamam | Ç, Y | GOKWORKS eki. Öğe yalnız uzar, ucun ilerisindeki ilk sınıra gider. | aynı |
| Offset (`mo`, `moff`) | Ötele › Mesafe ve taraf (`MO`), Noktadan geçen | Tamam | Ç, Y, D | Kopya sayısı var. İçe öteleme yarıçapı sıfırlayamaz. "Noktadan geçen" GOKWORKS ekidir. | `test_sketch_transform`, `test_sketch_modify_ui` |
| Fillet (`fi`) | Köşe › İki öğe (çizgi, yay, daire), Ortak köşe (`F`, `FI`) | Tamam | Ç, Y, D | Çizgi–çizgi, çizgi–yay/daire ve yay–yay. Teğet yuvarlatma tıklanan yerlere en yakın çözümdür; tıklanan parçalar kalır. Aynı köşe yeniden yuvarlatılınca iki öğenin uçlarını birleştiren ve ikisine de teğet olan eski yay silinir (2.2.1.6 `isOldFillet`; teğet olmayan pasta dilimi yayı kalır). "Kırp" kutusu (kapalıyken öğeler korunur); daire hiç kesilmez (LibreCAD gibi). | `test_sketch_drafting`, `test_sketch_modify_ui`, `test_sketch_fillet_curves` |
| Join (`pj`, birleştir) | Seç + `JO` (`PJ`, `BİRLEŞTİR`) | Tamam | Ç, Y | Uç uca/üst üste aynı doğrudaki çizgiler tek çizgi, aynı çemberde uç uca yaylar tek yay (tam turda daire) olur; birleşmeyenler kalır. Bağlı parçalar zaten tek kontur olarak aktarılır. | `test_sketch_polyline` |
| Bevel (`ch`) | Köşe › Pah (`CH`, `PAH`) | Tamam | Ç | Pah 1 / Pah 2 uzunlukları ve Kırp onay kutusu. Komut satırında `4 6` yazılabilir. | `test_sketch_transform`, `test_sketch_modify_ui` |
| Divide / Cut (`di`, `cut`) | Böl › Noktadan böl / düğüm ekle (`DI`, `PI`) | Tamam | Ç, Y | Daire, LibreCAD'deki gibi önce kırpılmalı. | aynı |
| Polyline: delete node (`pd`), delete between (`pr`), trim segments (`pt`), add node (`pi`), append (`pn`) | Böl › Düğüm sil (`PD`), İki düğüm arasını sil (`PR`), Parçaları kırp (`PT`); `PI` = Noktadan böl, `PN` = Çoklu çizgi | Tamam | Ç, Y | Çoklu çizgi bağlı LINE/ARC zinciridir; düğüm tıklamaya en yakın parça ucudur. `PD`/`PR` komşu parçaları tek doğruya çevirir (LibreCAD gibi), kapalı zincirde kısa yol silinir. `PT` iki çizgi parçasını kesişimde birleştirip aradakileri siler. | `test_sketch_polyline` |
| Polyline equidistant (`pe`) | Ötele › Konturu ötele (`PE`) | Tamam | Ç, Y | Bütün zincir tıklanan tarafa ötelenir; köşeler ötelenmiş parçaların kesişiminde birleşir, yaylar eş merkezli kalır. Kopya sayısı var; yayı yok eden mesafe reddedilir. | `test_sketch_polyline` |
| Stretch (`ss`) | Dönüştür › Gerdir (`SS`) | Tamam | Ç, Y, D | Pencere içindeki uçlar taşınır. Tek ucu içerde kalan yay açısını korur (LibreCAD bulge). | aynı |
| Move / Copy (`mv`) | Dönüştür › Taşı / kopyala (`MV`) | Tamam | Ç, Y, D | Kopya sayısı ve orijinali koru. Önce seçilen öğeler kullanılır ya da tıklanıp Enter ile onaylanır. | aynı |
| Rotate (`ro`) | Dönüştür › Döndür (`RO`) | Tamam | Ç, Y, D | Açı yazılır (`90`, `A 22,5`) ya da referans ve hedefle verilir. Kopya, orijinali koru. | aynı |
| Scale (`sz`) | Dönüştür › Ölçekle (`SZ`) | Tamam | Ç, Y, D, E, S | Eş oranlı: çarpan `2`, `F 1,5` ya da referans ve hedef noktası (2.2.1.6 gibi hedef, merkez–referans doğrusuna izdüşürülür; çarpan izdüşüm / referans uzaklığı). X/Y ayrı (LibreCAD "isotropic" kapalı): `F 2;0,5`; daire ve yay elipse dönüşür, elips asıl eksenlerine getirilip DXF'e doğru yazılır. Kopya sayısı ve orijinali koru çalışır. | `test_sketch_transform`, `test_sketch_curve` |
| Mirror (`mi`) | Dönüştür › Aynala (`MI`) | Tamam | Ç, Y, D | Orijinali koru. Yayın yönü çevrilir. | aynı |
| Move and Rotate (`mr`) | Dönüştür › Taşı ve döndür (`MR`) | Tamam | D | Açı alanı veya `A 30`; kopya k, k·Δ taşınıp taşınmış taban çevresinde k·açı döner (LibreCAD gibi). | `test_sketch_transform`, `test_sketch_modify_ui` |
| Rotate Two (`r2`) | Dönüştür › İki merkezli döndür (`R2`) | Tamam | D | İki açı alanı veya `90 -90`; ikinci merkez birinci dönüşle taşınır (LibreCAD gibi). Kopya/orijinali koru. | `test_sketch_transform`, `test_sketch_modify_ui` |
| Revert direction (`md`, `rev`) | Seçime `MD` | Tamam | Ç, Y | Yalnız komut satırından. | `test_sketch_modify`, `test_sketch_modify_ui` |
| Delete (`er`, `del`) | Seçiliyi sil, Delete, `ER` | Tamam | Hepsi | | `test_sketch_modify_ui` |
| Properties (`mp`) | Seç + `MP` › Özellikler penceresi; çoklu seçimde `MA` (Nitelikler) | Tamam | S | Tek öğe: çizgi uçları, daire merkez/yarıçap, yay merkez/yarıçap/açılar, elips merkez/yarı eksenler/eksen açısı (eliptik yayda parametre açıları). Altında LibreCAD kalemi: Katman, Renk (Katmandan veya ACI), Çizgi tipi (Katmandan, Sürekli, Kesikli, Eksen, Noktalı), Kalınlık (Katmandan, 0,13–2,00 mm). LibreCAD *Attributes* karşılığı `MA`: seçili bütün öğelerin katman/kalemi bir kerede; "Değiştirme" seçilen nitelik korunur. Geri alınabilir; DXF'e öğe nitelikleri (layer, color, linetype, lineweight) olarak yazılır. Spline için Taşı/Döndür/Ölçekle. | `test_sketch_properties`, `test_sketch_attributes` |
| Attributes (`ma`) | — | Uygulanamaz | | Kesim geometrisi tek katmandadır (`0`); renk/çizgi tipi kesimi etkilemez. Açıklamaların katmanı türünden gelir (aşağıda Katmanlar). | |
| Explode (`xp`), Explode text (`xt`) | Blok ekle patlatılmış ekler | Tamam (eşdeğer) | | Eklenen blok ayrı LINE/ARC/CIRCLE öğeleridir, çoklu çizgi zaten parçalıdır; ayrıca patlatma gerekmez. Yazı kesime girmediği için `xt` uygulanmaz. | `test_sketch_blocks` |

## Çizim araçları

| LibreCAD aracı (komut) | GOKWORKS | Durum | Eksikler |
| --- | --- | --- | --- |
| Line 2 points (`l`, `li`, `line`, `line2p`) | Çizgi › İki nokta (zincir) (`L`) | Tamam | Zincir, `C` ile kapatma, `@X,Y`, `@d<a`, uzunluk yazma, Ortho. Fare ve yazılan koordinat aynı çizgileri verir; Esc bitmiş kenarları bırakır, yarım kenarı atar; geri al kenar kenar. `test_sketch_librecad_commands`, `test_sketch_drafting` |
| Angle (`la`, `lineang`, `aline`), horizontal (`lh`), vertical (`lv`) | Çizgi › Açılı, Yatay, Dikey | Tamam | Açı alanı; ikinci noktada uzunluk yazılabilir. `test_sketch_modify_ui` |
| Orthogonal (`lo`, `lineperp`, `ortho`) | Çizgi › Çizgiye dik (`LO`) | Tamam | Noktadan seçilen çizgiye (uzantısına) dik. `test_sketch_librecad_commands`, `test_sketch_transform` |
| Orthogonal tangent (`or`, `linetancper`) | Çizgi › Çizgiye dik, daireye teğet (`OR`) | Tamam | Önce çizgi, sonra daire/yay; tıklanan taraftaki teğet noktasından çizgiye dik iner (2.2.1.6 `createLineOrthTan`). Yayda teğet noktası yay üzerinde olmalı. Önceki sürümde `OR` yanlışlıkla dik çizgiydi; dik çizgi `LO`. `test_sketch_librecad_commands` |
| Bisector (`bi`) | Çizgi › Açıortay (`BI`) | Tamam | Uzunluk ve Sayı alanı: sayı N ise açı N+1 eşit parçaya bölünür (LibreCAD "Number"). Uzunluk komut satırından da yazılır; geri alınabilir. `test_sketch_modify_ui`, `test_sketch_transform` |
| Tangent point–circle (`lt`, `tanpc`) | Çizgi › Noktadan daireye teğet | Tamam | Tıklanan taraf seçilir; yayda teğet noktası yay üzerinde olmalı. `test_sketch_librecad_commands`, `test_sketch_transform` |
| Rectangle (`re`, `rect`, `rect2`), 3 points (`rect3`) | Dikdörtgen (`REC`) › Karşılıklı köşeler, Döndürülmüş 3 nokta | Tamam | Fare = komut satırı, Esc, geri al/yinele. Tek noktadan ölçülü dikdörtgen: Dikdörtgen › Tek nokta (`RE1`, `RECT1`): genişlik, yükseklik, açı, 9 konumlu bağlantı noktası, köşe (düz/yuvarlak/pah), iç ölçü ve kenar seçenekleri. `test_sketch_librecad_commands`, `test_sketch_drafting`, `test_sketch_extras`, `test_sketch_librecad_extras_ui` |
| Parallel (`pa`, `ll`, `lineoff`), through point (`lp`) | Ötele › Mesafe ve taraf, Noktadan geçen | Tamam | `PA` ile `MO` aynı kopyayı verir. `test_sketch_librecad_commands`, `test_sketch_transform` |
| Polygons (`pp`, `pv`, `p2`) | Çokgen › Merkez ve köşe, Merkez ve kenar ortası, İki komşu köşe | Tamam | Kenar sayısı alanı veya komut satırına sayı. `test_sketch_transform`, `test_sketch_modify_ui` |
| Tangent circle–circle (`lc`) | Çizgi › İki daireye teğet | Tamam | Dış ve çapraz teğetten tıklanan yerlere en yakını; yaylarda teğet noktası yay üzerinde olmalı. `test_sketch_transform`, `test_sketch_modify_ui` |
| Relative angle (`lr`) | Çizgi › Çizgiye göre açılı (`LR`) | Tamam | Temel çizgi, üzerindeki yer; açı ve uzunluk alanlardan. `test_sketch_transform`, `test_sketch_modify_ui` |
| Freehand (`fh`) | Çizgi › Serbest çizim (`FH`) | Tamam | Basılı fareyle iz; 0,5 mm toleransla sadeleştirilip çizgi parçalarına çevrilir. `test_sketch_extras`, `test_sketch_librecad_extras_ui` |
| Circle center, point (`c`, `ci`) | Daire (`C`) › Merkez ve çevre | Tamam | Fare = komut satırı, Esc, geri al/yinele. `test_sketch_librecad_commands`, `test_sketch_drafting` |
| Circle 2 points (`c2`), 3 points (`c3`), center–radius (`cr`), tan-tan-radius (`tc`) | Daire › Çap üzerinden 2 nokta (`2P`), Çevreden 3 nokta (`3P`), Merkez ve sabit yarıçap, Teğet-teğet-yarıçap (`TTR`) | Tamam | `C2`, `C3`, `CR`, `TC` LibreCAD adlarıyla da çalışır (2.2.1 `rs_commands.cpp`: `tc` = circletan2cr). `test_sketch_librecad_commands`, `test_sketch_circle_methods` |
| 2 nokta + yarıçap (`cc`), teğet + 2 nokta (`td`), iki teğet + nokta (`tr`), üç öğeye teğet (`t3`), yaydan daire (`cba`) | Daire › 2 nokta ve yarıçap, Teğet ve 2 nokta, İki teğet ve nokta, Üç öğeye teğet, Yaydan daire | Tamam | Teğetler çizgi, yay veya daire olabilir (Apollonius çözümü; tüm çözümlerden tıklanan yerlere en yakını). `cc`'de merkez tıklanan taraftadır. `cba` yayı tam daireyle değiştirir. 2.2.1'de `tr` = circletan2cp; GOKWORKS `TTR` teğet-teğet-yarıçaptır (`tc`). Esc seçimleri bırakır. `test_sketch_circle_methods` |
| Arc 3 points (`a3`, `arc3p`), center (`ar`) | Yay (`A`) › 3 nokta, Merkez-başlangıç-bitiş (iki yön) | Tamam | Fark: LibreCAD'de `a`/`arc` merkezli yay; GOKWORKS'te `A`/`ARC` LibreCAD çalışmasından önce 3 noktalı yaydı, korunuyor. Merkezli yay `AR`. Fare = komut satırı, Esc, geri al/yinele. `test_sketch_librecad_commands`, `test_sketch_curve` |
| Tangent arc (`at`) | Yay › Teğet yay (uçtan devam) (`AT`) | Tamam | Çizgi veya yay ucundan teğet devam eder; bitiş noktası tıklanır. LibreCAD'deki yarıçap/açı ile bitirme yok. `test_sketch_transform`, `test_sketch_modify_ui` |
| Ellipse axis (`ea`), elliptic arc (`ae`) | Eğri › Elips (merkez, iki eksen) (`EA`, `EL`), Eliptik yay (`AE`) | Tamam | DXF'e tam ELLIPSE yazılır (kesim okuyucusu düzleştirir). Taşı/döndür/ölçekle/aynala tanımı tam dönüştürür; aynalanan yay da doğru yazılır. Kırp/Uzat'ta sınır olabilir (çizgi × elips tam çözüm), kendisi kırpılamaz/ötelenemez/bölünemez. Yakalama: merkez, çeyrek, uç, kesişim. `test_sketch_curve` |
| Ellipse inscribed (`ei`) | Eğri › Dört çizgiye teğet elips (`EI`); ek olarak Kutuya oturan elips (`EB`) | Tamam | LibreCAD 2.2.1 `RS_Ellipse::createInscribeQuadrilateral` ile aynı elips (2.2.1.6'da bu işlev değişmedi): her kenardaki teğet noktası, köşegenlerin kesişiminden ve öbür iki kenarın kaçış noktasından geçen çizginin o kenarı kestiği yer (karenin iç teğet dairesinin dörtgene projektif görüntüsü). Çizgiler hangi sırayla seçilirse seçilsin aynı sonuç; dışbükey dörtgen oluşmazsa uyarı. Fark: LibreCAD simetrik olmayan yamukta elips çizmez, GOKWORKS aynı kuralla çizer. Dikdörtgende kenar ortalarına, karede daireye eşit. Esc, geri al. `test_sketch_curve` |
| Ellipse foci (`ef`), center + 3 points (`e3`), 4 points (`e4`) | Eğri › Odaklardan (`EF`), Merkez ve üç nokta (`E3`), Dört nokta (`E4`) | Tamam | `ef`: iki odak + elips üstünde nokta (odak uzaklıkları toplamı = 2a). `e3`: merkez + üç nokta (merkezli konik, doğrusal çözüm). `e4`: eksenleri yatay/dikey dört nokta (LibreCAD ile aynı kısıt). Önizleme, Esc, geri al; fare ve komut satırı aynı sonuç. `test_sketch_curve` |
| Spline (`spl`, `sf`), spline through points (`sp`, `stp`) | Eğri › Kontrol noktalı spline, Noktalardan geçen spline | Tamam | Kübik B-spline; Enter bitirir, ilk noktaya tıklamak kapatır, Esc vazgeçer. DXF SPLINE kontrol noktalarıyla yazılır, böylece kesim çizilenle aynıdır. Yön çevir (`MD`) çalışır. `test_sketch_curve` |
| Polyline (`pl`) | Çizgi › Çoklu çizgi (`PL`, `PN`), "Yay" kutusu | Tamam | Çizgi ve teğet yay parçaları, `C` ile kapatma. Tek nesne değil: ayrı LINE/ARC olarak kaydedilir, Nesting uçları birleştirir. Düzenleme komutları (`pd`, `pr`, `pt`, `pe`) yukarıda. `test_sketch_modify_ui`, `test_sketch_polyline` |
| Text (`tx`, `mt`) | Yazı › Yazı ekle (`TX`, `MT`), Ölçü veya yazıyı sil | Tamam | LibreCAD 2.2.1 yazı penceresindeki temel ayarlar: metin, yükseklik, açı, yazı tipi (Standart varsayılan, LibreCAD "standard"; ISO, Arial → DXF yazı stili), 9 konumlu hiza (sol/orta/sağ × alt/orta/üst; ekranda satır satır, DXF TEXT hizası ve MTEXT bağlantı noktası) ve `\P` ile çok satır (MTEXT). Fark: genişlik ve satır aralığı çarpanı yok (1 kabul edilir). `test_sketch_annotation` |
| Dimensions aligned (`ds`, `dimaligned`), linear/horizontal (`dl`, `dh`), vertical (`dv`), radius (`dr`), diameter (`dd`) | Ölçü (`DS`, `DH`, `DV`, `DR`, `DD`; `DIM`, `ÖLÇÜ` hizalı) | Tamam | Yazı yüksekliği seçilir, ondalık virgül. Ölçüler geometriye bağlı değil, geometri değişince güncellenmez. `test_sketch_annotation` |
| Point (`po`) | Nokta (`PO`) | Tamam | DXF POINT, `GOKWORKS-NOKTA` katmanında; kesime girmez, Yazı › Sil ile silinir. Nokta stili (PDMODE) yok. `test_sketch_annotation` |
| Angular dimension (`da`, `dan`, `dimangular`) | Ölçü › Açı (`DA`) | Tamam | İki çizgi, sonra yay yeri; yayın bulunduğu bölgedeki açı. DXF açısal DIMENSION. Önceki sürümde açı ölçüsü `DG`, hizalı ölçü `DA` idi; 2.2.1.6'da `da` açı, `ds` hizalı, `dg` ölçüleri yeniden oluştur (GOKWORKS'te ölçüler hep güncel, `DG` bunu bildirir). `test_sketch_annotation`, `test_sketch_librecad_commands` |
| Leader (`ld`) | Yazı › Kılavuz (`LD`) | Tamam | Ok ucu, kırık çizgi, Enter ile bitir; yazı son noktada. Son kol sola dönükse yazı sağa hizalı biter (ekranda ve DXF TEXT'te). DXF LEADER + TEXT, kesime girmez. `test_sketch_annotation` |
| Hatch (`ha`) | Yazı › Tarama (`HA`) | Tamam | Tıklanan kapalı bölge (delikler boş kalır); açı ve aralık alanı. DXF HATCH (ANSI31), `GOKWORKS-TARAMA` katmanında; Nesting okuyucusu atlar, aktarılan alan değişmez. Yazı › Sil ile silinir. Katı dolgu ve diğer desenler yok. `test_sketch_hatch` |

## Seçim, yakalama, bilgi

| LibreCAD | GOKWORKS | Durum | Not |
| --- | --- | --- | --- |
| Tekli/çoklu seçim, pencere | Seç: tıklama, Ctrl, seçim kutusu, çift tıkla kontur | Tamam | `test_sketch_selection` |
| Select all (`sa`, `selectall`), invert (`is`, `invertselect`), deselect (`tn`, `deselectall`) | `SA`, Ctrl+A, `IS`, `TN` | Tamam | `test_sketch_modify_ui`, `test_sketch_librecad_commands` |
| Kesişen/kontur seçimi (diğer seçim komutları) | Çift tıkla kontur, `KESİŞENSEÇ` çizginin kestiklerini seç, `TN` seçimi kaldır, sağdan sola kutu çapraz seçim | Tamam | `SI`: iki nokta (tıklama veya X,Y, yakalamalı, önizlemeli) bir çizgi tanımlar; onu kesen öğeler mevcut seçime eklenir. Esc iptal eder. Ctrl+tık seçimden çıkarır; LibreCAD'in ayrı "seçimden çıkar" pencere/kesişen komutları yerine Ctrl kullanılır. `test_sketch_modify_ui` |
| Nesne yakalama: uç, orta, merkez, kesişim, dik, teğet, en yakın, çeyrek | F3 menüsü; LibreCAD komutları `SE` uç, `SM` orta, `SC` merkez, `SI` kesişim, `NP`/`SN` öğe üstü (en yakın), `SO`/`OS` serbest | Tamam | Komut o yakalama türünü açar/kapatır. Izgara (`SG`/`SNAPGRID`, `SG 5` adımı), uç/yaydan mesafe (`SD`, `SD 25`), elle orta oranı (`SMM 25` = %25) ve yalnız-bu (`SNAPEXCL`; seçilen tür dışındakileri kapatır) var. Fark: `SX` LibreCAD'de yalnız-bu, GOKWORKS'te seçimi kaldır; `EX` GOKWORKS'te Uzat. Izgara adımı, mesafe ve oran `DP` (çizim tercihleri) penceresinden de ayarlanır. Önceki sürümde `SI` kesişen seçimdi. `test_sketch_snap`, `test_sketch_librecad_commands` |
| Göreli sıfır (relative zero), kilit | `RZ X,Y` taşı, `RZL` kilitle/aç; tuvalde işaret | Tamam | Kilitsizken her noktayı izler; kilitliyken `@` girişleri sabit noktadan ölçülür. `test_sketch_modify_ui` |
| Eksen kısıtları (`rr` dik, `rn` yok) | Ortho (F8), Shift ile geçici, `RR`/`RN` | Tamam | Yalnız yatay (`RH`) / yalnız dikey (`RV`) kısıt: nokta güncel noktadan yatay/dikey hizaya oturur; `RN`/`RR` kaldırır. `test_sketch_extras`, `test_sketch_librecad_extras_ui`, `test_sketch_snap`, `test_sketch_selection`, `test_sketch_librecad_commands` |
| Bilgi: mesafe (`id`, `dist`), nokta–öğe mesafesi, açı (`ia`), alan (`aa`), toplam uzunluk | Bilgi › Mesafe, Nokta ile öğe arası mesafe (`II`, `IP`, `DEP`), Öğe uzunluğu, İki çizgi arası açı, Çokgen alanı | Tamam | Sonuç durum satırında; çizim değişmez. Seçim varken `LEN` seçili öğelerin toplam uzunluğunu verir, seçim yokken tıklanan öğeyi ölçer. 2.2.1.6'da `ii` nokta–öğe mesafesidir (önceki sürümde uzunluktu). Nokta–öğe: en kısa mesafe ve en yakın nokta, önizlemede kesikli bağlantı. Fare ve komut satırı aynı sonuç. `test_sketch_info` |
| Katmanlar (Layer list) | Katmanlar menüsü, `LA <katman>`, `KATMAN`, `LK`, `LAN`, `LAC`, `LAR`, `LAD` | Tamam | Sabit katmanlar: Kesim (`0`), Ölçü, Yazı, Nokta, Yardımcı çizgi, Tarama. Kullanıcı katmanı eklenir (`LAN ad;renk`, menüde *Yeni katman…*) ve güncel katman olur; yeni öğeler güncel katmana çizilir (`LAC ad`, menüde *Güncel katman*). `LAR eski;yeni;renk` adı/rengi değiştirir (öğeler ve geri al geçmişi izler); `LAD` boş katmanı siler (geri alma öğeleri geri getirirse katman da döner). Öğeler katman renginde, kendi renk/çizgi tipleriyle çizilir. Güncel katman gizlenince Kesim (`0`) güncel olur (2.2.1.6). Gizli katman (Kesim hariç) çizilmez, seçilmez, hedeflenmez, yakalanmaz; DXF'te kapalı yazılır. Kilitli katman (`LK`) görünür ve yakalanır, değiştirilemez; DXF'te kilitli. Düzenlenen öğe katmanını korur, böl/köşe parçaları ve kopyalar kaynağın katmanını alır. Nesting'e aktarımda ve Nesting DXF okuyucusunda bütün katmanlardaki geometri kesimdir (açıklamalar öğe türüyle ayrılır). | `test_sketch_blocks`, `test_sketch_attributes` |
| Bloklar (Block list: create, insert, edit, rename, remove; Explode) | Bloklar menüsü › Blok oluştur (`BC`), Blok ekle (`IB`), Blok düzenle (`BE`), Yeniden adlandır (`BR <ad>`), Kitaplıktan sil (`BLOKSİL`); Patlat (`XP`) | Tamam | Seçimden taban noktasıyla blok. Ekleme LibreCAD 2.2.1 seçenekleriyle: açı, ölçek, sütun, satır, sütun/satır aralığı (varsayılan 0°, 1, 1×1, 1 mm; komut satırında `angle`, `factor`, `columns`, `rows`, `columnspacing`, `rowspacing` veya Türkçe karşılıkları); dizi aralıkları çizimin X/Y eksenlerinde kalır, kopyalar kendi taban noktalarında döner (2.2.1.6 `RS_Insert::update`; 2.2.1'de dizi de dönüyordu). Her ek bloğa bağlıdır: `BE` seçili öğeler ve taban noktasıyla tanımı değiştirir, aynı bloğun bütün ekleri yeni tanımla yeniden çizilir (katmanları korunur, geri alınabilir, kilitli katmandaki ek reddedilir). `XP` seçili öğeleri ekten ayırır; tek tek düzenlenen veya kopyalanan ek öğeleri de ayrılır. Ekler kesime öğe olarak girer, DXF'te tanımlar BLOCKS bölümünde, ekler patlatılmış yazılır. | `test_sketch_blocks`, `test_sketch_attributes` |

## LibreCAD 2.2.1.6 komut adları

`cmd/rs_commands.cpp` (v2.2.1.6) içindeki kısa ve uzun adlar karşılaştırıldı; karşılığı olan her ad aynı
araca/yönteme gider (`test_sketch_librecad_commands` 80'den fazla adı tek tek denetler). Çizim, düzenleme,
ölçü, bilgi, seçim, yakalama ve kısıt adlarına ek olarak `mod…` uzun adları (`modmove`, `modtrim`,
`modfillet`…), `K`/`KILL` (komutları bitir, Seç'e dön), `ZA` (sığdır), `U`/`UN` geri al, `R`/`RD` yinele
(dairede ve köşede `R` yarıçaptır) çalışır.

Çakışmalar: `A`/`ARC` (GOKWORKS 3 noktalı yay, LibreCAD merkezli yay → `AR`), `EX` (GOKWORKS Uzat, LibreCAD
yalnız-bu yakalama; LibreCAD'de ayrı Uzat komutu yok), `LA <katman>` (argümanla katman göster/gizle,
yalnız `LA` LibreCAD açılı çizgi).

| LibreCAD aracı (komut) | Durum | Not |
| --- | --- | --- |
| Snake line (`sl`, `slx`, `sly`) | Tamam | Çizgi › İki nokta zinciri; `SLX`/`SLY` ilk kenarı X/Y eksenine kilitler, her kenarda eksen değişir, `SL` serbest başlar. Uzunluk yazılabilir. `test_sketch_extras`, `test_sketch_librecad_extras_ui` |
| Star (`st`, `star`) | Tamam | Çokgen › Yıldız: merkez, dış uç, iç köşe; ışın sayısı, simetrik, dış/iç köşe yuvarlatma (varsayılan dış R10, sığmayan köşe atlanır). `test_sketch_extras`, `test_sketch_librecad_extras_ui` |
| Line points (`lpoints`), cross (`cx`) | Tamam | Nokta › Çizgi üzerinde noktalar (sayı/adım, uçlar, sığdır); Nokta › Artı işareti (daire, yay, elips; uzat/yüzde/öğe kipi). Artı çizgileri **Yardımcı çizgi** katmanına yazılır, kesime girmez (LibreCAD'de güncel katman). `test_sketch_extras`, `test_sketch_librecad_extras_ui` |
| Slice/divide (`sll`, `slc`) | Tamam | LibreCAD'deki gibi iki ayrı yöntem: Böl › Çizgi veya yayı eşit dilimle (`SLL`: sayı veya sabit aralık, çentik boyu/açısı, göreli açı, yerleşim, kayma, uçlar) ve Daireyi eşit dilimle (`SLC`: başlangıç açısı; uç ve sabit aralık yok). "Böl" kutusuyla öğe de parçalanır. İşaretler yardımcı katmanda, kesime girmez. `test_sketch_extras`, `test_sketch_librecad_extras_ui` |
| Line join (`lj`, `linejoin`) | Tamam | Kırp › Çizgileri birleştir: aynı doğrudaki çizgiler tek çizgi olur; kesişen çizgilerde tıklanan taraf kalır (kesişim dışındaysa uzak uç), "parça ekle" kipinde boşluk yeni çizgiyle kapanır; paralel çizgide hata. Önceki sürümde `LJ` = `T2`. Çoklu çizgi nesnesi oluşmaz (GOKWORKS'te yok). `test_sketch_extras`, `test_sketch_librecad_extras_ui` |
| Duplicate (`dup`), break/divide (`bd`), gap (`gl`) | Tamam | Dönüştür › Çoğalt: DX/DY ötelemeyle kopya (seçim varsa hepsi). Böl › Kır: iki komşu kesişim arasındaki parça ayrılır (böl), silinir (`GL` boşluk) veya yalnız o kalır. `test_sketch_extras`, `test_sketch_librecad_extras_ui` |
| Parabola (`pl4`, `plfd`), point-to-line (`p2l`), ortho line (`oline`), explode text (`xt`) | Tamam | Eğri › 4 noktalı parabol (iki çözüm kalırsa 5. tıklama ekseni seçer), Odak ve doğrultman; tam ikinci derece B-spline olarak yazılır. Çizgi › Noktadan çizgiye (açı, uzunluk/kesişim, uç ötelemesi). `OLINE` göreli 90° kipini açar. Yazı › Harflere ayır. `test_sketch_extras`, `test_sketch_librecad_extras_ui` |
| Zoom window/previous/pan (`zw`, `zv`, `zp`), redraw (`rg`), drawing preferences (`dp`), snap grid/distance (`sg`, `sd`) | Tamam | `ZW` iki köşe, `ZP` iki nokta arası kaydırma, `ZV` önceki görünüm (tekerlek, sığdır, pencere geçmişi tutar), `RG` yeniden çiz; Esc etkin aracı bozmadan çıkar. `test_sketch_extras`, `test_sketch_librecad_extras_ui` |

## Davranış notları (2.2.1 kaynağı ve 2.2.1.6 farkları)

- **Kırp:**
  - Kesişim iki öğenin sonsuz desteğiyle hesaplanır
    (`getIntersection(onEntity=false)`). Bu yüzden Kırp gerektiğinde öğeyi
    sınıra kadar uzatır.
  - Çizgide tıklanan parça kalır. Tam uçtaki kesişim yok sayılır.
  - Yayda tıklamaya açısal olarak yakın uç kesişime taşınır.
  - Çoklu kesişimli yay için kaynakta tanımlı bir seçim yok. GOKWORKS
    tıklama açısına en yakın kesişimi kullanır.
- **Daire:**
  - İki kesişimle, tıklananı içeren yaya dönüşür.
  - LibreCAD tek kesişimde (teğet) tam yay üretir; GOKWORKS bunu açık bir
    hata ile reddeder.
- **Uzat:** LibreCAD'de ayrı araç değildir. GOKWORKS'te yalnız uzatan
  "Sınıra kadar uzat" eklendi.
- **Kopya sayısı:** k. kopya dönüşümü k kez uygular. "Orijinali koru"
  kapalıyken ilk kopya orijinalin yerini alır; kontur sırası ve ortak uçlar
  korunur.
- **Sayı girişi:**
  - Virgül ondalık ayırıcı olarak kalır.
  - Döndür ve Ölçekle adımlarında virgüllü giriş koordinat sayılır
    (`10,0`). Ondalık açı veya çarpan için `A 22,5` / `F 1,5` yazılır, tıpkı
    dairede `R 8,5` gibi.
