# SolidWorks API sözleşmeleri ve doğrulama kaydı

## 30 Kasım 2026 pazar ve standart incelemesi

| Ürün veya depo | İncelenen davranış ve GOKWORKS karşılığı |
|---|---|
| SOLIDWORKS 2025 ve 2026 | Pafta izdüşümü, ana görünüş ve bağlı izdüşümler üzerinden tanımlanıyor. DXF dışa aktarımında pafta ölçeği ve 1:1 geometri seçenekleri var. GOKWORKS, pafta ölçeğinde mm cinsinden teknik resim DXF’i yayımlıyor. [İzdüşüm](https://help.solidworks.com/2025/english/SolidWorks/sldworks/c_first_angle_and_third_angle_projection.htm?format=P&value=) · [Çizim oluşturma](https://help.solidworks.com/2026/english/swtutorialonline/t_Creating_Drawing_from_Dimensioned_Part.htm?id=8.1.5) · [DXF/DWG ayarları](https://help.solidworks.com/2025/english/SolidWorks/sldworks/HIDD_EXPORT_OPTION_DXF.htm?id=4.26.4.5) |
| Autodesk Inventor 2026 | Pafta ve model boyutuna göre başlangıç ölçeği seçiliyor. Bağlı görünüşler ana görünüşü izliyor. Görünüşe uygun model ölçüsü paftada bir kez kullanılıyor. GOKWORKS, geometrik çap eklemeden önce aynı deliğe bağlı mevcut ölçüyü arıyor. [Görünüş stilleri](https://help.autodesk.com/cloudhelp/2026/ENU/Inventor-Help/files/GUID-D0BD2CE8-0FC8-47FC-9C6B-77E453092C0B.htm) · [Model ölçüleri](https://help.autodesk.com/cloudhelp/2026/ENU/Inventor-Help/files/GUID-C1DBAFF2-52C6-4E86-9E44-F124BF7AAC41.htm) · [Şablonlar](https://help.autodesk.com/cloudhelp/2026/ENU/Inventor-Help/files/GUID-6450DA22-2432-4C40-B9D0-16EB44B340A5.htm) |
| FreeCAD TechDraw, LGPL-2.1-or-later | İzdüşüm grubu ana görünüşe bağlanıyor, paftanın izdüşüm ayarını devralabiliyor ve görünüş aralıklarını ayrı tutuyor. Ölçü değeri hesaplanırken pafta ölçeği geri alınıyor. [İzdüşüm grubu](https://github.com/FreeCAD/FreeCAD/blob/e8ae83ac2f36d568d1335ba9a9ffada961142a2f/src/Mod/TechDraw/App/DrawProjGroup.cpp) · [Ölçü kaynağı](https://github.com/FreeCAD/FreeCAD/blob/main/src/Mod/TechDraw/App/DrawViewDimension.cpp) |
| xCAD, MIT | `SwSheet` pafta türünü, ölçülerini ve ölçeğini ayrı okuyor. GOKWORKS de geçerli pafta boyutunu API sonucu üzerinden tekrar ölçüyor. [SwSheet](https://github.com/xarial/xcad/blob/f9feb293f74576a6a5dbb3ffcca99502e0a257ed/src/SolidWorks/Documents/SwSheet.cs) · [Lisans](https://github.com/xarial/xcad/blob/f9feb293f74576a6a5dbb3ffcca99502e0a257ed/docs/_legal/license.md) |
| STEP2PDF ve Draftwright | STEP2PDF A4 yatay şablonunda izdüşüm grubuna ve antete yer ayırıyor. Draftwright ölçek, pafta ve kullanıcı tarafından eklenen mühendislik bilgilerinin ayrı temsilini gösteriyor. STEP2PDF ağacında açık bir lisans dosyası bulunamadı. Draftwright AGPL-3.0 veya ayrı ticari lisansla sunuluyor. [STEP2PDF kaynak dosyası](https://github.com/maowiz/step2pdf/blob/f9f3d06b341b0e305e2a6f8016b63819a97cdf18/src/drawing.py) · [Draftwright veri modeli](https://github.com/pzfreo/draftwright/blob/cddb6f0417a16468782421e6a880c4b1e3865b18/docs/model.md) · [Draftwright lisansı](https://github.com/pzfreo/draftwright/blob/main/LICENSE) |

Depolardan davranış ve API kullanımı incelendi. Ürün kodu, çizim şablonu veya
örnek varlık aktarılmadı. Ticari ürünlerin resmî yardım sayfalarındaki kullanıcı
ve API davranışları esas alındı.

| Standart | Uygulanan ve denetlenen davranış |
|---|---|
| ISO 128-1:2020 ve ISO 128-2/-3:2022 | Ana görünüş, izdüşüm, uygun geometride kesit ve detay. Varsayılan çizgi türü ve kalınlıkları SolidWorks belge şablonundan gelir. Özel çizgi eşleşmeleri ayrıca incelenir. [128-1](https://www.iso.org/standard/65296.html) · [128-2](https://www.iso.org/standard/83355.html) · [128-3](https://www.iso.org/standard/83356.html) |
| ISO 129-1:2018 ve Amd 1:2020 | Model ölçülerinin kimliği ve nominal değeri kayıttan sonra doğrulanır. Aynı deliğe ikinci çap eklenmez. Geometrik referans ölçüsünden tolerans çıkarılmaz. [129-1](https://www.iso.org/standard/64007.html) · [Amd 1](https://www.iso.org/standard/75971.html) |
| ISO 5455:1979 | Otomatik seçim tavsiye edilen oranların bir alt kümesini kullanır. Manuel oranlar ve kullanıcı ölçek listeleri kullanılabilir. Paftadan farklı ölçekli izometri etiketlenir ve yeniden açıldığında ölçeği okunur. [ISO kataloğu](https://www.iso.org/standard/11500.html) · [SIST önizlemesi](https://cdn.standards.iteh.ai/samples/17994/e98a395b99e6409da2f99173fe268cc8/SIST-EN-ISO-5455-1998.pdf) |
| ISO 5456-2:1996 | Birinci ve üçüncü açı seçimi, paftadaki ayar, izdüşümün ana görünüşle ilişkisi ve yerleştiği taraf doğrulanır. Kurulumun standart biçimi otomatik uygulandığında yöntem sembolü resmin pafta eskizine eklenir. Firma biçimindeki sembol firma şablonuna bağlıdır. [5456-2](https://www.iso.org/standard/11502.html) · [Önizleme, şekil 4 ve 7](https://cdn.standards.iteh.ai/samples/11502/b576be294da54eaab2b3b3fa748b8d1d/ISO-5456-2-1996.pdf) |
| ISO 5457:1999 ve Amd 1:2010 | A serisinin pafta boyutu ve yatay A4 seçeneği uygulanır. PDF fiziksel sayfa boyutu yeniden açılan paftayla ölçülür. Firma paftasının antet ve kenar çizgileri görsel olarak incelenir. [5457](https://www.iso.org/standard/29017.html) · [Amd 1](https://www.iso.org/standard/46218.html) · [DIN açıklaması](https://www.dinmedia.de/en/standard/din-en-iso-5457/278410251) |
| ISO 7200:2004 ve ISO 1101:2017 | Antet alanları şablondan ve modelin kayıtlı özelliklerinden gelir. Revizyon, malzeme ve hazırlayan eksikse rapora yazılır. Geometriye bakarak geometrik tolerans, datum ya da yüzey gereksinimi atanmaz. [7200](https://www.iso.org/standard/35446.html) · [1101](https://www.iso.org/standard/66777.html) |

ISO kataloğu, erişilebilen önizlemeler ve yayıncıların kapsam açıklamaları
incelendi. Tam normatif metni erişilemeyen hükümler ile kullanıcı şablonlarına
bağlı bütünleşik uygunluk, yapısal doğrulamanın kapsamı dışındadır.

DXF doğrulaması için `GetPolylines7` çıkış dizisinin XY noktaları
`GetXform` ile pafta koordinatlarına taşınır. Dışa aktarılan çizgi, yay ve
eğri sınırları bu ölçülerle karşılaştırılır. PDF sayfaları QtPdf ile açılır
ve native görünüş alanlarında çizim izi aranır. Antette dosya adına bağlı
notlar, yayımlanacak SLDDRW adıyla çözümlenir. Hazır antetteki metin alanı
`INote.GetExtent` ile ölçülür. Görünmez belgede bu çağrı kullanılamadığında
görüntü verisinin genişliği veya muhafazakâr tahmini kullanılır.
[Görünüş çizgileri](https://help.solidworks.com/2023/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~GetPolylines7.html) ·
[Pafta dönüşümü](https://help.solidworks.com/2022/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~GetXform.html) ·
[Antet notu bağlantısı](https://help.solidworks.com/2025/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.INote~PropertyLinkedText.html) ·
[Antet notunun pafta sınırı](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.INote~GetExtent.html)

15 Kasım 2026. Uygulama yalnız kurulu SolidWorks COM API’sini kullanır.
Enum değerleri çalışan kurulumun swconst tür kitaplığından okunur.
Drawing ve ModelDoc2 dual arayüzleri açıkça ayrılır; ITableAnnotation
kimliği de çalışan uygulamanın tür kitaplığından çözülür.

## Araştırmanın doğrulama sınırı

2026 web yardımının bazı metot bağlantıları bu ortamda yalnız Web Help
kabuğu döndürdü. Böyle durumlarda aşağıdaki erişilebilen resmi sürüm
sayfasından imza / argüman / owner kontrol edildi. Bu, kurulu 2026
üzerinde gerçek çalışma testi yerine geçmez. Uygulama gerçek revision
bilgisini rapora yazar; bulunmayan enum / metot sessizce tahmin edilmez.

## Oturum, kaynak ve geometri

| İşlem | Sözleşme ve kullanım |
|---|---|
| GetActiveObject | Mevcut oturum; otomatik Dispatch / yeni oturum başlatma yok |
| OpenDoc6 | SLDPRT, SLDASM ve yeniden açılan SLDDRW; silent / read-only, Int32 byref error / warning |
| ActivateDoc3 | Doğru belge kimliği ve aktivasyon hata kodu geri okunur; yalnız rebuild uyarısı hata sayılmaz |
| IModelDoc2.GetUpdateStamp | Bellek / geometri değişim sayacı; konfigürasyon değişiminde de artabilir |
| IConfiguration.GetRootComponent3 / IComponent2.GetChildren | Montaj örnek hiyerarşisi ve referenced configuration korunur |
| IPartDoc.GetPartBox / IAssemblyDoc.GetBox | Başlangıç kutusu; son çizim boyutu olarak kabul edilmez |
| GetBodies2 / GetFaces / GetSurface | Gerçek katı, planar ve silindirik yüzey verisi |
| CustomPropertyManager.Get6 | Parameterized PROPERTYGET ile manager; ham / çözümlenmiş değer ve durum |

[GetUpdateStamp — resmi 2025 açıklaması](https://help.solidworks.com/2025/english/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.IModelDoc2~GetUpdateStamp.html) ·
[GetBodies2 — 2026](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IPartDoc~GetBodies2.html) ·
[Assembly GetBox — 2026](https://help.solidworks.com/2026/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IAssemblyDoc~GetBox.html).

## Drawing / View

| API | Doğrulanan uygulama ayrıntısı |
|---|---|
| NewDocument | DRWDOT; user-defined sayfa boyutu metre cinsinden |
| SetupSheet6 | 17 argüman; son altı zone bilgisi zorunlu; FirstAngle bool; genişlik / yükseklik metre. 2025 SP5: `*.drt` (biçimsiz şablon) verilirse False; `swDwgTemplateCustom` + gerçek `.slddrt` yolu True |
| NewSheet4 | 16 argüman; SetupSheet6’daki RemoveModifiedNotes argümanı burada yok |
| GetProperties2 | Pafta genişlik / yükseklik indeksleri 5 / 6; ölçek 2 / 3; izdüşüm 4 |
| SetScale | Sayfa oranı; annotation position ölçeklenebilir, metin yüksekliği küçültülmez |
| IView.ScaleRatio / UseParentScale | SolidWorks 2025 SP5'te pafta ölçeği değiştikten sonra detay etiketinde eski oran kalabilir. Detayın bağımsız mutlak oranı yeniden uygulanır ve görünüş tekrar oluşturulur. [Ölçek oranı](https://help.solidworks.com/2024/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~ScaleRatio.html) |
| CreateDrawViewFromModelView3 | Kaynak dosya, standart model yönü, üç metre koordinatı |
| CreateUnfoldedViewAt3 | Seçili parent görünüş; dört argüman; bağımsız kopya görünüş kullanılmaz |
| IView.GetOutline | Gerçek sheet-space sınırlar; metre → mm dönüşümü |
| IView.Position | İki double içeren SAFEARRAY (X, Y); anotasyonların üç koordinatlı konumuyla karıştırılmaz |
| IView.ReferencedDocument / ReferencedConfiguration | Yalnız kayıtlı dosya adı değil, çözülmüş model belgesi de doğrulanır |
| CreateFlatPatternViewFromModelView3 | Yedi argüman; HideBendLines ters anlamı gözetilir; sonuç View nesnesi. 2025 SP5: ANA konfigürasyon verilir, mevcut `<ana>SM-<yerel>` konfigürasyonuna çözülür; açınım konfigürasyonunun adı bükülü görünüş verir. Tek gövdede `GetBodiesCount` 0, `Bodies` boş. Çok gövdede (gövde seçili) her çağrı bellekte geçici konfigürasyon açar; görünüş `ReferencedConfiguration` ile kayıtlı gövde konfigürasyonuna taşınır, geçici olan `DeleteConfiguration2` ile silinir |

[SetupSheet6 — resmi 2018 imzası](https://help.solidworks.com/2018/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~SetupSheet6.html) ·
[NewSheet4 — resmi 2016 imzası](https://help.solidworks.com/2016/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~NewSheet4.html) ·
[CreateUnfoldedViewAt3 — resmi 2026 örneği](https://help.solidworks.com/2026/english/api/sldworksapi/create_unfolded_view_example_vb.htm) ·
[View Position — resmi iki koordinat sözleşmesi](https://help.solidworks.com/2023/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~Position.html) ·
[Flat-pattern view — resmi 2018 imzası](https://help.solidworks.com/2018/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~CreateFlatPatternViewFromModelView3.html).

## Ölçüler ve anotasyonlar

| API | Kullanım |
|---|---|
| IModelDoc2.SetUnits | Beş argüman; mm / decimal; kaynak yerine yeni çizime uygulanır |
| InsertModelAnnotations3 | Altı argüman; DuplicateDims=True resmi belgede tekrar eleme anlamındadır |
| AutoDimension | Seçili drawing view; beş argüman; swAutodimStatusSuccess karşılaştırılır |
| GetFirstDisplayDimension5 / GetNext5 | Gerçek ölçü zinciri, döngü / sayı kontrolü |
| GetDimension2 / GetSystemValue3 | Model ölçüsü kimliği, doğru konfigürasyon ve SI nominal değer |
| IAnnotation.GetDisplayData | Döndürülmüş ölçü metni geometrisi; tahmin kullanılırsa raporlanır |
| IAnnotation.IsDangling | Geometri bağlantısı kontrolü |
| IModelDocExtension.AlignDimensions | Seçili native ölçüler; AutoArrange türü ve metre aralığı |
| IAnnotation.SetPosition2 | Metin konumu taşınır; model ölçüsü değeri / toleransı yazılmaz |
| IView.AutoInsertCenterMarks2 | On argüman; drawing view etkinleştirilir; DrawingDoc metodu değildir. 2025 SP5: belge seçeneği işaretleri görünüşle ekler, tekrar çağrı ikiler; `GetCenterMarkCount2` 0 döner, anotasyonlar (`swCenterMarkSym`) sayılır |

[SetUnits — resmi 2022 imzası](https://help.solidworks.com/2022/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDoc2~SetUnits.html) ·
[InsertModelAnnotations3 — resmi imza / DuplicateDims açıklaması](https://help.solidworks.com/2016/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~InsertModelAnnotations3.html) ·
[AutoDimension — 2024](https://help.solidworks.com/2024/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~AutoDimension.html) ·
[AlignDimensions](https://help.solidworks.com/2016/english/api/sldworksapi/solidworks.interop.sldworks~solidworks.interop.sldworks.imodeldocextension~aligndimensions.html) ·
[IsDangling](https://help.solidworks.com/2016/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IAnnotation~IsDangling.html) ·
[AutoInsertCenterMarks2 — 2025](https://help.solidworks.com/2025/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~AutoInsertCenterMarks2.html) ·
[Merkez işareti enum’u — 2026](https://help.solidworks.com/2026/english/api/swconst/SolidWorks.Interop.swconst~SolidWorks.Interop.swconst.swAutoInsertCenterMarkTypes_e.html).

## BOM, balon ve kayıt

| API | Kullanım / önemli önkoşul |
|---|---|
| IView.InsertBomTable4 | On argüman; IView arayüzünde çağrılır; native tablo oluşturulur |
| IBomFeature.SetConfigurations | Üst seviye BOM’da yalnız istenen konfigürasyon görünür yapılır |
| GetComponentsCount2 / GetComponents2 | Top-level için config adı; parts / indented için boş config |
| ITableAnnotation.GetColumnType3 | Dört argüman; PROPERTY data ve status byref; Qty sütunu metadata ile seçilir |
| ITableAnnotation.DisplayedText2 | Üç indeks argümanlı PROPERTYGET; görünen adet instance sayısıyla karşılaştırılır |
| IView.SetKeepLinkedToBOM | Balonlardan önce native BOM feature adıyla link kurulur |
| CreateAutoBalloonOptions / AutoBalloon5 | Önce görünüş seçilir; sonuç native note dizisidir |
| IModelDocExtension.SaveAs | Altı argüman; native boolean sonuç ve byref hata / uyarı doğrulanır |
| IExportPdfData.SetSheets | Tüm paftalar açıkça seçilir; PDF görüntüleyicisi worker’dan açılmaz. 2025 SP5: `ExportAllSheets` her argümanla False; `ExportSpecifiedSheets` + pafta adları (VT_ARRAY\|VT_BSTR) True |

[InsertBomTable4 — resmi 2023 imzası](https://help.solidworks.com/2023/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~InsertBomTable4.html) ·
[SetConfigurations](https://help.solidworks.com/2021/english/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.IBomFeature~SetConfigurations.html) ·
[GetComponentsCount2](https://help.solidworks.com/2011/english/api/sldworksapi/solidworks.interop.sldworks~solidworks.interop.sldworks.ibomtableannotation~getcomponentscount2.html) ·
[GetColumnType3](https://help.solidworks.com/2022/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ITableAnnotation~GetColumnType3.html) ·
[DisplayedText2](https://help.solidworks.com/2023/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ITableAnnotation~DisplayedText2.html) ·
[Sütun durum enum’u — 2026](https://help.solidworks.com/2026/english/api/swconst/SolidWorks.Interop.swconst~SolidWorks.Interop.swconst.swColumnTypeStatus_e.html) ·
[SetKeepLinkedToBOM](https://help.solidworks.com/2020/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~SetKeepLinkedToBOM.html) ·
[AutoBalloon seçenekleri — 2026](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IAutoBalloonOptions.html) ·
[SaveAs — 2026](https://help.solidworks.com/2026/English/api/sldworksapi/SOLIDWORKS.Interop.sldworks~SOLIDWORKS.Interop.sldworks.IModelDocExtension~SaveAs.html).

IGetBodies / IGetComponents2 gibi in-process unmanaged C++ yöntemleri
kullanılmaz. Aynı isimli eski veya farklı owner’daki overload’lar
çağrılmamıştır. Firma şablonu ve kurulu SolidWorks sürümüyle canlı test
gereksinimi KNOWN_LIMITATIONS belgesinde açıkça belirtilmiştir.

## 16 Kasım — gövde bazlı sac paftaları

| API | Doğrulanan sözleşme |
|---|---|
| GetPersistReference3 | Gövde ve unsur için kalıcı kimlik; görünen ad üretim kimliği değildir |
| IFlatPatternFeatureData.FixedFace2 / AccessSelections / ReleaseSelectionAccess | Sabit yüzün GetBody ilişkisi; tanım erişiminin geçici rollback kapsamı mutlaka kapatılır |
| IFeature.IsSuppressed2 | İki argüman; swSpecifyConfiguration ve BSTR SAFEARRAY; her adayın gerçek durumu okunur |
| IBodyFolder.GetBodies / IBody2.GetBodyBox | Cut List üyeliği ve gövde dış ölçüleri; kalınlık kutudan tahmin edilmez |
| IView.Bodies / GetBodiesCount | IDispatch SAFEARRAY ile tek hedef gövde; kapsam kayıt sonrası tekrar okunur |
| IModelDoc2.InsertNote / INote.GetName / GetText | Gerçek, düzenlenebilir pafta başlığı ve kalınlık / malzeme metni |
| IAnnotation.Select3 / IDrawingDoc.AttachAnnotation | Seçilen başlık swAttachAnnotationOption_Sheet ile paftaya bağlanır |
| ITextFormat.CharHeight / SetTextFormat | Metre cinsinden 3 mm yazı; gerçek display-data sınırları kontrol edilir |
| IView.GetNotes | Kayıtlı paftanın kendi başlıkları gerçek sheet-view üzerinden okunur |

[FixedFace2](https://help.solidworks.com/2016/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFlatPatternFeatureData~FixedFace2.html) ·
[Resmi sabit yüz / AccessSelections örneği](https://help.solidworks.com/2021/English/api/sldworksapi/Get_Fixed_Face_of_Flat-Pattern_Feature_Example_VB.htm) ·
[IsSuppressed2](https://help.solidworks.com/2016/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFeature~IsSuppressed2.html) ·
[Bodies](https://help.solidworks.com/2023/English/api/sldworksapi/SolidWorks.interop.sldworks~SolidWorks.interop.sldworks.IView~Bodies.html) ·
[Resmi tek gövde gösterme örneği](https://help.solidworks.com/2019/english/api/sldworksapi/Set_Body_for_View_Example_VB.htm) ·
[InsertNote](https://help.solidworks.com/2024/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDoc2~InsertNote.html) ·
[AttachAnnotation](https://help.solidworks.com/2016/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~AttachAnnotation.html) ·
[CharHeight](https://help.solidworks.com/2015/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ITextFormat~CharHeight.html) ·
[GetNotes](https://help.solidworks.com/2017/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~GetNotes.html).

ActivateView bir paftayı etkinleştirmek için kullanılmaz; bu durumda false
döndürebildiği resmi açıklamada belirtilir. Başlık için ActivateSheet ve
açık annotation attachment kullanılmıştır. Bu ek API araştırması canlı
SolidWorks testi değildir.

## Ölçü çizgileri, balonlar ve standart pafta sınırları (1 Aralık 2026)

İzdüşüm sembolü için SolidWorks'ün özel sembol kitabını değiştirme örneği
incelendi; kurulum dosyası değiştirilmedi ve örneğin kodu kopyalanmadı.
ISO önizlemesindeki birinci/üçüncü açı yönleri esas alınarak iki çember ve
altı çizgi yeni resmin pafta eskizinde oluşturulur. `ModelToSketchTransform`
pafta ölçeğini geri alır; 1:2 paftada sembol yarı boyutta üretilmez.
Çizgilerin `Color`, `Style` ve `Width` property'leriyle siyah sürekli
kontur ve ince eksen çizgisi kullanılır. Geometri ve biçim kayıt sonrası
yeniden okunur. Şablon dosyasına veya sistem `gtol.sym` kitabına yazılmaz.

[SolidWorks sembol örneği](https://help.solidworks.com/2023/english/swconnected/swdotworks/c_creating_custom_symbols_overview.htm) ·
[Çizgi rengi](https://help.solidworks.com/2024/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISketchSegment~Color.html) ·
[Çizgi biçimi](https://help.solidworks.com/2019/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISketchSegment~Style.html) ·
[Çizgi kalınlığı](https://help.solidworks.com/2024/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISketchSegment~Width.html).

| API | Kullanılan sözleşme ve canlı gözlem |
|---|---|
| IDisplayData.GetLineAtIndex3 | 2025 SP5'te ölçü başına 10 double: dört çizgi özelliği ve iki XYZ noktası. `GetLeaderCount=0` olsa da native ölçü/uzatma çizgileri buradan okunur. Eksik dizi doğrulanmış geometri sayılmaz. |
| INote.GetBalloonInfo | Yedi double: merkez XYZ, çevre noktası XYZ ve yarıçap. Balonun metni ile dairenin tamamı yerleşimde kullanılır. |
| INote.IsBendLineNote | Native büküm notunu tanıtan bool property. Kendi açınımının üzerindeki not için genel görünüş çakışması üretilmez; metin/çizgi çakışması ve kopmuş referans denetimi sürer. |
| ISheet.GetTemplateSketch / ISketch.GetSketchSegments | Sayfa biçiminin native doğru parçalarıyla iç çerçeve ve sağ alt antet sınırı bulunur. Kayıt sonrası aynı sınırlar tekrar okunur. |
| ISheet.GetZoneSizeDistribution / SetZoneSizeDistribution | İki BYREF int satır/sütun ve int dağılım tipi. 50 mm merkez dağılımı, sabit 4×4 ile değiştirilmez. |
| ISheet.GetZoneSizeRegion / SetZoneSizeRegion / GetZoneMargin / SetZoneMargin | Bölge kapsamı ve dört kenar payı ek paftaya taşınır. Bölge API'leri 2022'den itibaren kullanılabilir. |

[Çizgi verisi dizisi (önceki GetLineAtIndex2)](https://help.solidworks.com/2024/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDisplayData~GetLineAtIndex2.html) ·
[Güncel IDisplayData üyeleri](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDisplayData_members.html) ·
[Balon geometrisi](https://help.solidworks.com/2021/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.INote~GetBalloonInfo.html) ·
[Büküm notu property](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.INote~IsBendLineNote.html) ·
[Pafta üyeleri ve GetTemplateSketch](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISheet_members.html) ·
[Bölge dağılımı okuma](https://help.solidworks.com/2024/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISheet~GetZoneSizeDistribution.html) ·
[Bölge dağılımı yazma](https://help.solidworks.com/2022/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISheet~SetZoneSizeDistribution.html) ·
[Bölge kenar payı yazma](https://help.solidworks.com/2022/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISheet~SetZoneMargin.html).

## Delik bilgisi, kesit ve detay

| İşlem | Sözleşme |
|---|---|
| IWizardHoleFeatureData2 | Unsurun `GetDefinition` sonucu çalışan SolidWorks tür kitaplığıyla ilgili arayüze çevrilir. `Type`, yalnız o tipe ait çap, derinlik, karşı havşa, havşa ve diş alanlarını belirler. API uzunlukları metre, açıları radyandır. |
| ICurve.CircleParams / IFace2.FaceInSurfaceSense | Yedi double çember merkezi, eksen, yarıçap. Yüzeyin yönü, iki dairesel sınır ve ölçülmüş silindir alanı birlikte kullanılır. |
| InsertModelAnnotations3 | `swInsertholeCallout` bit maskesi seçili görünüşe uygulanır. Dönen IAnnotation dizisindeki `IsHoleCallout` ve `GetAttachedEntities3` gerçek çemberle karşılaştırılır. |
| IView.InsertHoleTable3 / InsertHoleTable2 | Sırasıyla dokuz ve altı argüman. Görünüş köşesi seçim işareti 1, delik kenarları işaret 2. Tablo başında gerçek XYZ köşesi kullanılır. Kurulumun standart harfli şablonu veya firmanın SLDHOLTBT dosyası seçilir. Her seçili delik için benzersiz etiket yeniden okunur. |
| IModelDoc2.InsertNote / AddDiameterDimension2 | Üretilen çizimde seçilen dairesel kenara bağlanır. Grup notunun lideri ve çap ölçüsü kayıt sonrasında yeniden okunur. |
| IDrawingDoc.CreateSectionViewAt5 | Seçilen kesit çizgisiyle sessiz çalışır. Doküman arayüzünde yedi argüman. Ham COM için out bileşen sayısı alan `ICreateSectionViewAt5` kullanılmaz. `SetLabel2` sıfır döndürmeli. |
| IDrawingDoc.CreateDetailViewAt4 | Seçilen görünüş çemberiyle 12 argüman. Pay ve payda ayrı double. `GetDetail`, `GetLabel` ve `ScaleRatio` ile yeniden okunur. |
| IView.ModelToViewTransform / ISketch.ModelToSketchTransform | Model noktası paftaya, pafta noktası görünüş eskizine dönüştürülür. Eskiz metotları yalnız yeni teknik resim belgesinde çağrılır. |
| IDrSection.GetTextInfo / IDetailCircle.GetLabelPosition | Kesit iki XYZ kaydı döndürür. Detayda iki BYREF double çıkışı doğrulanır. `CharHeight` okunursa metin genişliği tahmini açıkça raporlanır. |
| IAnnotation.GetLeaderPointsAtIndex | Sıfır tabanlı indeks. İki veya üç XYZ noktasından lider parçaları kurulur. |

[Hole Wizard tipleri ve geçerli alanlar](https://help.solidworks.com/2025/English/api/sldworksapi/Table_of_Wizard_Hole_Types_and_Valid_Properties.htm) ·
[Wizard tanımı](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IWizardHoleFeatureData2_members.html) ·
[Çember parametreleri](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICurve~CircleParams.html) ·
[Yüz yönü](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFace2~FaceInSurfaceSense.html) ·
[Görünür varlıklar](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~GetVisibleEntities2.html) ·
[Çıkartılan pahlarda ölçülen mesafe](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IChamferFeatureData2~GetEdgeChamferDistance.html).

[Delik bilgisi içe aktarma türleri](https://help.solidworks.com/2025/English/api/swconst/SolidWorks.Interop.swconst~SolidWorks.Interop.swconst.swInsertAnnotation_e.html) ·
[IsHoleCallout](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDisplayDimension~IsHoleCallout.html) ·
[Bağlı varlıklar](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IAnnotation~GetAttachedEntities3.html) ·
[Delik tablosu ve seçim işaretleri](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~InsertHoleTable3.html) ·
[Önceki delik tablosu imzası](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~InsertHoleTable2.html) ·
[Delik etiketi](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IHoleTable~HoleTag.html) ·
[Tablo ankrajı](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ITableAnnotation~AnchorType.html) ·
[Köşe/kenar seçimi](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IEntity~Select4.html) ·
[Bağlı not](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDoc2~InsertNote.html) ·
[Çap ölçüsü](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IModelDoc2~AddDiameterDimension2.html).

`AddHoleCallout2` kullanıcıdan sisteme ait delik bilgisi penceresinde **Tamam** ister.
Otomatik akışta bunun yerine model anotasyonu içe aktarma, doğrulanmış delik tablosu ve
model parametrelerinden not kullanılır. [AddHoleCallout2 uyarısı](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~AddHoleCallout2.html).

[Kesit örneği](https://help.solidworks.com/2025/English/api/sldworksapi/Create_Section_View_and_Get_Some_Data_Example_CSharp.htm) ·
[CreateSectionViewAt5](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~CreateSectionViewAt5.html) ·
[ICreateSectionViewAt5](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~ICreateSectionViewAt5.html) ·
[Kesit etiketi](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrSection~SetLabel2.html) ·
[Detay örneği](https://help.solidworks.com/2025/English/api/sldworksapi/Create_Detail_Circle_and_Detail_View_Example_VB.htm) ·
[CreateDetailViewAt4](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~CreateDetailViewAt4.html).

[Çizim görünüşü dönüşümü](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IView~ModelToViewTransform.html) ·
[Eskiz dönüşümü](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISketch~ModelToSketchTransform.html) ·
[Kesit etiketi konumu](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrSection~GetTextInfo.html) ·
[Detay etiketi konumu](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDetailCircle~GetLabelPosition.html) ·
[Lider noktaları](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IAnnotation~GetLeaderPointsAtIndex.html).

Kayıtlı açınım akışı `IFlatPatternFeatureData.FixedFace2` ve `IFace2.Normal` ile
görünüş yönünü seçip `CreateDrawViewFromModelView3` çıktısını mevcut açınım
konfigürasyonuna bağlar. Daha önce canlı testte gözlenen
`CreateFlatPatternViewFromModelView3` çağrısı bellekte yeni kaynak konfigürasyonu
açabildiği için bu akışta kaldırıldı.
[Sabit açınım yüzü](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IFlatPatternFeatureData~FixedFace2.html) ·
[Standart model görünüşü](https://help.solidworks.com/2025/English/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IDrawingDoc~CreateDrawViewFromModelView3.html).
