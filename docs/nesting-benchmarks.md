# Nesting karşılaştırması

`packaging/benchmark_nesting.py` aynı siparişi iki kaynak sürümünde aynı stok, dönüş, aralık ve süre ayarlarıyla çalıştırır. Sürümlerin çalıştırma sırası her ikinci turda ters çevrilir. Her sonuçta eksik parça hesabı, parça aralıkları, sac kenar payı, dönüşler ve stok adedi kontrol edilir.

| Örnek | Ölçülen davranış |
| --- | --- |
| `repair` | Üç levhaya dağılmış doğrulanmış bir planın tekrar yerleştirilmesi |
| `stock-limit` | Yedi parçanın iki levhalık stokla tamamlanması |
| `stock-reassignment` | Doğrulanmış iki levhanın daha küçük, farklı ölçülerdeki stokla yeniden eşleştirilmesi |
| `variable-stock` | 196 parçanın üç farklı ölçüdeki sınırlı stokla çözülmesi |
| `native-clearance` | Farklı geometri toleranslarına sahip iki parçanın Sparrow aşamasındaki yerleşimi |
| `example` | Depodaki örnek siparişin tüm çözüm hattından geçirilmesi |
| `gardeyn0`, `gardeyn1`, `gardeyn4`, `gardeyn7` | 50–160 parçalık düzensiz işlerin fiziksel levhalarda çözülmesi |
| `gardeyn4_c`, `gardeyn7_c` | 80 ve 160 parçalı serbest dönüş işlerinin aynı levha düzeninde çözülmesi |
| `gardeyn_mixed_c` | 240 parçanın S235JR ve AISI 304 stoklarında tek iş süresi içinde çözülmesi |
| `gardeyn4_variable_stock`, `gardeyn7_variable_stock` | 80 ve 160 düzensiz parçanın üç farklı ölçüdeki sınırlı stokla çözülmesi |
| `gardeyn4_variable_stock_stainless`, `gardeyn_mixed_variable_stock` | Farklı malzeme ve kalınlıkta 90 ve 240 parçanın sınırlı stokla tek işte çözülmesi |
| `gardeyn_three_stock_groups` | 320 parçanın 2 ve 4 mm S235JR ile 3 mm AISI 304 stoklarında tek süre içinde çözülmesi |
| `gardeyn4_two_plates`, `gardeyn7_two_plates` | 80 ve 160 düzensiz parçanın bir 2.400 × 1.500 mm ve bir 3.000 × 1.500 mm levhayla çözülmesi |
| `gardeyn_mixed_two_plates` | 240 düzensiz parçanın iki malzemede çözülmesi. Her malzemede bir 2.400 × 1.500 mm ve bir 3.000 × 1.500 mm levha var. |
| `gardeyn_three_two_plates` | 320 düzensiz parçanın üç malzeme ve kalınlık grubunda altı levhayla çözülmesi |
| `2d-irregular-remnant-with-void` | Dört parçanın delikli, L biçimli artık levhaya yerleşmesi |
| `2d-exact-square-grid`, `2d-steel-plate-grid`, `2d-wood-panel-grid`, `2d-stock-exhausted` | Tam sınırda sığma, gerçek ölçekte panel yerleşimi ve stok bittiğinde eksik kopyaların bildirilmesi |

