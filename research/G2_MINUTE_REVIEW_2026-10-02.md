# G2: 1 dakikalık test ve kişisel hedef değerlendirmesi

**Sonuç:** Bu örneklemde 1dk çözünürlük hedef–stop başarısını artırmadı.
TP'yi %3'ten %2'ye indirmek hedefe ulaşma oranını yükseltti, ortalama getiriyi
yükseltmedi. Canlı G2 hedefini değiştirmek için yeterli kanıt yok.

## Veri ve sınırlar

- Önceden seçilmiş `fade_long_l1_up_d60_e2`: **252 olay, 67 sözleşme, 66 ayrı
  sinyal günü**, 2 Temmuz–11 Eylül 2026. A=97, B=84, C=71.
- Resmi Binance USD-M arşivinden **460 günlük 1dk ZIP** ve CHECKSUM indirildi;
  252 olayın tamamında 24 saatlik ardışık dakika verisi var. Eksik/bekleyen yok.
- Saatlik sinyal koşulu korunuyor; giriş sinyal kapanışından 60 dakika sonraki
  açılış. Stop %2, azami 24 saat. 5 dakika erken bildirim, erken giriş sayılmadı.
- Karşılaştırmadaki 5dk OHLC aynı 1dk veriden üretildi. Ayrıca eski bağımsız
  5dk arşiviyle 72.576 olay-mum karşılaştırıldı: 30 OHLC farkı bulundu;
  **TP2 veya TP3 için sonuç sınıfını/getiriyi değiştiren olay yok**. Farklar
  saklandı; fiyat serilerinin tamamen birebir olduğu iddia edilmiyor.
- 20 bp = toplam %0,20 ücret/spread/kayma varsayımı; 40 bp hassasiyetidir.
  **Funding modellenmedi.** Getiriler fiyat senaryosudur; Hyperliquid ALO dolumu,
  kaçan emir veya kaldıraçlı hesap ROI'si değildir.
- A/B/C geçmişte görülmüş verilerdir; C dahil **yeni OOS yok**. Tarihsel
  Coinalyze OI ile canlı Binance OI snapshot'ları aynı kaynak değildir.

## Hedefe stoptan önce ulaşma

| Ölçüm | Hedef / stop | Hedef önce | Stop | Süre sonu | Ortalama, %0,20 maliyet | Ortalama, %0,40 maliyet |
|---|---|---:|---:|---:|---:|---:|
| 1dk | %3 / %2 | 103/252 · %40,87 | 127 | 22 | +%0,059 | −%0,141 |
| 5dk | %3 / %2 | 103/252 · %40,87 | 127 | 22 | +%0,059 | −%0,141 |
| 1dk | %2 / %2 | 137/252 · %54,37 | 106 | 9 | +%0,049 | −%0,151 |
| 5dk | %2 / %2 | 137/252 · %54,37 | 106 | 9 | +%0,049 | −%0,151 |

Bu dört hesapta aynı mum içinde TP+SL belirsizliği yoktu. Dolayısıyla
dakikalık çözünürlük bu geniş bariyerlerde kazanma/kaybetme sırasını değiştirmedi.
Dokunma zamanı daha hassas ölçüldü. Hedefe stoptan önce ulaşan olaylarda medyan
süre TP2 için 160 dakika, TP3 için 285 dakika. Bu örneklem birkaç dakikalık
scalping başarısını göstermiyor.

TP2 daha çok küçük kazanç üretiyor; TP3'teki kazançlardan ise daha erken çıkıyor.
Ortalama TP2–TP3 farkı **−0,01035 yüzde puan**. Aynı olayların 7 takvim günlük
bloklarıyla hesaplanan keşifsel %95 bootstrap aralığı **[−0,12956; +0,12667]**;
TP2 üstünlüğünü göstermiyor. 20 bp varsayımında medyan TP3 sonucu −%2,20,
TP2 sonucu +%1,80 olsa da ortalama aynı yönde iyileşmiyor.

## Dönem tutarlılığı

| Eski dönem | Olay / gün | TP3 ortalama (%0,20 maliyet) | TP2 ortalama (%0,20 maliyet) |
|---|---:|---:|---:|
| A | 97 / 23 | +%0,008 | −%0,116 |
| B | 84 / 21 | +%0,230 | +%0,165 |
| C | 71 / 22 | −%0,073 | +%0,136 |

C'de TP2 daha iyi görünürken A ve B'de daha kötü. C'yi seçip tüm geleceğe
genellemek uygun değil. Her alt dönem 28 ayrı sinyal gününden az olduğundan
protokol gereği alt dönem bootstrap aralığı verilmedi.

