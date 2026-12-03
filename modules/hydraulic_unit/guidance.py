"""Hidrolik ekranı için kullanıcı dili ve işlem önerileri; hesap içermez."""

ADVANCED = {
    'pump': {'volumetric_efficiency','mechanical_efficiency','leakage_flow','idle_pressure'},
    'project': {'relief_factor','overload'},
    'pipe': {'min_velocity','max_velocity','zeta','hose_laminar'},
    'oil': {'nu40','nu100','density'},
    'thermal': {'residence_time','fill_fraction','heat_transfer'},
    'accumulator': {'exponent','atmospheric_pressure'},
}
SECTION_HELP = {
    'pump': 'Önce pompa tipini, devir başına hacmi ve devri seçin. Verimler ve kaçak bilgileri gelişmiş ayarlardadır.',
    'project': 'Otomatik seçim için alanları boş bırakın. Önerilen motoru ve valf ayarını Sonuçlar bölümünde görebilirsiniz.',
    'pipe': 'Bu hesap bir hattı inceler. Borunun iç çapını kullanın; dış çap veya diş ölçüsü değildir.',
    'oil': 'Hazır yağ eğrileri örnektir. Yağ sınıfı değişince “Örnek yağ verilerini kullan” düğmesiyle eğriyi de güncelleyin.',
    'thermal': 'Denge sıcaklığı soğutucusuz, basitleştirilmiş tahmindir; sistemin gerçekten o sıcaklıkta çalışacağını göstermez.',
    'accumulator': 'Yağın basınç altında depolandığı hacmi hesaplar; pompa boyutunu otomatik küçültmez.',
}
ACTIONS = {
    'HOT_OIL': 'Tank ve ısı sekmesine gidin; gereken soğutucu gücünü ve pompa kayıplarını inceleyin.',
    'COOLER': 'Hedef sıcaklık için en az özetteki kapasitede soğutucu değerlendirin.',
    'VELOCITY': 'Hat ve yağ sekmesinde önerilen hızları uygulayın veya iç çapı kontrol edin.',
    'CAPACITY': 'Pompa debisi/basıncını artırmayı veya çevrimde hız/kuvvet ihtiyacını azaltmayı değerlendirin.',
    'BUCKLING': 'Silindir ayarlarında mil çapını, bağlantıyı ve gerçek burkulma boyunu kontrol edin.',
    'BUCKLING_LENGTH': 'Silindir ayarlarında burkulma boyunu açık silindirin pim arası boyu olarak girin.',
    'TANK_VOLUME': 'Tank ölçülerini veya başlangıç doluluğunu kontrol edin.',
    'TANK_EMPTY': 'Hareket sırasında tanka yeterli yağ kalması için hacmi ve başlangıç doluluğunu kontrol edin.',
    'TANK_OVERFLOW': 'Geri dönen yağa yer açmak için tank hacmini ve başlangıç doluluğunu kontrol edin.',
    'RELIEF_LIMIT': 'Emniyet valfi ayarını pompanın izin verilen basıncıyla uyumlu hâle getirin.',
    'MOTOR_SMALL': 'Elle seçilen motoru büyütün veya alanı boş bırakıp otomatik öneriyi kullanın.',
    'CYCLE_NOT_CLOSED': 'Çevrim sonunda her silindiri başlangıç konumuna döndürecek hareket ekleyin.',
    'OIL_EXTRAPOLATION': 'Yağın bu sıcaklıktaki üretici viskozite verisini doğrulayın.',
    'FRICTION_MODEL': 'Hat kaybı tahminini uygun akış modeli veya üretici verisiyle doğrulayın.',
}
