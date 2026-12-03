# GOKWORKS Qt sürümü — üçüncü taraf lisansları

## Abkant takım kaynakları · 10 Kasım 2026

Çalışma ucu ve V omzu tanıma matematiği, `DenisPapushaJava/3d-bending-simulator`
deposunun `37e30d51ef842ea9ba2b2518ecb88a7736cf9872` sürümündeki
`src/core/ToolGeometry.cpp` referans alınarak uyarlanmıştır. Copyright ©2026
deniapapusha, MIT. Tam izin ve sorumluluk metni
`packaging/licenses/press-brake/3d-bending-simulator-MIT.txt` altında dağıtılır.
Üretici CAD dosyaları pakete gömülmez. Kullanıcının başlattığı çevrimiçi içe
aktarma, açık kaynakta yayımlanan teknik profilleri kişisel kataloğa kaydeder;
üretici varlıklarının koşulları kodun MIT lisansından ayrıdır.

## Sparrow yerleşim motoru · 10 Kasım 2026

Açık kaynak `spyrrow 0.10.0` Python bağlantısı (MIT, Paul Durand-Lupinski),
`f6345979e5f6cf88e9e2e3775750fcce899334fd` revizyonundan derlenir. Henüz
PyPI wheel'i yayımlanmadığından requirements.txt bu değişmez kaynağı ve
Cargo.lock kullanımını sabitler. İçerdiği çekirdekler **Sparrow 0.3.0**,
commit `3be915856b543d18c9cb7d4664fe7c53901fe1fd`
(MIT, Jeroen Gardeyn, KU Leuven) ve **jagua-rs 1.0.0 (MPL-2.0, Jeroen Gardeyn)**
olarak kilitlidir. Native kütüphaneler değiştirilmeden derlenir;
GOKWORKS adaptörü ayrı Python kodudur.

Tam MIT/MPL metinleri, geçişli Rust telif/lisans bildirimleri, sabit kaynak
envanteri, Cargo.lock ve doğrulama wheel'inin özgün SBOM'u
`packaging/licenses/nesting/sparrow/` altındadır. Windows build adımı ayrıca
dağıtılan wheel'in SBOM'unu saklar. **jagua-rs 1.0.0'ın değiştirilmemiş kaynak arşivi aynı klasörde
dağıtılır**; Lisanslar ekranından dışa aktarılabilir. Kaynak erişimi,
değiştirme ve yeniden dağıtma hakları korunur.
Kaynaklar: https://github.com/JeroenGar/sparrow,
https://github.com/PaulDL-RS/spyrrow ve https://crates.io/crates/jagua-rs/1.0.0 .

## PackingSolver sonlu levha araması · 30 Kasım 2026

