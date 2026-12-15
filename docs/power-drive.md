# Güç–devir hesabı

Makine elemanları grubundaki **Güç–devir hesabı**, bir makine uygulamasının
gerektirdiği motor gücünü, redüktör çıkış devrini ve momentini hesaplar; standart
motoru ve yaklaşık tahvil oranını önerir. Hesap ön boyutlandırmadır: redüktörün
son seçimi üreticinin servis faktörü tablolarıyla yapılmalıdır.

Hesap kodu Qt'den bağımsızdır (`modules/power_drive/rules.py`, `motor.py`,
`apps/`). Arayüz `modules/power_drive/ui.py`, hareketli şemalar
`modules/power_drive/sketches.py` dosyasındadır.

**Yöntem kaynağı:** yr.com.tr uygulama hesapları ve aynı sitedeki redüktörlü motor
seçimi formül tabloları (PDF). Formüller kendi kodumuzda yeniden yazıldı; kaynaktaki
hatalar aşağıda listelenip düzeltildi.

## Kullanım

1. Üstteki kartlardan uygulamayı seçin. Seçili ve üzerinde durulan kart hareket eder.
2. Solda yalnız o uygulamanın değerleri görünür; alanın ipucu ne girileceğini anlatır.
3. Sağda **P kW · n2 1/min** başlığı, seçilen motor, tahvil ve çıkış momenti çıkar.
   **Hesap ayrıntıları ve rapor** tablosunda özellik, değer ve birim ayrı sütunlardadır.
   Örneğin 1 234,500 N ifadesinde boşluk binlikleri, virgül ondalıkları ayırır.
   Kopyalama ve CSV çıktısında birim alan adının yanında kalır.
   **Formüller** bölümünde simgelerin kısa açıklamaları bulunur.
4. *Motor ve fren* bölümünde motor devri (1400/2800/900), motor gücü ve (vinç ile
   yürütmede) fren momenti ile frenleme biçimi elle seçilebilir.
5. *Hareketli şemalar* kutusu tüm animasyonu kapatır; seçim ve uygulama hatırlanır.

**Canlı şema** örnek bir makine düzenini gösterir. Hareketin hızı ve çevrim süresi
temsilîdir. Hesaplanan değerleri tablodan okuyun. Örneğin çizimdeki iki kollu vinçte
yük bir metre yükselirken tambur iki metre halat sarar. Yürütmede ve vinçte
kırmızı işaret frenin devreye girdiğini gösterir. Tel ve sac inceldikçe üzerlerindeki
işaretler birbirinden uzaklaşır ve daha hızlı ilerler.

## Ortak hesaplar

- Motor: gereken gücü karşılayan en küçük standart güç, 0,18–37 kW. Üstünde uyarı
  verilir, motor seçilmez.
- Çıkış momenti **M2 = 9550·P/n2**, tahvil **i = ns/n2**.
- Doğrusal hareketin motora indirgenmiş ataleti **J·n² = 91,19·m·v²**.
- Kalkış (fren yok): **ta = (Jm + Jx/η)·ns / (9,55·(Mk − Ml))**, Mk = kmot·Mn.
  3 s üstünde uyarı verilir.
- Atalet faktörü **Fi = Jx/Jm**: U (düzgün) < 0,25 ≤ M (orta darbeli) < 3 ≤ H
  (darbeli). Fi ≥ 10 servis faktörü tablolarının dışıdır; uyarı verilir.
- Frenli tahrik (vinç, yürütme): Jt = 1,2·Jm + Jb.
  - Kalkış: **ta = (Jt + Jx/η)·n0 / (9,55·(Mk − Ml)) + t3**
  - Duruş: fren kapanırken (tf: normal frenlemede t1, ani frenlemede t2) devir
    **Δn = 9,55·Ml·η²·tf/(Jt + Jx·η)** kadar düşer, ardından
    **tb = (Jt + Jx·η)·(n0 − Δn)/(9,55·(Mb + Ml·η²)) + tf**.
  - İnişte (vinç) ya da yük aracı sürüklediğinde motor 1,1·ns devrinde döner; yük
    momenti frene karşı çalışır.
  - Fren Mb < 2·Ml ise büyük, Mb > 4·Ml ise (daha küçüğü uygunsa) küçük fren önerilir.

## Uygulamalar

### Konveyör

Bantlı ya da zincirli konveyörün parça ve dökme yük için tahrik gücü.

Yük kütlesi: parça m′ = mp/L·⌊L/a + 1⌋, dökme m′ = Q·1000/(3600·V) kg/m  
Makaralı: F = c·(2mb + m′)·L·g·cos α·2/dm·(μ·dy/2 + f) + m′·g·L·sin α  
Kayan bant: F = c·(2mb + m′)·L·g·cos α·μ + m′·g·L·sin α  
Zincir: F = c·m′·L·g·cos α·μ + m′·g·L·sin α  
P = F·V/1000·S/η, n = 60 000·V/(π·D)·i  
Kapasite: A = ¼(lm + (b−lm)cos λ)²·tan β + ½(lm + ½(b−lm)cos λ)(b−lm)sin λ, Q = φ·k·V·A·γ·360