Program konturları orantılı olarak en çok 1.500 mm şerit yüksekliğine ölçekler ve genişliği yüksekliğin iki katı olan levhalar kullanır. Bu fiziksel levha uyarlamasında 10 mm kenar payı, 3 mm parça aralığı ve 0,2 mm kerf kullanılır. Verilerin SHA-256 değerleri çıktı dosyasına yazılır. JSON dosyaları bu revizyondan alınabilir. [ESICUP Gardeyn verileri](https://github.com/ESICUP/datasets/tree/9131270c2ca7db6b40782cd286097c5dddda5d6a/2d_irregular/gardeyn)

```powershell
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-baseline --datasets ../gokworks-nesting-public --seconds 6 --repeat 3 --output nesting-benchmark.json
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-baseline --datasets ../gokworks-nesting-public --cases gardeyn4_c gardeyn7_c --seconds 6 --repeat 3 --output nesting-continuous.json
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-1.14-final --datasets ../gokworks-nesting-public --cases gardeyn_mixed_c --seconds 6 --repeat 3 --output nesting-mixed.json
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-1.15-final --datasets ../gokworks-nesting-public --cases gardeyn_mixed_c --seconds auto --repeat 3 --output nesting-mixed-auto.json
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-1.16-release --cases variable-stock --seconds 8 --repeat 3 --output nesting-variable-stock.json
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-1.17-release --datasets ../gokworks-nesting-public --cases gardeyn4_variable_stock --seconds 12 --repeat 3 --output nesting-gardeyn-stock.json
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-1.18-verified --datasets ../gokworks-nesting-public --cases gardeyn4_variable_stock gardeyn7_variable_stock --seconds auto --quality Hızlı --repeat 3 --output nesting-gardeyn-fast.json
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-1.19-release --datasets ../gokworks-nesting-public --cases gardeyn4_variable_stock_stainless gardeyn_mixed_variable_stock --seconds auto --quality Hızlı --repeat 3 --output nesting-fast-mixed.json
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-1.19-release --datasets ../gokworks-nesting-public --cases gardeyn_three_stock_groups --seconds auto --quality Hızlı --repeat 3 --output nesting-three-stock-groups.json
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-1.21-release --cases stock-reassignment --seconds 2 --repeat 3 --output nesting-stock-reassignment.json
```

Çıktıdaki puan sırasıyla yerleşmeyen parça adedini, kullanılan levha adedini, kullanılan levhaların toplam alanını ve kenardan ayrılabilen dikdörtgen şerit hesabında kaplanan alanı verir. Son ölçüt kullanılabilir artık alan için bir tahmindir. Süre sınırı ve ölçülen çalışma süresi ayrı alanlardadır.

İki farklı levhadan birer adet bulunan işlerde motor, süre elverdiğinde iki yerleşim sırasını da dener. İlk levha için parçaların alanı ve en uzun boyutu, ikinci levha için kalan kopya sayısı veya alanı ağırlıklandırılır. Motor iki levhadaki adetleri birleştirir ve sonucu özgün stok ve konturlarla doğrular. [PackingSolver sıralı knapsack araması](https://fontanf.github.io/packingsolver/internals/generic_algorithms.html)

Motor, yoğun işlerde büyük levhayı kalan parçalara ayıran sırayı öne alır. Ek süre olduğunda ilk levha aramasında eksik kalan parça türlerinin ağırlığını artırır ve doğrulanmış planlar arasından en iyi sonucu seçer. [PackingSolver sıralı değer düzeltmesi](https://fontanf.github.io/packingsolver/internals/generic_algorithms.html#sequential-value-correction)

İki levhalı aramadan eksik parçalar kalırsa doluluk haritası düşük çakışmalı konumları öne çıkarır. Motor bir konumu ancak gerçek kontur doğrulaması ve taşınan parçaların tamamının yeniden yerleşimi başarılı olduğunda kabul eder. [nesting2d doluluk haritası yaklaşımı](https://github.com/RaphaelMouallem/nesting2d)

```powershell
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-1.22-integrated-release --datasets ../gokworks-nesting-public --cases gardeyn4_two_plates gardeyn7_two_plates --seconds 30 --repeat 3 --output nesting-two-plates.json
```

Levha sayısını azaltma denemesinden sonra motor, aynı malzemedeki hazır yerleşimleri küçükten büyüğe uygun stokla eşleştirir. Stok adetlerini aşmadan birden fazla levhanın yerini birlikte değiştirebilir. Bir levhadaki parçalar, aralarındaki konum korunarak taşınır veya izinli bir çeyrek dönüşle çevrilir. Haddeli parçaların dönüş izinleri, kenar payları ve özgün konturlar doğrulanır. [NetworkX iki parçalı çizge eşleştirmesi](https://networkx.org/documentation/stable/reference/algorithms/bipartite.html#matching)

`gardeyn_mixed_c` iki serbest dönüş dosyasını tek siparişte kullanır. Her malzeme için 3.000 × 1.500 mm ölçüsünde dört levha tanımlanır. Her iki malzemenin net parça alanı bir levhadan büyük olduğu için tam bir yerleşim en az dört levha gerektirir.

`gardeyn_mixed_two_plates` aynı konturları her malzemede iki fiziksel levhayla sınırlar. `gardeyn_three_two_plates` bu işe ikinci bir sac kalınlığı ekler. Dengeli ve Yüksek modda motor, yeterli süre varsa her grubun ilk aramasında iki levhayı ayrı ayrı doldurur. İlk aramalar bittikten sonra en çok parçası dışarıda kalan grupların dağılımı öncelikli olarak yeniden denenir. Doğrulanmış yerleşimler her grup için saklanır.

Ana aramadan sonra süre kalırsa motor, eksik parçası bulunan grupta daha az parça içeren levhanın sol bölümünü sabit tutup çevresini yeniden yerleştirir. Yeni yerleşim, sabit kopyaların kimlikleri ve konumları korunup aynı stokta daha çok parça sığdığı zaman değerlendirmeye girer. Konturlar ve aralıklar özgün geometriyle doğrulanır. [PackingSolver sabit parça girdisi](https://github.com/fontanf/packingsolver/blob/51ea17c173b9fe9e4ba810ede538c7cc885d05f2/src/irregular/instance_builder.cpp#L649-L664)

`2d/v1` altındaki beş JSON dosyasını veri klasörüne kaydedin. Motor, bu işlerde kaynak geometrisini, stok adetlerini, dönüş kısıtlarını, parça aralıklarını ve kaynak tohum değerini kullanır. Kalite ve süre komuttan alınır. [Technodweep CutNesting v1.1.0 ölçüm verisi](https://github.com/technodweep/cutnesting-benchmarks/tree/v1.1.0/datasets/2d/v1/cases)

CutNesting'in yayımlanmış yerleşimleri aynı beş girişle adet, stok alanı ve yerleşen parça alanı üzerinden karşılaştırılabilir. Yayımlanmış süreler, kaynak makinedeki senkron Rust çağrısına aittir. [CutNesting Benchmarks and Sample Files, CC BY 4.0](https://cutnesting.com/benchmarks/2d-nesting/)

```powershell
python packaging/benchmark_nesting.py --datasets ../gokworks-nesting-public --cases 2d-exact-square-grid 2d-steel-plate-grid 2d-wood-panel-grid 2d-irregular-remnant-with-void 2d-stock-exhausted --seconds 10 --repeat 3 --output nesting-cutnesting-2d.json
```

Levha tekrar yerleştirmesinde birden çok geçerli aday tutma fikri [PackingSolver ağaç aramasından](https://fontanf.github.io/packingsolver/internals/irregular/tree_search.html) alınmıştır. Her aday GOKWORKS konturlarıyla oluşturulur. İlk yerleşim için [Sparrow](https://github.com/JeroenGar/sparrow) ve yerel çakışma denetimi için Sparrow’un [jagua-rs](https://github.com/JeroenGar/jagua-rs) altyapısı kullanılır.

Sparrow’a gönderilen yoğun konturlar, kesim aralığı eklenmiş özgün konturun tamamını kapsayabildiklerinde sadeleştirilir. Doğrulama özgün konturlarla yapılır. Sparrow’un yerleşimi kısmi kaldığında MaxRects, mevcut dizilimi koruyup kalan parçaları kullanılmamış stokta tamamlama seçeneğini de değerlendirir.

Sparrow, levhaya ayırdığı süreyi mevcut stok sayısıyla sınırlar ve bu süre içinde yerel sürecin açılışına pay ayırır. Kısa denemeler hiç yerleşim dosyası üretmezse ve levha süresinde pay kalırsa bir kez daha dener. Kesim koşulları ve işin süre sınırı her denemede uygulanır.

Windows paketinde PackingSolver, Sparrow ve GOKWORKS ile aynı iş süresi içinde sonlu stok yerleşimleri arar. Ayrı stokla çözülebilen malzeme ve kalınlık grupları kendi levhalarıyla sırayla aranır. Süre önce grupların ilk aramalarına ayrılır. Kalınlık toleransı nedeniyle birden çok grup ortak stoğa erişebiliyorsa bu grupları ortak GOKWORKS planı çözer. GOKWORKS her adayı özgün konturlarla doğrular, geçerli grup iyileştirmelerini birleştirir ve daha iyi puan alan sonucu korur. Raporun `engine_version` alanı PackingSolver’ın seçildiği işleri gösterir. [PackingSolver düzensiz yerleşim](https://fontanf.github.io/packingsolver/irregular.html)

Farklı ölçülü dikdörtgen levhalarda motor, eldeki adetler ve kullanılabilir alan üzerinden en düşük levha sayısını ve bu sayıdaki en düşük toplam sac alanını hesaplar. Süre yeterliyse bu stok kombinasyonuyla kısa bir yerleşim denemesi tam stok aramasıyla eş zamanlı yürütülür. İlk deneme tam ve geçerli bir yerleşim üretmezse aynı sayıda, kullanılabilir alanı daha yüksek levhalar denenir. Ölçü, dönüş ve kesim aralıkları özgün konturlarla doğrulanır. Otomatik aramada tüm parçalar hem levha sayısı hem toplam alan alt sınırına ulaştığında kısa iyileştirme penceresi açılır. [PackingSolver alan alt sınırı](https://fontanf.github.io/packingsolver/internals/irregular.html#one-dimensional-bound)

Hızlı modda geniş stok tek ölçüdeyse ve diğer aramalar hedef levha sayısını doğrulayamadıysa, kalan süreyle yalnız levha sayısını hedefleyen bir PackingSolver denemesi çalışır. Diğer aramalardan gelen doğrulanmış sonuçlar da karşılaştırmaya girer. [PackingSolver algoritma seçimi](https://fontanf.github.io/packingsolver/internals/algorithm_selection.html)

Otomatik Hızlı modda bağımsız malzeme ve kalınlık gruplarının kısa stok denemeleri kendi aralarında sırayla yapılır. Tek mantıksal çekirdeğe kısıtlanan işlemlerde önce ana grup aramaları yürütülür. Birden çok çekirdekte kısa denemeler ana aramalarla eş zamanlı yürüyebilir. Bir yardımcı süreç kendi süre sınırını aşarsa sıradaki deneme için yeri açılır. Süre dolmadan dosyaya yazılmış yerleşimler geometri doğrulamasından geçerek karşılaştırmaya katılabilir. [PackingSolver sonuç yazma ve süre ayarları](https://github.com/fontanf/packingsolver/blob/51ea17c173b9fe9e4ba810ede538c7cc885d05f2/src/irregular/main.cpp) · [Windows işlemci maskesi](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getprocessaffinitymask)

Otomatik Hızlı moddaki karma malzeme veya kalınlık işlerinde, native aramadan önce sınırlı stoktan doğrulanmış bir başlangıç planı hazırlanır. Serbest dönebilen parçalar bu ilk planda 0° ve 90° yönlerinde denenir. Sonraki aramalar tam dönüş seçeneklerini kullanır. Motor, her bağımsız stok grubunda daha iyi olan yerleşimi korur. Bir grubun henüz açık levhası yoksa, açık levhaları sıkıştırmadan önce eksik parçalar için stok açmayı dener.

Parça alanı bir levhanın kullanılabilir alanını aşıyorsa, seçilen stok tek ölçüdeyse ve serbest dönebilen her parça 90° adımlarıyla levhaya sığıyorsa PackingSolver kısa bir ek arama yapar. Bu arama 0°, 90°, 180° ve 270° yönlerini dener. Ardından ayrılan sürenin kalanı tam açılı aramaya verilir. Her deneme ayrı bir sonuç dosyası üretir. Hadde yönü ve siparişte tanımlanan açılar her denemede uygulanır.

Dengeli ve Yüksek modda motor, uzun kenarı kısa kenarının en az üç katı olan tek dikdörtgen sacta sabit dönüş açılarıyla ikinci bir yerleşim araması yapabilir. En az sekiz etkin mantıksal işlemci, altı saniye native arama bütçesi ve sac alanının en fazla %60'ı kadar net parça alanı gerekir. Ek arama kısa eksenin koordinatlarını ters çevirir. Windows'ta düşük öncelikte çalışır. Motor sonucu özgün sac koordinatlarına döndürür ve aynı kontur, açı ve boşluk denetimlerinden geçirip son planla karşılaştırır. [PackingSolver ağaç aramasında yerleşim yönleri](https://fontanf.github.io/packingsolver/internals/irregular/tree_search.html)

Bir malzeme ve kalınlık grubunun tek bir fiziksel sacı varsa ve alan hesabı bütün parçaların sığamayacağını gösteriyorsa, PackingSolver o grupta olabildiğince fazla parça yerleştirmeyi hedefler. Dikdörtgen levhada kenar payı ile kerf hesaba katılır. Artık sacın iç boşlukları net stok alanından düşülür. Her parça kopyasına aynı değer verilir. Bağımsız grupların adayları özgün konturlar, dönüşler ve aralıklarla doğrulanıp birleştirilir. Yerleşemeyen adetler iş sonucunda gösterilir. [PackingSolver düzensiz konturlarda knapsack hedefi](https://fontanf.github.io/packingsolver/irregular.html)

Motor, tamamlanan PackingSolver sonuçlarını kontur aramasından önce ve arama sırasında denetler. Hazır plan daha çok parça yerleştirirse, levha sayısını düşürürse veya aynı sayıda daha az stok alanı kullanırsa kontur araması o plan üzerinden devam eder. Otomatik **Hızlı** ve **Dengeli** ayarlarında tam bir sonuç levha adedi ve toplam levha alanı için hesaplanabilen alt sınıra ulaştığında, artık alanı iyileştirmek için sırasıyla 1,5 veya 3 saniyelik bir pencere kullanılır. Anlamlı bir iyileşme pencereyi yeniler. Alt sınırın hesaplanamadığı stoklarda, sabit saniyeli işlerde ve **Yüksek** ayarında normal arama bütçesi geçerlidir.

Sac ekleme penceresinde **DXF/DWG konturu** seçilerek tek dış sınır ve iç boşlukları olan bir artık sac tanımlanabilir. Kontur stok kütüphanesine ve projeye gömülür. PackingSolver stok sınırını ve boşluklarını işler. GOKWORKS adayları ayrıca özgün geometri, kerf, çizim toleransı ve kenar mesafesiyle doğrular. Levha ağırlığı, fiyatı ve verimi gerçek malzeme alanından hesaplanır. Nesting DXF çıktısında stok dış sınırı ve boşluklar `SHEET_BOUNDARY` operatör katmanındadır.

**Kesimi stoğa işle** komutu tamamı yerleşmiş bir işi doğrular ve kalabilecek bağlı malzeme parçalarını hesaplar. Parça konturunun çevresindeki tam kerf, çizim hata payı ve girilen ek kesim rezervi stoktan çıkarılır. Alan ve kullanılabilir açıklık eşikleri uygulanır. Operatör konturları önizler, fiziksel olarak kullanılabilir artıkları seçer ve gerçekleşen kesimi onaylar. Onay, kullanılan fiziksel levha adetlerini düşürür ve seçili artıkları malzeme ile kalınlığıyla birlikte sonraki projelerin stoğuna ekler. Kesim fişi iki işlemi birlikte kaydeder ve aynı yerleşimin tekrar kaydedilmesini önler. Kesimden sonra fiziksel konturu ayrıca dijitalleştiren işletmeler DXF/DWG stok girişini kullanabilir. [Lantek Expert Cut artık sac yönetimi](https://www.lantek.com/cad-cam/sheet-metal-cutting-software)

Kaynak checkout’unda `python packaging/fetch_packingsolver.py` doğrulanmış Windows yardımcısını yerel derleme dizinine alır. Windows dağıtımı aynı aracı pakete ekler ve açılış denetiminde gerçek bir çözüm üretip doğrular. Yerel karşılaştırmada yardımcının hazır bulunduğu checkout için yukarıdaki kıyaslama komutu kullanılabilir.

Büyük PackingSolver sonuçlarında her kopyanın konturu dosyada yeniden bulunabilir. Motor, bu sonuçlardan parça kimliklerini, konumları ve dönüşleri alır. Yerleşimin geçerliliğini GOKWORKS’teki özgün konturlarla denetler. [PackingSolver sonuç yazıcısı](https://github.com/fontanf/packingsolver/blob/51ea17c173b9fe9e4ba810ede538c7cc885d05f2/src/irregular/solution.cpp#L646-L698)

Tek ölçülü dikdörtgen stokta, sabit dönüş açıları ve yeterli süre olduğunda motor bir parçanın açıklığına sığabilecek başka bir parçayla birlikte ek bir arama yapabilir. İki parça aynı malzeme ve kalınlık grubunda olmalıdır. Açıklık, kerf, parça aralığı ve çizim toleransı yerleşime izin verirse parçalar birlikte aranır. Sonuç ayrı parça kimlikleriyle açılır ve özgün geometrilerle doğrulanır. Bu arama en az sekiz etkin mantıksal işlemcide normal aramayla eş zamanlı yürür. [Deepnest açıklık içine yerleştirme](https://github.com/deepnest-next/deepnest/blob/main/README.md) · [PackingSolver bileşik parça araması](https://fontanf.github.io/packingsolver/internals/irregular/tree_search_periodic_packing.html)

Açıklık içi ek arama ayrılan süre boyunca çözer ve sonunda bir kez sonuç dosyası yazar. Birden fazla levhada tamamlanan aday için süre kalırsa en küçük kaplanan kenar şeridine sahip levha kendi parça listesiyle tekrar denenir. İşin tüm adetleri, levha kimlikleri ve özgün konturları yeniden doğrulanır. İlk yerleşim de karşılaştırmaya girer. [PackingSolver sonuç yazma ayarı](https://github.com/fontanf/packingsolver/blob/51ea17c173b9fe9e4ba810ede538c7cc885d05f2/src/irregular/main.cpp#L26-L44) · [PackingSolver açık boyut hedefleri](https://fontanf.github.io/packingsolver/internals/irregular/tree_search.html#objectives)

Tek parça DXF içe aktarmada, uç birleştirme kısa bir kesim çizgisini geçersiz kılarsa motor daha dar bir toleransla konturu yeniden okur. Kapalılık ve kesişim denetimleri yeniden yapılır. Uygulanan tolerans parça notuna yazılır. [ezdxf kontur birleştirme kılavuzu](https://ezdxf.readthedocs.io/en/stable/tutorials/edges.html#gaps-and-design-inaccuracies)
