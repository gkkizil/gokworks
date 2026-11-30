# Nesting üretim markalaması

Parçaları seçip **Düzenle → Seçili parçalara markalama** komutunu açın. Üretim yazısı için sabit metin veya `{parca}`, `{sira}`, `{adet}` ve `{proje}` alanlarını kullanın. Örneğin `{parca}-{sira}`, her yerleşim örneğine ayrı sıra numarası ekler. Harf yüksekliğini, kesim konturuna uzaklığı ve parçaya göre açıyı milimetre ve derece cinsinden ayarlayın. X ve Y boş bırakıldığında uygun konum otomatik aranır. Manuel X ve Y, yazı merkezinin parçanın sınırlayıcı kutusunun sol altına göre konumudur.

Yazı tek çizgili Hershey Roman Simplex fontuyla çizilir ve parçanın yerleşim dönüşünü izler. Uygulama dış konturları ve delikleri dikkate alır. Ayarlanan payla sığmayan markalar düzeltilene kadar ilgili üretim DXF’i yayımlanmaz. Yazı düzenlemeleri mevcut kesim yerleşimini korur. [Hershey kaynak fontu](https://github.com/kamalmostafa/hershey-fonts/blob/1356bf2f83d380fcef68c887e88675eb9d445d86/hershey-fonts/rowmans.jhf)

DXF/DWG içe aktarırken `PART_MARKING` varsayılan markalama katmanıdır. Diğer çizimlerde işleme ayrılmış katman adlarını **Markalama katmanları** alanına yazın. Örneğin `SCRIBE;ENGRAVING`. Kaynak çizgi ve eğriler parça ile taşınır. İşleme gönderilecek DXF yazıları kaynak CAD programında vektör izlerine dönüştürülebilir veya markalama düzenleyicisinde yeniden tanımlanabilir.

Çıktıda `PART_MARKING` markalama izlerini, `PART_OUTER` ve `PART_INNER` kesim konturlarını taşır. `MARKALAMA.csv` levha, parça, örnek, metin ve iz uzunluğunu listeler. CAM’de `PART_MARKING` katmanına tezgâhın markalama teknolojisini atayın ve bu işlemi kesimden önce sıralayın. [Lantek markalama ve teknoloji](https://www.lantek.com/uk/blog/sheet-metal-machining-guide-lantek-software) · [Metalix CAM katmanları](https://www.metalix.net/products/autonest/tooling/)
