# Uzun geçmiş, G1 giriş referansı ve kısa mum teyidi

3 Ekim 2026. Gerçekleşen kod/veri çalışmasının özeti. "Mükemmel", garantili
kâr veya kişisel yatırım önerisi değildir. İşlem açılmadı, strateji eşikleri
optimize edilmedi. Gemini/kullanıcı değişiklikleri korundu; GitHub push/deploy
yapılmadı. Yeni kod tablete aktarılıp yeniden başlatılmadan çalışmaz.

## Sonuç

**G1 fiyat/ölçüm hataları düzeltildi; AMD+POC yeni adayının canlıya alınması
reddedildi.** Daha uzun geçmiş ve daha küçük mum, başlangıç adayını kârlı
yapmadı. G1 için 5/15dk giriş seçenekleri umut veren ama küçük bir geçmiş
örneğine sahip; canlı filtre/emir değil, bundan sonraki olaylarda ayrı gölge
ölçüm olarak eklendi.

## 1. Gerçek veri kapsamı

- Binance resmi monthly USD-M 5m ZIP ve CHECKSUM: 30 core kontrat,
  2021-10-01–2026-10-01 UTC. PEPE, spot birimiyle değil **1000PEPEUSDT**
  kontratıyla ölçüldü. 15m/1h aynı 5m OHLCV'nin eksiksiz gruplarından türetildi.
- **14.586.447 adet 5m mum**, listeleme/arşiv başlangıcından itibaren mevcut
  veri. APT/ARB/OP/SUI/SEI/TIA/PEPE gibi yeni kontratlara 5 yıl uydurulmadı;
  INJ'nin ilk mevcut 5m arşivi de 2022'de başlıyor. İlk mevcut dosya,
  sözleşmenin gerçek ilk listeleme tarihi kanıtı değildir.
- BTC/ETH spot günlük: **2017-08-17–2026-09-30**, sembol başına 3.332 gün,
  yaklaşık **9,12 yıl**. Eksik Eylül aylık spot dosyaları resmi **daily** ZIP
  ve CHECKSUM ile tamamlandı. 10 yıllık Binance veri bulunduğu iddia edilmez.
- Toplam **1.947 doğrulanmış ZIP**, 586.662.183 ZIP baytı (~559,49 MiB).
  147 aylık HTTP404 ayrıca manifestte; listeleme öncesi/arşivde yok olan ay
  ile ağ hatası karıştırılmadı. Günlük tamamlamanın kaynakları da manifestte.
  **Ağ/parse/checksum hatası 0.**
- Sekiz kontratta (FIL, LTC, NEAR, SAND, SOL, TRX, XLM, XRP) iki iç fiyat
  boşluğu saptandı. Yapay mum üretilmedi: state reset, etkilenen açık fiyat
  yolları unavailable; eksik alt mum grubu 15m/1h'a çevrilmedi.
- Evren bugünkü core30 seçimidir; **survivorship yanlılığı hâlâ vardır**.
  Bu, delist edilmiş tüm tarihsel coinleri kapsayan tarafsız evren testi değildir.
- Kaynak/kalite manifesti ve Parquet SHA-256'ları sonuç JSON'unda tutulur.
  Ön kayıt SHA-256:
  `4a332836664b079437913d0ed42f885d9fd780a1959dca759d444a4ed27530d7`.

Ham veri/sonuçlar `research/data/extended-history-2026-10-03/` altında yerel,
git dışında. Yeni araştırma ZIP'leri PC'dedir; bu, tabletteki mevcut canlı OI
arşivi yedeğini değiştirmez veya ayrı bir PC felaket yedeği oluşturmaz.

## 2. AMD+POC: parametre değiştirmeden 5 yıllık kontrol

Önceki Rules/config aynen kullanıldı: kilitli birikim aralığı, likidite sweep'i,
sonraki kapanmış mum POC çaprazı, sonraki open giriş, sweep dışı sabit stop,
2R TP, aynı mumda stop önce. 20bp temel ve 40bp stres toplam maliyet;
funding **not_modeled** (sıfır kabul edilmiş/nihai gerçek PnL değildir).