*Kabul:* Yük bant boyunca düzgün dağılmış kabul edilir. Tamburların ve makaraların ataleti yalnız kalkış süresine girer. Dökme yük kapasitesi eğimde malzeme kaymasıyla azaltılır.

### Kovalı elevatör

Dikey kovalı elevatörün kaldırma, doldurma ve sürtünme gücü.

Kepçeden kapasite: Q = m·φ·v/a·3,6 (m = kepçedeki malzeme kütlesi)  
Doldurma gücü: Pd = k·K·Q/3,6 W (k: a/(L·v), K: malzeme sınıfı ve hız)  
Sürtünme gücü: Ps = h·g·0,07·(Q/3,6 + (2w + 2Fg/(h·g))·v) W  
Kaldırma gücü: Pk = Q/3,6·g·h W  
P = (Pd + Ps + Pk)·S/(1000·η), kalkış için ≈ 1,5·P

*Kabul:* Doldurma direnci malzeme sınıfına ve hıza göre tablodan alınır; tablo sonunda doğrusal uzatılır. Kalkışta motor yaklaşık 1,5 kat güç ister.

### Helezon götürücü

Helezonlu taşıyıcının kapasitesi, devri ve tahrik gücü.

Kapasite: Q = 60·π·D²/4·S·n·φ·γ·c / g t/h (c: eğim katsayısı)  
Güç: P = Q·g·L/3670·(w + sin β)·S/η (w: malzeme hareket direnci)  
Önerilen devir eğimle doğrusal: n = (n90 − n0)/90·β + n0

*Kabul:* Taneler helezon ile gövde arasında sıkışmayacak kadar küçük kabul edilir. Önerilen devir çapa, eğime ve malzemenin ağırlığına göre tablo değerlerinden okunur.

### Döner tabla

Eksenel yataklı ya da destek tekerli döner tablanın tahrik gücü.

Atalet: J = ½·mt·(d1/2000)² + k·ml·(dl/2000)² (k = 0,5 merkezde, 1 merkez dışında)  
Hızlanma gücü: Pa = J·nt² / (91 200·ta)·S/η  
Eksenel yatak: M = (ml+mt)·g·μ·d4/2000, Ps = M·nt/9550·S/η  
Destek tekeri: F = (ml+mt)·g·(2/d7·(μ·d8/2 + f) + 0,005), Ps = F·π·d9·nt/60 000·S/η  
P = Ps + Pa

*Kabul:* Hızlanma gücü sabit ivmeyle tam devre çıkış için alınır. Tekerli tablada güç tekerlerin dolaştığı çaptaki hızla hesaplanır; tahrik yeri yalnız devri değiştirir.

### Döner silindir

Tekerler üzerinde dönen tambur ve fırınların tahrik gücü.

Yuvarlanma: M1 = (mc+ml)·g/cos(β/2)·(f + ff)/1000 (yalnız tekerden tahrik)  
Yatak: M2 = (mc+ml)·g/cos(β/2)·μ·d2/2000  
Yük devrilme momenti: M3 = ml·D/2000·c (tekerden tahrikte ×d1/D)  
P = (M1+M2+M3)·n1/9550·S/η, n1 = n·D/d1 (tekerden) ya da n

*Kabul:* Kısmi dolu silindirde yükün kayma açısı doluluk tablosundaki katsayıyla alınır. Pürüzlü yüzeyde tanelerin üzerinden geçme direnci teker çapına göre eklenir.

### Halatlı kaldırıcı

Tamburlu vinçte kaldırma gücü, fren seçimi, kalkış ve duruş.

F = m·g/k, M = F·D/2, n = 60 000·V/(π·D)·k  
P = M·n/9550·S/(η·ηd), fren Mb ≥ 2·P·9550/ns  
İnişte yük motoru 1,1·ns devrine çıkarır; frenleme yük yönünde olur.

*Kabul:* Kanca bloğu ve halat kütlesi yük kütlesine eklenmelidir. İniş hareketinde motor jeneratör çalışır.

### Yürütme (araba, kren)

Raylı araba ve kren yürütmesinde güç, fren, kalkış ve duruş.

Teker momenti: M = m·g·(cos α·f·c + sin α·Dt/2) + yatak + flanş + rüzgâr  
Yatak: m·g·μ·dm/2, flanş: m·g·0,005·Dt/2, rüzgâr: Cw·ρ·V²/2·A·Dt/2  
P = M·n/9550·S/η; halatta ×D/(Dt·k), %2 kayıp/donam; kremayerde ×D/Dt

*Kabul:* Aşağı yönde eğim momenti işaret değiştirir; negatif güç yükün aracı sürüklediğini gösterir.

### Vidalı kaldırıcı

Trapez ya da kare dişli vidayla yük kaldırmada güç ve devir.

α = atan(s·z/(π·d2)), ρ = atan(μ/cos(β/2)) (düz profilde atan μ)  
M = m·g·d2/2·tan(α+ρ), n = v/(s·z)  
P = M·n/9550·S/η

