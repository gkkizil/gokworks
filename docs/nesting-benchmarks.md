# Nesting karşılaştırması

`packaging/benchmark_nesting.py` aynı siparişi iki kaynak sürümünde aynı stok, dönüş, aralık ve süre ayarlarıyla çalıştırır. Sürümlerin çalıştırma sırası her ikinci turda ters çevrilir. Her sonuçta eksik parça hesabı, parça aralıkları, sac kenar payı, dönüşler ve stok adedi kontrol edilir.

| Örnek | Ölçülen davranış |
| --- | --- |
| `repair` | Üç levhaya dağılmış doğrulanmış bir planın tekrar yerleştirilmesi |
| `stock-limit` | Yedi parçanın iki levhalık stokla tamamlanması |
| `native-clearance` | Farklı geometri toleranslarına sahip iki parçanın Sparrow aşamasındaki yerleşimi |
| `example` | Depodaki örnek siparişin tüm çözüm hattından geçirilmesi |
| `gardeyn0`, `gardeyn1`, `gardeyn4`, `gardeyn7` | 50–160 parçalık düzensiz işlerin fiziksel levhalarda çözülmesi |
| `gardeyn4_c`, `gardeyn7_c` | 80 ve 160 parçalı serbest dönüş işlerinin aynı levha düzeninde çözülmesi |

Program konturları orantılı olarak en çok 1.500 mm şerit yüksekliğine ölçekler ve genişliği yüksekliğin iki katı olan levhalar kullanır. Bu fiziksel levha uyarlamasında 10 mm kenar payı, 3 mm parça aralığı ve 0,2 mm kerf kullanılır. Verilerin SHA-256 değerleri çıktı dosyasına yazılır. JSON dosyaları bu revizyondan alınabilir. [ESICUP Gardeyn verileri](https://github.com/ESICUP/datasets/tree/9131270c2ca7db6b40782cd286097c5dddda5d6a/2d_irregular/gardeyn)

```powershell
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-baseline --datasets ../gokworks-nesting-public --seconds 6 --repeat 3 --output nesting-benchmark.json
python packaging/benchmark_nesting.py --baseline ../gokworks-nesting-baseline --datasets ../gokworks-nesting-public --cases gardeyn4_c gardeyn7_c --seconds 6 --repeat 3 --output nesting-continuous.json
```

Çıktıdaki puan sırasıyla yerleşmeyen parça adedini, kullanılan levha adedini, kullanılan levhaların toplam alanını ve kenardan ayrılabilen dikdörtgen şerit hesabında kaplanan alanı verir. Son ölçüt kullanılabilir artık alan için bir tahmindir. Süre sınırı ve ölçülen çalışma süresi ayrı alanlardadır.

Levha tekrar yerleştirmesinde birden çok geçerli aday tutma fikri [PackingSolver ağaç aramasından](https://fontanf.github.io/packingsolver/internals/irregular/tree_search.html) alınmıştır. Her aday GOKWORKS konturlarıyla oluşturulur. İlk yerleşim için [Sparrow](https://github.com/JeroenGar/sparrow) ve yerel çakışma denetimi için Sparrow’un [jagua-rs](https://github.com/JeroenGar/jagua-rs) altyapısı kullanılır.

Sparrow’a gönderilen yoğun konturlar, kesim aralığı eklenmiş özgün konturun tamamını kapsayabildiklerinde sadeleştirilir. Doğrulama özgün konturlarla yapılır. Sparrow’un yerleşimi kısmi kaldığında MaxRects, mevcut dizilimi koruyup kalan parçaları kullanılmamış stokta tamamlama seçeneğini de değerlendirir.

Windows paketinde PackingSolver, Sparrow ve GOKWORKS ile aynı iş süresi içinde sonlu stok için ikinci bir yerleşim arar. Birden çok malzemeli işlerde ayrı stokla çözülebilen en yüklü malzeme ve kalınlık grubu seçilir. Grup farklı levha ölçüleri, kısıtlı stok, delikler ve dönüş kurallarıyla aramaya girer. GOKWORKS, yerleşimi özgün konturlarla doğrular ve daha iyi puan alan sonucu korur. Raporun `engine_version` alanı PackingSolver’ın seçildiği işleri gösterir. [PackingSolver düzensiz yerleşim](https://fontanf.github.io/packingsolver/irregular.html)

Parça alanı bir levhanın kullanılabilir alanını aşıyorsa, seçilen stok tek ölçüdeyse ve serbest dönebilen her parça 90° adımlarıyla levhaya sığıyorsa PackingSolver kısa bir ek arama yapar. Bu arama 0°, 90°, 180° ve 270° yönlerini dener. Ardından ayrılan sürenin kalanı tam açılı aramaya verilir. Her deneme ayrı bir sonuç dosyası üretir. Hadde yönü ve siparişte tanımlanan açılar her denemede uygulanır.

Kaynak checkout’unda `python packaging/fetch_packingsolver.py` doğrulanmış Windows yardımcısını yerel derleme dizinine alır. Windows dağıtımı aynı aracı pakete ekler ve açılış denetiminde gerçek bir çözüm üretip doğrular. Yerel karşılaştırmada yardımcının hazır bulunduğu checkout için yukarıdaki kıyaslama komutu kullanılabilir.
