# SOLIDWORKS 2022–2026 API uyumluluğu

GOKWORKS açık SOLIDWORKS oturumunu kullanır. Ortak bağlantı, gerçek PID ve
`RevisionNumber` üzerinden seçim yapar. Sabitler çalışan sürümün `swconst.tlb`
dosyasından alınır; başka kurulu yılın kütüphanesi yerine kullanılmaz. Mil, Mil
Teknik Resim ve Pack and Go, seçilen PID'nin kurulumundaki interop DLL'leriyle
derlenir. PDF yardımcı sürecine de seçilen PID aktarılır.

| SOLIDWORKS | COM ana sürümü | Tekrarlanabilir kontrol referansı | Canlı CAD |
| --- | --- | --- | --- |
| 2022 | 30 | 30.0.0 | Bu bilgisayarda kurulu değil |
| 2023 | 31 | 31.0.1 | Bu bilgisayarda kurulu değil |
| 2024 | 32 | 32.0.1 | Bu bilgisayarda kurulu değil |
| 2025 | 33 | 33.0.0 | Yerel 2025 SP5 kabul kontrolü |
| 2026 | 34 | 34.0.0 | Bu bilgisayarda kurulu değil |

Windows üzerinde:

```powershell
python tools/solidworks_compatibility/verify.py "$env:TEMP/gokworks-sw-api"
```

`references.json`, Visiativ tarafından NuGet üzerinde dağıtılan SOLIDWORKS
interop referanslarını ve SHA256 değerlerini sabitler. Bu paketler üreticinin
resmî indirme servisi değildir. Derleyici girdisi olarak seçilen `lib/net20`
DLL'lerinin de SHA256 değerleri doğrulanır. DLL'ler yalnız verilen geçici dizine
alınır; ürüne eklenmez, kurulmaz, COM kaydı yapılmaz. Çalışma anında kullanıcının
kendi SOLIDWORKS kurulumu esas alınır.

Kontrol her yıl için ayrı Windows PowerShell 5.1 sürecinde API metaverisini okur
ve üç üretim C# kaynağını C# 5 / uyarılar hata olacak şekilde derler. Python
kaynaklarının sabit metinleri/özellikleri ve C# üye adları üzerinden muhafazakâr
bir envanter çıkarır. Güncel envanterde 536 üye adı, 187 enum değeri ve 6 açık
arayüz kimliği vardır. `report.json`, dosyaları, eşleşen arayüzleri, sabitleri,
kimlikleri, assembly sürümlerini ve 15 derleme sonucunu içerir. CI'ın tam Windows
doğrulamasında bu komut birinci parçada çalışır.

Bu tarama Python COM tür çıkarımı yapmaz; aynı adlı başka arayüzler olabilir.
Çağıran kod üzerinden ayrıca incelenen belirsizlikler:

| Üyeler | Uygulamadaki nesne / davranış |
| --- | --- |
| AccessSelections, ReleaseSelectionAccess, BendRadius, GetCustomBendAllowance | SheetMetal, BaseFlange ve ilgili büküm tanımları; yeni ConvertSolid ayrı özellik denetiminde |
| CustomPropertyManager | IFeature / IModelDocExtension; yeni IComponent2 özelliği kullanılmaz |
| GetConfigurationNames, GetType | ModelDoc2 ve mevcut gövde/ölçü/annotation arayüzleri; yeni Component2 üyeleri kullanılmaz |
| GetFeature | SheetMetalFolder, BodyFolder, yüzler ve mevcut tablo nesneleri |
| GetReferencedModelName | IView; yeni WeldmentCutListFeature üyesi kullanılmaz |
| GetTableAnnotations, SetConfigurations | IView / IBomFeature; yeni FamilyTableFeature kullanılmaz |
| InsertBomTable4 | IView; 2024'te eklenen IModelDocExtension sürümü kullanılmaz |
| Initialize, SetValues | Yerel CLR/OpenCascade çağrıları; SOLIDWORKS API çağrısı değil |
| Type | ICustomBendAllowance, ITableAnnotation, IBodyFolder ve mevcut ölçü arayüzleri |
| UseGaugeTable | Mevcut BaseFlange / SweptFlange; eski SketchBend'de eksikse opsiyonel okuma |

## Sürüme bağlı sac özellikleri

Standart SheetMetal K/R düzenleme eski API'lerle çalışır. Ancak mevcut bir
büküm **hesap** tablosunun dosya yolunu geri alma için okumak
`ICustomBendAllowance.BendCalculationTableFile` gerektirir: **2025 SP3+**.
`IConvertSolidFeatureData.SheetThickness` **2025 SP2+**, dönüştürülmüş sacın
`OverrideDefaultBendAllowanceParameters` ayarı **2025 SP3+** gerektirir.
Gerekli üye yoksa ilgili K/R yolu açıklamalı hata verir; geri alma verisi
okunmadan düzenlemeye başlanmaz. Bunlar eski CAD dosyasının bozuk olduğu
anlamına gelmez. Sunucu/COM yürütme hataları eksik özellik gibi gösterilmez.

2025 canlı kontrolde STL sayısal toleransının API tarafından slider adımlarına
yuvarlandığı görüldü (0,1 mm isteği 0,1002229657 mm döndü). Aktarım en fazla beş
küçük adımla daha ince değeri arar; istenenden kaba veya %5'ten fazla ince bir
değeri kabul etmez. Gerçek değer sonuç satırında bildirilir ve çıktı uyarılı
başarı olur. Diğer aktarım ayarları ve eski ayarların geri yüklenmesi kesin
geri okumayla doğrulanmaya devam eder.

API/derleme başarısı canlı geometri, şablon, lisans veya her Service Pack için
kabul testi değildir. 2022/2023/2024/2026 bu makinede kurulu olmadığından canlı
çalıştırılmadı. Yeni sürümde kaydedilen SLDPRT/SLDASM/SLDDRW ve şablonların eski
sürümde açılabilmesi ayrı bir dosya uyumluluğu konusudur. Her yıl o kurulumun
standart DRWDOT/SLDDRT/BOM şablonları kullanılmalıdır.

## Birincil API kaynakları

- [2022 ISldWorks üyeleri](https://help.solidworks.com/2022/english/api/sldworksapi/solidworks.interop.sldworks~solidworks.interop.sldworks.isldworks_members.html)
- [RevisionNumber sözleşmesi](https://help.solidworks.com/2016/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ISldWorks~RevisionNumber.html)
- [2026 sürüme bağlı nesne erişimi](https://help.solidworks.com/2026/english/api/sldworksapiprogguide/Overview/Accessing_Add-ins.htm)
- [BendCalculationTableFile: 2025 SP3](https://help.solidworks.com/2025/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.ICustomBendAllowance~BendCalculationTableFile.html)
- [SheetThickness: 2025 SP2](https://help.solidworks.com/2026/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IConvertSolidFeatureData~SheetThickness.html)
- [IConvertSolidFeatureData](https://help.solidworks.com/2025/english/api/sldworksapi/SolidWorks.Interop.sldworks~SolidWorks.Interop.sldworks.IConvertSolidFeatureData.html)

Üreticinin kurulu 2025 API yardımındaki Availability alanları da incelendi.
Üretici yardım arşivi ve NuGet DLL'leri kaynak depoya dağıtılmaz.