Windows Nesting paketi, `51ea17c173b9fe9e4ba810ede538c7cc885d05f2` revizyonundaki
[PackingSolver irregular](https://github.com/fontanf/packingsolver/tree/51ea17c173b9fe9e4ba810ede538c7cc885d05f2)
programını MIT lisansıyla ayrı bir Windows süreci olarak çalıştırır. Doğrulanmış
upstream yayınındaki özgün yürütülebilir dosya, çevrimdışı derlemeler için
`packaging/dependencies` altındaki sabit arşivde saklanır. Kaynak ve bağlı
kütüphane bildirimleri `licenses/packingsolver` altında dağıtılır.

## Sac açınımı ve büküm matematiği · 6 Kasım 2026

`hermes98761234/sheet-metal-unfold`, commit
`2ad13f96ba83fb0e20a7b0c7f3bc201b8ef1b540`, `src/lib/bend.ts`
matematik yordamları `core/unfolding/bend_profiles.py` içine Python olarak
uyarlanmıştır. Copyright ©2026 Volodymyr Kopytsia, **MIT**. Tam telif/izin
metni `packaging/licenses/unfolding/sheet-metal-unfold-MIT.txt` altında
korunur ve lisans arşivine eklenir. Çalışma bağımlılığı kurulmaz; kaynak
deponun genel K tabloları ve kalıp/malzeme sezgileri aktarılmaz.

Diğer yedi sac açınımı deposu yalnız incelenmiştir; GPL, LGPL, MPL veya
lisansı doğrulanmamış motor kodu bu çalışmada alınmamıştır. Kaynak kataloğun
kapalı hesap motoru veya CAD dosyaları alınmamıştır.
[Sabit kaynaklar, dosya hash'leri ve doğrulama](unfolding/research/README.md).

## Dişli Hesaplama · 27 Ekim 2026

Yeni yerel CAD bağımlılığı `cadquery-ocp-novtk` / proxy 8.0.1.1.0'dır.
OCP bağlayıcısı **Apache-2.0**, OCCT 8.0.1 çekirdeği **LGPL-2.1 ve OCCT
istisnası** kapsamındadır. Open CASCADE Technology kullanılır; alıcılar LGPL
kapsamındaki kaynak, kitaplık değiştirme ve hata ayıklama haklarını korur.
Kaynaklar: https://github.com/CadQuery/OCP ve
https://github.com/Open-Cascade-SAS/OCCT/tree/V8_0_1 .
Değişmemiş dinamik kitaplıklar kullanılır. `GOKWORKS_CAD_DIR` uyumlu harici
OCP/proxy/OCCT DLL paketini seçer; dağıtım koşulları bu hakkı engellememelidir.
Tam lisans, istisna ve yerel kodek bildirimleri `packaging/licenses/gears/`
altındadır ve Lisanslar ekranından dışa aktarılabilir. FreeImage FIPL,
LibRaw LGPL, zstd BSD seçeneğiyle belgelenir; Apache etiketi bütün DLL'lere
genellenmez. Microsoft runtime DLL'leri Microsoft koşullarına tabidir.

py_gearworks (Apache-2.0), python-gearbox ve GEARpie (MIT), FreeCAD Gears
(GPL-3.0) somut kaynakları incelendi; bu projelerin motor kodu uygulamaya
kopyalanmadı veya bağlanmadı. GPL kodu MIT gibi değerlendirilmedi.
[Sabit kaynaklar ve seçim gerekçesi](../modules/gear_calculator/research/README.md).
Evolvent/hesap motoru GOKWORKS için yazıldı; mukavemet standardı uyumu iddia edilmez.

## Weldments ve profil kesim · 22 Ekim 2026

Xarial CodeStack (MIT), SimonRafferty/Solidworks_Macros (lisans doğrulanamadı)
ve edgarev/SolidWorks-Macros (GPL-3.0) kaynakları incelendi. Python uygulaması
GOKWORKS için yazıldı; GPL veya lisansı doğrulanmamış makro/binary kopyalanmadı.
Mevcut CodeStack MIT bildirimi `packaging/licenses/tolerance-stack/` altında
korunur. Yeni çalışma bağımlılığı yoktur. SolidWorks interop DLL metadata’sı
yalnız API sözleşmesi araştırmasında okundu ve dağıtıma eklenmez.
[Pinlenmiş araştırma kaydı](profile-cutting/references.json) ·
[Kapsam ve testler](PROFILE_CUTTING_IMPLEMENTATION.md).

## 3D Dönüştürücü · 22 Ekim 2026

CodeStack, xCAD, codestackdev/solidworks-api-examples ve
DalessandroJ/PythonOCC-CAD-Converter depolarının ilgili aktarım kodu ve MIT
lisansları incelendi. Python uygulaması bu proje için yazıldı; bu depolardan
kod veya ikili bileşen kopyalanmadı. Mevcut CodeStack MIT bildirimi korunur.
PythonOCC, PyQt5, CAD+ veya ticari haricî eklenti çalışma bağımlılığı değildir.
Mevcut PySide6/pywin32/openpyxl kullanılır. SolidWorks interop DLL'leri yalnız
API sözleşmesi araştırmasında okundu; dağıtıma eklenmez. Çalışırken kurulu
SolidWorks'ün COM kaydı ve swconst tür kitaplığı kullanılır.
[Sabit commit/lisans ve SHA256 kayıtları](cad-converter/references.json) ·
[Uygulama ve doğrulama sınırları](CAD_CONVERTER_IMPLEMENTATION.md).

## Nesting ve sac maliyeti · 20 Ekim 2026

Yeni çalışma bağımlılığı **Shapely 2.1.2 (BSD-3-Clause)** ve tekerlekteki
dinamik **GEOS (LGPL-2.1)** kitaplıklarıdır. Kurulu dağıtımın özgün lisansları
`packaging/licenses/nesting/` altında korunur; EXE lisans arşivine eklenir.
GEOS değiştirilmedi. Kaynakları: https://github.com/libgeos/geos ve
https://github.com/shapely/shapely/tree/2.1.2 . Tam GEOS sürümü kurulu
Shapely'nin `geos_version_string` değeriyle görülebilir; derlemenin wheel
envanteri dağıtımla saklanır. Python 3.13 Windows x64 wheel'i doğrulandı;
gerçek Windows EXE kontrolü sonraki istenen derlemede yapılır.

GOKWORKS NFP motoru bu proje için yazılmıştır. SVGnest'in NFP, önbellek,
rotasyon, sıralama araması ve `useHoles` / iç NFP yaklaşımı incelendi; özgün Python uygulaması
Shapely/GEOS üzerinde çalışır. SVGnest MIT bildirimi referans kaydı olarak
korunur. SVGnest/Deepnest JavaScript kodu, libnest2d/pynest2d C++ kodu veya
GPL kapsamlı Deepnest bileşenleri uygulamaya kopyalanmadı/bağlanmadı.
Pyclipper çalışma bağımlılığı değildir. [İncelenen dosyalar ve seçim](nesting.md).
[Delik içi yerleşim için sabit commit ve lisans kanıtları](nesting-hole-placement/README.md).

LGPL kitaplıklarıyla ticari dağıtım, lisans koşullarının karşılanmasına bağlıdır.
Qt değiştirme mekanizmasına ek olarak `GOKWORKS_GEOMETRY_DIR`, uyumlu
`shapely/` ve wheel'in `shapely.libs/` klasörlerini içeren bir dizinden
Shapely/GEOS yüklemeye izin verir. Windows DLL arama dizinleri açılışta
ayarlanır. Bu seçeneği kullanmak normal kullanıcı için gerekli değildir.
Alıcıların kitaplığı değiştirme/hata ayıklama hakları kısıtlanmamalıdır.
Uyumlu değiştirilmiş GEOS'un kaynakları/derleme bilgileri ilgili dağıtım
yükümlülükleriyle birlikte sağlanmalıdır. Üretim son kullanıcısı ek klasör
taşımaz; varsayılan tek EXE dağıtımı korunur.

## Tolerans yığılması modülü · 19 Ekim 2026

CodeStack (©2025 Xarial Pty Limited), EasyStackup (©2026 github.com/robertdosa)
ve tolerancing (©2026 saurabh-krishnan) referansları MIT lisansları doğrulanarak
incelendi/uyarlandı. Tam bildirimler `packaging/licenses/tolerance-stack/`
altında korunur ve Windows lisans klasörüne birlikte dağıtılır. Bu projeler
çalışma bağımlılığı olarak kurulmaz. [Kullanım kapsamı ve sürümler](tolerance-stack.md).

TolStack deposunda standart lisans dosyası doğrulanamadı; README'deki genel
izin ifadesi MIT olarak yorumlanmadı. 3D yaklaşımı incelendi, kod kopyalanmadı.
SolidWorks interop DLL'leri yalnız API meta verisini kontrol etmek için dış
geliştirme ortamında okundu; GOKWORKS içine eklenmedi veya dağıtılmadı.

## Mevcut Qt sürümü bildirimleri

Bu inceleme 18 Ekim 2026 tarihli geliştirme dalına aittir. Yeni arayüz kodu
proje için yazılmıştır; üçüncü taraf hazır arayüz veya ücretli ikon kopyalanmadı.
GÖK görselleri kullanıcı tarafından sağlanan mevcut marka varlıklarıdır.

Qt’nin üçüncü taraf font bileşeni için bildirim: Portions of this software are
copyright © The FreeType Project (https://freetype.org). All rights reserved.
FreeType için dağıtıma eklenen FTL koşulları esas alınır; metin lisans klasöründedir.

| Bileşen | Sürüm | Lisans / kullanım |
|---|---|---|
| PySide6, Shiboken6 | 6.10.3 | LGPL-3.0-only veya GPL seçenekleri / ticari Qt lisansı. Bu paket LGPL yolunu kullanır. |
| Qt Core, Gui, Widgets | 6.10.3 | LGPL v3 seçeneği. QML, Quick, WebEngine, Charts kullanılmaz. |
| Qt PDF, PDF Widgets | 6.10.3 | Otomatik Teknik Resim’in gerçek PDF önizlemesi; LGPL v3 seçeneği. PDFium ve geçişli bileşenlerin bildirimleri licenses/automatic-drawing dizininde, tam kaynak URL’leri source-inventory.json içinde korunur. |
| Python | 3.13 | PSF lisansı; paketleyicinin Python çalışma zamanı dahildir. |
| pywin32 | 312 | BSD tarzı izinli lisans; kaynak başına ek bildirimler olabilir. |
| Pillow | 12.1.0 | MIT-CMU; mevcut bağımlılık korunur. |
| ezdxf | 1.4.3 | MIT; geçişli bağımlılık bildirimleri de dağıtılır. |
| openpyxl | 3.1.5 | MIT; et-xmlfile izinli lisansı. |
| pypdf | 7.2.0 | BSD-3-Clause; BOM resim setinde PDF birleştirme. Lisans metni `packaging/licenses/pypdf-LICENSE.txt`. |
| Segno | 1.6.6 | BSD-3-Clause. Nesting etiket PDF'inde isteğe bağlı QR kodu. Lisans metni `packaging/licenses/segno-LICENSE.txt`. |
| GNU LibreDWG (dwg2dxf.exe, libredwg-0.dll) | 0.13.3 | GPL-3.0-or-later. Nesting'de DWG okumak için ayrı program olarak çalıştırılır; GOKWORKS koduna bağlanmaz. Resmî Windows ikilileri değiştirilmeden dağıtılır; kaynak ve teklif `LibreDWG-NOTICE.txt` içindedir. Kuruluysa önce ODA File Converter kullanılır (ODA paketlenmez). |
| PyInstaller | 6.16.0 | GPL v2+ ve bootloader istisnası; oluşturulan uygulamayı GPL yapmaz. |
| pytest / pytest-qt / pytest-timeout | 9.0.2 / 4.5.0 / 2.4.0 | MIT; yalnız geliştirme/test ortamında, uygulama çalışma yolunda bulunmaz. |

## LGPL ile ticari dağıtım

LGPL, koşulları karşılandığında kapalı kaynak ve ticari uygulamayla kullanılabilir.
Bu cümle koşulsuz bir “telif sorunu yok” garantisi değildir.

- Varsayılan dağıtım `--onefile --noupx` biçimindedir. Qt/PySide paylaşımlı
  kütüphaneleri açılışta geçici klasöre açılır; uygulamaya statik bağlanmaz.
- Uyumlu değiştirilmiş Qt/PySide/Shiboken paketleri `GOKWORKS_LIBRARY_DIR`
  klasöründen yüklenebilir. Runtime hook bu yolu Qt yüklenmeden önce uygular.
  Bu değiştirme mekanizması gerçek paket açılış kontrolünde doğrulanır.
  Geliştirici açık klasörlü dağıtımı `packaging/build_windows.py --onedir`
  ile de yeniden oluşturabilir. Kullanım ayrıntıları `packaging/README.md` içindedir.
- Alıcıların LGPL kütüphanelerini uyumlu değiştirilmiş sürümlerle değiştirmesine
  ve bunun için hata ayıklama/tersine mühendisliğe izin verilmelidir. Sonradan
  hazırlanacak EULA bu hakkı engellememelidir. Bu depoda engelleyici EULA yoktur.
- Lisans metinleri, telif bildirimleri, kaynak sürümleri ve kaynak edinme bilgisi
  EXE içindeki `licenses` kaynaklarında birlikte dağıtılır. Uygulamadaki
  **Lisanslar** ekranından okunur veya **Lisansları kaydet** ile tam arşiv alınır.
- Qt veya PySide kaynakları değiştirilmedi. Değiştirilirse ilgili kaynak ve
  değişiklikler LGPL koşullarıyla sağlanmalı; kurulum bilgisi yükümlülüğü ürünün
  dağıtım biçimine göre ayrıca karşılanmalıdır.
- Yeni Qt modülleri eklenirse lisansı yeniden incelenmeli; yalnız GPL sunulan
  modüller bu izin değerlendirmesine otomatik dahil değildir.
- GÖK markasının, CAD dosyalarının ve mühendislik standart metinlerinin hakları
  ilgili sahiplerindedir. Uygulama ISO/ASME standartlarının tam metnini dağıtmaz.

## Sürüme bağlı kaynaklar

- [PySide/Shiboken 6.10.3 kaynak ağacı](https://github.com/pyside/pyside-setup/tree/6.10.3)
- [Qt Base 6.10.3 kaynak ağacı](https://github.com/qt/qtbase/tree/6.10.3)
- [Qt 6.10.3 açık kaynak indirmeleri](https://download.qt.io/archive/qt/6.10/6.10.3/single/)
- [Qt for Python lisans açıklaması](https://doc.qt.io/qtforpython-6/licenses.html)
- [Qt LGPL yükümlülükleri](https://www.qt.io/licensing/open-source-lgpl-obligations)
- [pywin32 b312 lisansı](https://github.com/mhammond/pywin32/blob/b312/win32/License.txt)
- [PyInstaller lisansı ve istisnası](https://pyinstaller.org/en/v6.16.0/license.html)

`packaging/licenses` kanonik LGPL/GPL metinlerini, kullanılan dağıtımlardan
alınan izinli lisansları ve Qt üçüncü taraf bildirimlerini içerir. Derleme betiği
ayrıca kurulu bağımlılıkların lisans dosyalarını ve paket/sürüm/lisans envanterini
toplar. Ticari dağıtım öncesinde gerçek DLL envanteri, lisans bildirimlerinin
yeterliliği ve nihai EULA dağıtıcı tarafından kontrol edilmelidir.
