# Uzun geçmiş ve giriş teyidi — 2026-10-03 ön kaydı

Amaç daha çok bildirim değil, maliyet sonrası tekrarlanabilir avantajdır.
"Mükemmel sonuç" veya geleceğe ait kesin başarı olasılığı vaat edilmez.

## Canlı G1 ölçüm düzeltmesi

Saatlik sıralama/koşullar, eşikler, evren ve cooldown aynen korunur. Koşul
teyidinden sonra USD-M best ask alınır (30 saniyeden eski / gelecekteki /
ters book reddedilir). Ask bir dolum değildir. Kotasyon alınamazsa olay yine
bildirilir ama yeni hedef ölçümüne katılmaz. G1 config v3, hedef ölçümü
`signal-reference-touch-1m-v2`; eski 5m olaylar geriye dönük yeniden yazılmaz.

İlk tam dakika, **doğrulanmış teslimden** sonra başlar. Teslimin gerçekleştiği
kısmi dakika bilinmiyor; başarı sayılmaz. Süre teslimden hesaplanır. Hedef
mumunun tam high/low aralığı muhafazakâr MAE'ye dahildir. Bunlar TP/SL kârı
değil, sinyal fiyatı dokunmalarıdır. Mum verisi 1m olsa da güncelleme mevcut
bot taraması sırasında yapılır; 1 saniyelik bildirim gecikmesi vaat edilmez.

G1 için aynı olayda yalnız araştırma amaçlı beş sabit giriş kaydedilir:
ilk tam 1m open; 5m bekleme; 15m bekleme; ilk 5 tam dakika sonunda close >
ilk dakika open ise sonraki 1m open; aynı koşulla 15m teyit. TP3/SL2,
aynı mumda stop önce; bütün seçeneklerin bitişi sinyalin mevcut 4h ufkudur.
20/40bp toplam maliyet, funding `not_modeled`. No-entry olayları da saklanır.
Bu alanlar bildirimleri filtrelemez veya emir üretmez. En az 90 ileri gün,
30 olgun olay ve 28 ayrı olay günü dolmadan canlı filtreye dönüştürülmez.

## Uzun tarihsel AMD/POC kontrolü

Önceki AMD/POC baseline aynen kalır; parametre taraması yok. core30 aynı
kontrat eşlemesi (1000PEPEUSDT dahil), 2021-10-01–2026-10-01 UTC, resmi
aylık USD-M 5m ZIP + CHECKSUM. 5m, 15m ve 1h ayrı aynı kuralla değerlendirilir.
15m/1h yalnız eksiksiz alt mum gruplarından türetilir; gap doldurulmaz.
Eksik aylarda 404 ayrı, API/ağ hatası ayrı kayıt; başarısız veri varsa tam
çalışma sayılmaz. Sembol geçmişi gerçek ilk mevcut mumdan başlar.

2021-10–2024-06 uzun geçmiş kontrolü, 2024-07–2026-06 **önceden görülmüş**
dönem, 2026-07–2026-09 yeni AMD kronolojik kontrolü. Örnekler çıkış ve 24h
fiyat yolu sınırından taşıyorsa ilgili sonuç pending olarak ayrılır; gelecekteki
veriler önceki bölüme sızamaz. Takvim yılı ve önceki kapanmış BTC gününün
SMA200 üstü/altı rejimi ayrıca raporlanır; ilk 200 güne etiket uydurulmaz.

LONG/SHORT, 2R stop-first ve %2/%3/%5/%10 fiyat dokunmaları ayrı sunulur.
20/40bp toplam maliyet ve haftalık blok bootstrap CI; funding `not_modeled`.
BTC/ETH spot 1d arşivi 2017-01–2026-09 yoklanır; resmi dosyanın olmadığı
2017 ilk ayları reddedilmez, availability olarak saklanır. Binance üzerinde
olmayan 10 yıllık geçmiş iddia edilmez, farklı borsa fiyatı sessizce eklenmez.

Evren bugün bilinen core30'dur: listeleme zamanı/gap audit yapılması delist
survivorship yanlılığını ortadan kaldırmaz. "Tüm eski listeli coinler" testi
değildir. G1 OI/long-short koşulları yalnız OHLCV'den üretilemez; AMD sonucu
G1 veya diğer mevcut stratejilerin başarı oranı yerine kullanılmaz.

## Canlıya geçiş

Negatif tarihsel baseline yalnız daha uzun veriyle optimize edilerek kurtarılmaz.
Yeni aday bildirim/emir üretmez. Pozitif sonuç varsa da maliyet stresinde,
rejimlerde, bağımsız haftalarda ve ileri dondurulmuş gözlemde doğrulanmadan
etkinleştirilmez. Kod bu çalışma sonunda kendiliğinden eşik/TP/SL değiştirmez.