*Kabul:* Eksenel yatak sürtünmesi ihmal edilir; gerekirse emniyet katsayısıyla karşılayın.

### Sıvı karıştırıcı

Türbin ve pervane karıştırıcıların güç tahmini.

Reynolds sayısı: Re = Da²·n·ρ/μ (n 1/s)  
Güç sayısı Np: karıştırıcı tipine ve Re değerine göre tablodan  
P = Np·ρ·n³·Da⁵·S/η  
Newtonyen olmayan sıvı: μ = a·(11·n/60)^b (Metzner–Otto kayma hızı)

*Kabul:* Bölme levhalı, karıştırıcı çapı kadar sıvı yüksekliği olan silindirik kazan kabul edilir. Sonuç bir tahmindir.

### Soğuk tel çekme

Tek matristen tel çekmede çekme kuvveti ve tambur gücü.

Şekil değiştirme: φ = ln(A0/A1), akma: σf = Rm·φ^0,3/1,3·g  
Temas boyu: L = (d0−d1)/(2·sin α), Q = 0,88 + 0,12·h/L  
F = σf·(1 + 0,05/tan α)·Q·φ·A1, P = F·v·S/η

*Kabul:* Sürtünme katsayısı yağlı matris için 0,05 alınır. Teldeki gerilme çekme dayanımını aşıyorsa paso daralmasını küçültün.

### Soğuk haddeleme

İki merdaneli soğuk sac haddelemede merdane kuvveti ve güç.

Temas boyu: L = √(D/2·(h0−h1)), h = (h0+h1)/2  
h/L ≥ 1: Q = 0,3·h/L + 0,7; değilse Q = h/(0,08·L)·(e^(0,08·L/h) − 1)  
F = 1,15·L·b·Q·σf, P = F·L·2v/D·S/η

*Kabul:* Sürtünme katsayısı 0,08 alınır. Güç iki merdanenin toplamıdır.

## Kaynakta düzeltilen hatalar

Uygulama hesaplarında:

- Döner tablada eksenel yatak momenti yük kütlesini sıfır alıyordu; tabla ve yük
  kütlesinin toplamı kullanılır.
- Kovalı elevatör doldurma tablosunda 3. sınıf, 2,2 m/s değeri 295 yazılmış; komşu
  değerlerle (175, 220) uyumlu olan 195 alınır.
- 1400 1/min, 1,1 kW motorun ataleti 0,00017 yazılmış; seriyle uyumlu 0,0017 alınır.
- 4,5 ve 8 Nm frenlerin tepki süresi 0,001 ve 0,0015 s yazılmış; fren üreticisinin
  süre tablosundaki 0,01 ve 0,015 s alınır.
- Fren hesabında η² yerine bit düzeyinde XOR (`ef ^ 2`) kullanılmış; η² alınır.
- İniş duruş yolunda işlem önceliği hatası vardı; bölme 1,1·ns ile yapılır.
- Oktanın yoğunluğu ve viskozitesi düzeltildi (703 kg/m³, 0,54 mPa·s).
- Dökme yük kapasite denetiminde ara değer sıfırlandığı için kontrol hiç çalışmıyordu;
  kapasite her zaman hesaplanır ve istenen değerden küçükse uyarı verilir.

Formül tablolarındaki örneklerde (sayfa numaraları PDF'e göre):

- s. 17: kalkış süresi 2,42 s basılmış; kendi değerleriyle 2,95 s çıkar.
- s. 20: kuvvet F_Q ara değeri formülle tutmuyor.
- s. 28: duruş yolu 4,6 / 7,2 mm basılmış; kendi değerleriyle 5,29 / 9,54 mm çıkar.
  İniş duruş süresine kapama süresi t2 eklenmemiş.
- s. 29: dolu silindir atalet sabiti "98" basılmış, doğrusu π/32; yük momenti
  0,30 yerine 0,278.

Bilinçli farklar:

- Fren süreleri: formül tabloları açma süresini (t1) kalkışa, kapama süresini (t2)
  duruşa ekler. Uygulama hesapları ise tepki süresini (t3) kalkışa, frenleme biçimine
  göre t1 ya da t2'yi duruşa ekler. Uygulamada ikinci yol izlendi.
- Makaralı konveyör örneğinde eğim bileşeni bantla birlikte toplam kütleye
  uygulanır ve cos α alınmaz (4,85 kW). Burada eğim yalnız yüke uygulanır, sürtünme
  cos α ile çarpılır; sonuç ≈ 4,63 kW.
- Kayan plastik bant örneğinde hattaki parça sayısı ⌊L/a + 1⌋ alındığından sonuç
  8,46 kW çıkar (basılı 8,3 kW).

## Testler

`modules/power_drive/tests/test_power_drive.py` formül tablolarındaki çözümlü
örnekleri (yürütme, makaralı ve kayan bant, vidalı kaldırıcı, vinç ve vinç fren
dinamiği), her uygulamanın varsayılan değerlerini ve hatalı girişleri sınar.
`test_power_drive_ui.py` kart seçimini, alanların gizlenmesini, animasyon
anahtarını ve şemaların iki temada çizilmesini sınar.