Config SHA-256:
`bdd21c10689a49ec9375ad3e5ae3a8c669a6844cbeb46d0d09cbc691e80437a5`.

Üç kronolojik bölüm; sınır ötesine taşan açık sonuçlar pending olarak ayrıldı.
Son iki yıllık eski veri yeniden görülmüş olduğu için yeni OOS diye sunulmadı.
Temmuz–Eylül AMD için yeni kronolojik kontroldür; **canlı ileri OOS değildir**.
LONG ve SHORT ayrı JSON'da; aşağıdaki tabloda birleşik mekanizma gösterilir.

| Mum | Uzun geçmiş 2021-10–2024-06 N / ort. net40 | Görülmüş 2024-07–2026-06 N / ort. net40 | Yeni kontrol 2026-07–2026-09 N / ort. net40 |
|---|---:|---:|---:|
| 1h | 3.534 / −%0,3205 | 2.894 / −%0,3490 | 388 / −%0,4707 |
| 15m | 15.347 / −%0,4283 | 12.768 / −%0,3914 | 1.713 / −%0,5689 |
| 5m | 42.084 / −%0,3964 | 34.527 / −%0,4024 | 4.438 / −%0,4011 |

Yeni kontrolde temel 20bp maliyetle de ortalamalar negatiftir: 1h −%0,2707,
15m −%0,3689, 5m −%0,2011. 40bp ortalama için haftalık blok bootstrap %95 CI:
1h [−%0,9216, +%0,0077], 15m [−%0,7011, −%0,4457],
5m [−%0,4394, −%0,3580]. CI'lar seçime/daha önce denenmiş hipotezlere göre
düzeltilmiş geleceğe ait güven olasılığı değildir.

Başlangıçta ilgi çeken saatlik SHORT da yeni kontrolde N=183, ort. net40
−%0,5305 kaldı. Sonuca bakıp yön/TP/SL seçmedik. Yeni kontrolün önceki kapanmış
BTC spot günü SMA200 rejimine göre birleşik net40 ortalamaları:

| Mum | BULL N / ort. | BEAR N / ort. |
|---|---:|---:|
| 1h | 165 / −%0,4603 | 223 / −%0,4783 |
| 15m | 766 / −%0,7064 | 947 / −%0,4577 |
| 5m | 1.915 / −%0,4037 | 2.523 / −%0,3991 |

Bu nedenle "boğa filtresi ekleyince sorun çözüldü" denemez. 5m daha çok olay
üretmiş, daha başarılı/kârlı bir mekanizma üretmemiştir. **AMD canlı bildirim
veya otomatik emir modülü olarak açılmadı.** Başlangıç Pine dosyası aynı kalır;
TradingView derleyicisinde doğrulandığı iddia edilmez.

## 3. Kullanıcının hedefe dokunma ölçüsü ile stop-first sonucu farklı

AMD'nin yeni kontrolünde girişten sonraki bağımsız 24h fiyat yolu:

| Mum | Tam fiyat yolu N | %2 / %3 / %5 / %10 dokunma | TP2'ye ulaşanlarda medyan süre | TP2 öncesi medyan ters hareket |
|---|---:|---|---:|---:|
| 1h | 388 | %48,45 / %31,70 / %11,08 / %1,55 | 480 dk | −%0,79 |
| 15m | 1.698 | %48,17 / %32,10 / %15,02 / %3,71 | 442,5 dk | −%0,79 |
| 5m | 4.391 | %48,49 / %33,64 / %15,51 / %3,53 | 425 dk | −%0,75 |

