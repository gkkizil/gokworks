# GOKWORKS geliştirme hedefi · ilerleme kaydı

Kaynak: `gelistirme-hedefi.md` (sac ve profil hattında elle yeniden girilen
bilgiyi azaltma). Her madde ayrı commit dizisi olarak `agent/claude` dalında
ilerler; dal, `agent-integration` iş akışıyla main'e otomatik birleşir.

Test ortamı: Windows, `../gokworks/.venv`, `QT_QPA_PLATFORM=offscreen`,
`pytest --timeout=120`. Bilinen ortam hatası:
`test_native_windows_navigation_preserves_the_main_window_handle` (eski kodda da düşer).

## S1 · Takım ve yedek adedi — bitti
- Dal / PR: `agent/claude`
- Plan: ortak hesap `shared/order_quantity.py` (`OrderQuantity`):
  toplam = ⌈adet × takım × (1 + %yedek/100)⌉ + sabit yedek. Kesirli hesap
  (`Fraction`) yuvarlama hatası vermez. Üç sayfa aynı hesabı kullanır.
- Değişen dosyalar:
  - `shared/order_quantity.py` (yeni), `tests/test_order_quantity.py` (yeni)
  - DXF/DWG: `inventory.py` (`plan_destinations(order=)`), `exporter.py`
    (`export_parts`/`export_selection` `order=`), `table.py` (Montaj adedi +
    Toplam adet sütunu), `ui.py` (Takım adedi, Yedek · %, Yedek · adet; CSV'de
    Toplam adet). Ayarlar kalıcıdır (`dxf_dwg_order_*`).
  - Nesting: `models.py` (`Project.order`, `Part.base_quantity`, `ordered`,
    `apply_order`), `storage.py` (takım/yedek kullanılırsa biçim sürümü 2; eski
    sürüm 1 dosyaları okunur ve kullanılmıyorsa sürüm 1 yazılır),
    `ui.py` (Takım / yedek… düğmesi, Toplam sütunu), `workspace_models.py`.
  - Profil kesim: `models.py` (`Project.sets/spare_percent/spare_fixed`,
    `total`), `optimizer.py`, `cutlist.py`, `storage.py` (sürüm 2 kuralı aynı),
    `ui.py` (Takım ve yedek alanları, Toplam sütunu).
- Testler: `tests/test_order_quantity.py` 5, DXF 490 geçti (+3 yeni),
  profil kesim 173 geçti (+4 yeni), Nesting yeni testleri 4 geçti.
- Uygulanan varsayılanlar: Yedek iki alan (yüzde ve sabit adet), sonuç yukarı
  yuvarlanır, varsayılan 0 — **varsayılan, kullanıcı onayı bekliyor**.
- Davranış notları: Nesting'de "Adet" talep adedi olarak kalır, yerleşim
  "Toplam" ile yapılır. DXF dosya adındaki adet toplam adettir; aynı dosyalar
  Nesting'e alınırken Nesting'de ayrıca takım girilirse ikinci kez çarpılır.
- Canlı SolidWorks doğrulaması: gerekmez (adlandırma COM'dan bağımsız).
