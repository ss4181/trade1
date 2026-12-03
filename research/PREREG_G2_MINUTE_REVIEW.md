# G2 dakika çözünürlüğü ve kişisel hedef karşılaştırması — 2026-10-01

Bu protokol sonuçları görmeden yazıldı. Kullanılan eski A/B/C dönemleri daha
önce incelendi: **keşif/ölçüm denetimi; yeni OOS değil**. Canlı eşikleri değiştirmez.

## Sabit deney

- Olaylar: mevcut `search_outcomes.jsonl` ve `confirm_outcomes.jsonl` içindeki
  `fade_long_l1_up_d60_e2` üyeleri. Olay/sözleşme kimliği ve A/B/C ayrımı korunur.
  Coinalyze tarihsel OI ile Binance canlı OI snapshot'ları farklı kaynaklardır.
- Koşul hâlâ saatliktir. Giriş kapanış+60 dakika; Binance USD-M sözleşmesinin
  o andaki 1dk açılışı, azami 24 saat; stop %2. Bildirim 5 dakika önce gelse
  de 55. dakikada giriş varsayılmaz. Fiyat yüzdeleri kaldıraçlı ROI değildir.
- Birincil karşılaştırma: TP %3 / SL %2, 1dk ve aynı dakikalardan üretilen 5dk
  OHLC. Aynı olaylar, aynı fiyat kaynağı ve aynı açılış; fark yalnız çözünürlük.
- İkincil: TP %2 / SL %2; hem 1dk hem 5dk. Başka hedef/stop taraması yok.
- İkincil betimleme: stopsuz 24 saatte %2/%3/%5/%10 dokunması, ilk dokunmadan
  önceki düşüş ve tam 24 saatlik MFE/MAE. Stop sonrası hareketler de dahil;
  bunlar TP/SL stratejisinin kazanma oranı değildir.
- Aynı mumda iki bariyer: muhafazakâr stop önce; iyimser hedef önce sınırı da
  ayrı sayılır. 1dk OHLC bile mum içi sırayı kesinleştirmez. Stop altı açılış
  açılış fiyatından çıkış; hedef üstü açılışta hedef fiyatı kullanılır.
- Ücret+spread+kayma varsayımı toplam 20 bp, hassasiyet 40 bp. Fonlama
  `not_modeled`; eski net20_low ile birebir karşılaştırma yapılmaz. Emir defteri,
  Hyperliquid ALO dolumu/kaçan emirler bu veriyle test edilemez.
- Tam 1440 ardışık geçerli dakika gerekir; boşluk/bozuk veri `unavailable`,
  henüz 24 saati dolmayan olay `pending`. Eksikler başarı veya kayıp sayılmaz.
- Her grubun N, ayrı sinyal günü, TP/SL/timeout, ortalama/medyan getiri,
  maliyet sonrası pozitif sonuç oranı raporlanır. Eşleştirilmiş TP2–TP3 ve
  1dk–5dk farkları aynı olaylarda hesaplanır. 7 takvim günlük bloklarla 2000
  bootstrap tekrarı (seed sabit), yalnız en az 30 olay ve 28 ayrı gün varsa;
  aralık keşifseldir, gelecek başarı olasılığı değildir.

## Sonraki karar

Eski dönemde daha çok hedefe dokunmak canlı hedefi değiştirmeye yetmez.
TP2 adayı için stop ve masraf sonrası beklenen getiri, sol kuyruk, örnek
sayısı ve farklı günlerde tutarlılık birlikte değerlendirilecek. Bir aday
seçilecekse yeni gelecek dönem başlamadan dondurulup ileriye dönük ölçülecek.
Gerçek saatlik koşulu 1dk koşula çevirmek veya girişten önce güç filtresi
eklemek ayrı bir deneydir. Bu test bunların etkisini iddia etmez.

## Kullanım

Önce `--plan-only`: olay/hash ve kaç sözleşme-gün gerektiğini, sonuç hesaplamadan
gösterir. Sonra `--download` ile resmi günlük ZIP+CHECKSUM dosyaları alınır;
parametre verilmezse yalnız yerel önbellek kullanılır. Bot/Telegram import edilmez.

```bash
python research/eval_g2_minutes.py --search research/data/coinalyze/search-2026-09-14 --plan-only
python research/eval_g2_minutes.py --search research/data/coinalyze/search-2026-09-14 --download
```

Kaynak: https://github.com/binance/binance-public-data