Bu yollar simüle edilen 2R pozisyonun kapanmasından **sonra da** devam eder;
"hedefe dokundu" demek o pozisyonda kâr edildi demek değildir. Aynı mumun
tüm ters ekstremi MAE'ye dahildir; mum içi sırayı bildiğimiz iddia edilmez.
Bu tablo G1/S1/S2/S3 başarı oranı yerine kullanılamaz. Birkaç dakikalık
kullanıcı scalping hedefini de desteklemiyor.

## 4. G1 giriş fiyatı ve ilk dakikalar için uygulama

G1 karar fonksiyonu `evaluate_g1_snapshot` değişmedi. İlk-10 sıralaması,
fiyat/hacim/OI/L-S eşikleri, false→true ve 24h cooldown aynıdır.

1. Toplu ticker sadece sıralama ve açıkça işaretli fallback içindir.
2. Koşul teyidi sonrası ilgili kontratın best ask/bid ve borsa zamanı alınır.
   30sn'den eski, yanlış sembollü, gelecek/ters/geçersiz book kullanılmaz.
   İstek 5sn timeout/tek deneme; etkin 429 kapısında hemen vazgeçilir.
3. Telegram'da ask, **gönderimde** yaş/spread ve gerçek dolum olmadığı belirtilir.
   Taze book başarısızsa olay gizlenmez ama yeni hedef ölçümüne girmez.
   Teslim gecikmesi kotasyonu 30sn'den eski yaparsa da oran dışındadır.
4. Yeni G1 config v3, hedef ölçümü `signal-reference-touch-1m-v2`. Hedef/MFE/MAE
   ilk tam **teslim sonrası** 1dk mumdan başlar. İlk kısmi dakika ölçülemez.
   Hedef süresi teslimden hesaplanır; veri boşluğu başarısızlık sayılmaz.
5. Eski 5m kayıtlar değiştirilmedi; yeni olaylar gelince ayrı eski kart görünür.
   Rejim tablosu ve son-5 karne de ölçüm sürümlerini karıştırmaz. Karne eski
   kazananları getirip bilinmeyen yeni sonuçları doldurmaz.
6. Hedef alarmındaki "önce ters hareket" artık o hedefin kendi ilk dokunmasına
   kadar ölçülen MAE'dir; sonradan oluşan bütün-ufuk düşüşü yanlış yazılmaz.

Kanonik saatlik next-bar-open → ufuk kapanışı performansı ayrı kalır. Yeni
referans fiyatı **ask**, fiyat-takibi başlangıcı ise ilk tam dakikadır;
varsayımsal giriş alternatifleri o dakikanın **open**'ını kullanır. Bu üç
tanım tek bir "giriş fiyatı" değildir ve hiçbiri doğrulanmış gerçek dolum değildir.
1m ölçüm, alarmın her dakika/anında gönderileceği anlamına gelmez; mevcut
bot tarama/güncelleme sıklığı korunmuştur.

## 5. G1 kısa mum girişleri: neden hemen canlı filtre yapmadık?

Mevcut doğrulanmış son-20 G1 olayının **aynı eski 1m cache**'i, yeni sabit
giriş kurallarıyla tekrar ölçüldü. 19 olgun / 1 pending, **8 ayrı gün**, 7,3 gün
span. Eski sinyal kotasyonuna taze ask etiketi takılmadı; open proxy kullanıldı.
Sonuçlara daha önce bakılmıştır; bu **retrospektif tanı**, yeni OOS değildir.

TP3/SL2, ilk tam dakika temel alınır; bütün seçenekler teslim+4h'de biter.
Teyit, ilk 5/15 tamamlanmış dakikanın son close'u > ilk open koşuludur;
giriş kararın **sonraki** dakika open'ı. Karar giriş mumunun high/low'una bakmaz.

| Giriş | Girilen / 19 fırsat | TP / SL | Ort. net40 / gözlenen fırsat (funding hariç) |
|---|---:|---:|---:|
| İlk tam dakika | 19 | 9 / 10 | −%0,0316 |
| 5dk bekleme | 19 | 11 / 8 | +%0,4947 |
| 15dk bekleme | 19 | 12 / 7 | +%0,7579 |
| 5dk teyit | 7; 12 no-entry | 5 / 2 | +%0,4316 |
| 15dk teyit | 7; 12 no-entry | 5 / 2 | +%0,4316 |