## Kişisel hedef: stop dikkate alınmadan 24 saatte dokunma

| Fiyat hedefi | Dokunan / toplam | Oran | Dokunanlarda medyan süre | Dokunanlarda hedef öncesi düşüş medyanı* |
|---|---:|---:|---:|---:|
| +%2 | 185/252 | %73,41 | 225 dk | −%0,94 |
| +%3 | 150/252 | %59,52 | 352,5 dk | −%1,24 |
| +%5 | 96/252 | %38,10 | 542 dk | −%1,28 |
| +%10 | 40/252 | %15,87 | 580 dk | −%1,49 |

\* İlk dokunma dakikasının tüm düşük fiyatı dahil; dakikanın içindeki sıra
bilinmediğinden hedef öncesi düşüş muhafazakâr bir ölçüdür. Süre ve düşüş
medyanları yalnız hedefe dokunanları kapsar. Stop uygulanırsa bazıları daha
önce kapanır: örneğin %2'ye dokunma %73,41 iken %2 stop öncesi ulaşma %54,37.

Tüm 252 olayda 24 saatin en yüksek yükselişinin medyanı **+%3,71**, en büyük
düşüşün medyanı **−%2,62**. En kötü olayın 24 saat içi düşüşü **−%58,57**;
bu, sabit %2 stop senaryosunun gerçekleşmiş zararı değildir. Stopsuz dokunmayı
kazanç oranı saymak, hedefe kadar taşınan riski görünmez kılar.

## Karar ve sonraki test

Kişisel %2 hedefi ayrı izlenebilir; G2'nin TP3/SL2 ölçümünü bununla değiştirmiyoruz.
Panoda/raporda hedef dokunması ile stop öncesi başarı ayrı okunmalı. Yüksek
masraf senaryosunda iki hedefin de ortalaması negatif; canlı hedef değişikliği
veya kârlılık iddiası bu sonuçla desteklenmiyor.

İyileştirme için sonraki soru, giriş öncesi taze fiyat/OI ve yalnız kapanmış
1dk mumlarla tanımlanacak bir doğrulamanın katkısıdır. Bu araştırma o filtreyi
test etmedi; bir aday kural sonuç görülmeden dondurulup yeni dönem üzerinde,
mevcut G2 ile aynı olaylarda karşılaştırılmalı. Bu turdan yeni eşik seçilmedi.

## Tekrar üretim ve doğrulama

- Protokol: [PREREG_G2_MINUTE_REVIEW.md](PREREG_G2_MINUTE_REVIEW.md).
- Analiz: [eval_g2_minutes.py](eval_g2_minutes.py).
- Bağımsız fiyat denetimi: [audit_g2_minute_prices.py](audit_g2_minute_prices.py).
- 8 odaklı test geçti: sıralama, 1dk belirsizlik, stop altı açılış, süre sonu,
  eksik/bekleyen veri, giriş öncesi verinin dışlanması, checksum, kimlik/tekilleştirme.
- Yerel ham sonuçlar: `research/data/g2-minute-review-2026-10-01/` içindeki
  `plan.json`, `events.jsonl`, `outcomes.jsonl`, `report.json`, `price_audit.json`.
  Bu klasör Git'e eklenmez. Bot ve Telegram ayarları bu araştırmada değiştirilmedi.
- `report.json` SHA-256:
  `0cbb15b9577d448697c460696215e544f710634fb79cce40e37f74ebf5f3d6f3`.
- `outcomes.jsonl` SHA-256:
  `ff073b7c63b5ff1584445faed0633c45c380df2323178b8e0ab92db37dc83408`.

Kaynak dosyalar bu bilgisayarda önceki çalışma klasöründedir:

```powershell
.\.venv\Scripts\python.exe research/eval_g2_minutes.py --search C:/Users/serha/.codex/worktrees/7270/trade1/research/data/coinalyze/search-2026-09-14
.\.venv\Scripts\python.exe research/audit_g2_minute_prices.py --review research/data/g2-minute-review-2026-10-01 --prices-5m C:/Users/serha/.codex/worktrees/7270/trade1/research/data/coinalyze/study-2026-09-13
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_g2_minutes.py
```

İlk analiz indirmeleri `--download` ile yapıldı; yukarıdaki tekrar yalnız
önbelleği kullanır. Başka bilgisayarda ham olay arşivi ve fiyat önbelleği veya
indirme izni gerekir. Resmi veri biçimi ve checksum:
[Binance public data](https://github.com/binance/binance-public-data).
