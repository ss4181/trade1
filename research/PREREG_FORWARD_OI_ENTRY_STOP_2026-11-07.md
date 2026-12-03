# P0–P5/Q1 giriş ve stop takibi — sınırlı keşif, 7 Kasım 2026

Bu ikinci analizdir: aynı veri daha önce hedef/stop araştırmasında görülmüştür.
Takvim ayrımı yeni veya dokunulmamış OOS üretmez. Bu sözleşme yeni giriş
karşılaştırmaları hesaplanmadan yazılmıştır; önceki sonuçlara bakılmadığı iddia edilmez.
Canlı strateji, bildirim, evren veya cooldown değiştirilmez; bot import edilmez.

## Sabit girdiler

`forward-oi-review-2026-11-07/events.json` ve o çalışmanın hash kanıtlı resmi
Binance USD-M 5dk önbelleği. Aynı P0–P5/Q1 olayları, bağımsız coin başına 24 saat
cooldown. Yeni sembol, yeni filtre, hedef sıralaması veya yeni veri indirme yok.
Referans t0, özellik snapshot'ından sonraki tam saat; dört saat ortak son tarih.
Eksik tam fiyat yolu UNKNOWN, henüz bitmeyen pencere PENDING; kayıp/sıfır değil.

## Önceden sınırlanan 40 kol / kural

- Giriş: NOW; WAIT5; WAIT15; CONFIRM5; CONFIRM15.
- Teyit: ilk 1 veya 3 tam 5dk mumunun son kapanışı ilk açılıştan yüksek ise
  sonraki mum açılışı. Başka teyit veya geriye dönük optimum dakika seçimi yok.
  Teyitsiz olay NO_ENTRY, fırsat ortalamasında sıfır, işlem isabetinde hariç.
- TP %2 veya %3; SL %1, %1,5, %2 veya %3. Fiyat yüzdesi, kaldıraçlı ROI değil.
- Sabit TP/SL; iz süren veya kısmi çıkış bu yeni taramada yok.
- Aynı mumda TP/SL belirsizse stop önce. Stop altı açılışta açılış fiyatı;
  hedef üstü açılışta sadece hedef fiyatı. Eksik mumdan atlayarak giriş yok.
- Maliyet stresleri toplam 20 ve 40bp; funding `not_modeled`, gerçek net PnL değil.
  Gecikmiş kola ek dört saat verilmez.

## Seçim ve karşılaştırma

Tüm olayların ortak takvim aralığı (en erken t0–en geç t0+4s), UTC tam gün
sınırlarına yuvarlanarak %60 A / %20 B / %20 C. A/B sınırına taşan 4 saatlik
olaylar purge edilir. C yalnız daha önce görülmüş dönemde istikrar kontrolüdür.

Her kuralda adayın A'da en az 30, B'de en az 20 tamamlanmış girişi ve sırasıyla
14/10 giriş günü olmalı. İkisinde de fırsat başına net40 ortalaması pozitif
olmalı. Her ikisinde aynı olaylarda NOW/TP3/SL1.5 kontrolüne göre ortalama fark
pozitif olmalı. En yüksek `min(A net40/SL, B net40/SL)` aday seçilir; eşitlikte
etiket alfabetik. Stopu büyüterek kaybı gizlemek risk-normalizasyonuyla engellenir.
Seçim dosyası C istatistikleri hesaplanmadan yazılır. Geçen yoksa NO_CANDIDATE;
C'deki en iyi satır geriye dönük seçilmez. 40×7 deneme yapılan veri üzerinde
başarı ihtimali olarak sunulmaz.

Rapor tüm dönem ve A/B/C sayıları, giriş/girişsiz/eksik/purge, ortalama, medyan,
kötü kuyruk, risk biriminde ortalama, aynı olaylarda kontrol farkı, daha ucuz
giriş oranı, beklerken kaçan hedefler, kaçırılan kazanç ve atlanan kayıpları
gösterecek. Seçilen aday için gün-blok %95 belirsizlik, sembol/gün yoğunlaşması
ve en iyi üç olay çıkarılınca sonuç ayrıca verilecek.

Bu araştırma bildirim açma yetkisi oluşturmaz. Olumlu aday için yeni ileri
dönemde dondurulmuş protokol, yeterli gün/olay, maliyet ve veri kalitesi
doğrulaması gerekir. Önceki canlı G1 giriş / G1 çıkış / S1-S3-G2 protokolleri
ve erken inceleme kapıları aynen korunur; verileri bu P kurallarıyla karışmaz.