No-entry fırsatında emir/ücret/getiri yoktur; fırsat başına ortalamada sıfır
katkı, girilmiş işlem oranında payda değildir. Eksik veri unavailable olarak
ayrılır ve sıfır kâr varsayılmaz. Bekleyen kayıt olgun orana girmez.
Bu sayılar önceki daha sıkı `confirm5` deneyiyle aynı kural değildir; 4/4 eski
teyit sonucu buraya taşınmadı. **7 girişten yeni güven puanı çıkarılmaz.**

Kod bundan sonraki taze G1 olaylarında bu beş seçeneği ayrı `entry_shadow`
alanında kaydeder; bildirimleri engellemez, emir vermez, hedef/stop önermez.
90 ileri gün / en az 30 olgun olay / 28 ayrı olay günü minimum kapıdır;
sonra bağımsız gün-kümeli analiz ve dondurulmuş takip gerekir. Kapı dolması
kendiliğinden "en iyi" filtreyi açmaz. Daha çok örnek yeterli olursa ayrıca
coin yoğunlaşması, maliyet/funding ve gecikme stresini değerlendirmek gerekir.

Eski OI arşivlerinin her zaman erişilemediği varsayılmadı: BTCUSDT için resmi
2021-12-01 `daily/metrics` ZIP'inin HTTP200 olduğu ayrıca doğrulandı. Ancak
bu tek dosya, 5 yıllık tüm aktif evren + gerçek saatlik sıralama + zamanında
erişilebilir OI/L-S panelini kanıtlamaz. Bu çalışmada fiyatları sahte OI/L-S ile
tamamlayıp G1'in 5 yıllık canlı evren backtestini yaptığımız iddia edilmez.

## 6. Yeniden üretim / devralma

PC (pandas/numpy/Arrow `requirements-test.txt`; tablette ağır paket gerekmez):

```bash
python research/extended_history.py --download --evaluate --timeframes 1h 15m 5m
python research/replay_g1_entry_shadow.py
python -B tests/run_isolated.py
node tests/check_dashboard_js.js
node tests/test_dashboard.js
```

İkinci komut eski yerel snapshot/minute-cache gerektirir; bu özel araştırma
verileri Git'te yoktur. İleri G1 raporu botun çalışan state'inden salt okunur:

```bash
python research/review_g1_entry_shadow.py
```

Başlıca uygulama dosyaları: `g1_entry.py`, `shadow_experiments.py`,
`signal_bot.py`, `notification_scorecard.py`, `dashboard_reporting.py`,
`dashboard.html`; belgeler `.env.example`, `README.md`, `TABLET.md`.
Yeni env değeri/API anahtarı gerekmiyor. S1/S2/S3/S4 strateji kuralları,
canlı evren/cooldown ve mevcut G2 erken uyarı değişiklikleri korunmuştur.

Araştırma: `extended_history.py`, ön kayıt, `replay_g1_entry_shadow.py` ve
`review_g1_entry_shadow.py`. Ölçüm testleri `test_g1_entry.py`,
`test_extended_history.py`, `test_dashboard_reporting.py` ekleri.

Doğrulama: **42 Python test paketi, 0 başarısızlık**; gerçek `.env`, canlı
dosyalar ve ağ kullanılmadan. Pano JS sözdizimi/filtre/refresh/reset testleri
başarılı. Bu oturumda gerçek Telegram gönderimi, TradingView derlemesi,
tablet deploy'u veya emir dolumu testi yapıldığı iddia edilmez.

Kaynak sözleşmeleri: [Binance public data](https://github.com/binance/binance-public-data),
[Binance USD-M book ticker dokümanı](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Symbol-Order-Book-Ticker).
