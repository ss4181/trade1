# Forward OI araştırma değerlendirmesi — 7 Kasım 2026

## Karar

**Yeni bir canlı kural veya güvenilirlik oranı için yeterli kanıt bulunmadı.**
P0–P3 ve Q1'in önceden belirlenmiş 18'er hedef/stop/ufuk hücresinin tamamında
ortalama maliyet-sonrası getiri negatiftir. P4 ve P5'te bazı pozitif ortalamalar
vardır; ancak pozitif ortalama + pozitif medyan + yeterli örneklem birleşimi yoktur.
Bu sonuç bir stratejinin her olası sürümünün işe yaramadığını değil, sınanan
kuralların mevcut kanıtla etkinleştirilemeyeceğini gösterir.

Canlı `signal_bot.py`, strateji eşikleri, evren, cooldown, bildirimler ve emirler
değiştirilmedi. OOS başlangıç tarihi yazılmadı. Tarihsel S2 test dilimi açılmadı.

## Veri ve yeniden üretim

- Kaynak: PC'deki tablet yedeğinin **2026-11-06 22:28:42 UTC** manifest'i.
- Sadece `market_archive_*.jsonl` ve `shadow_events_*.jsonl` dosyaları okunup,
  manifest boyutu ve SHA-256 değerleri doğrulanarak ayrı araştırma kopyası alındı.
  Kaynak arşiv, `.env`, kişisel işlem CSV'si ve bot durumu değiştirilmedi.
- Bu doğrulamanın kapsamı araştırma girdileridir. Tam yedekte daha önce bulunan
  `.research_monitor_state.json` uyuşmazlığı kapanmış sayılmıyor.
- 230.619 ham piyasa satırı, 135 birikimli sembol, 198.365 özellik satırı.
  P0 olay girişleri 21 Temmuz–6 Kasım; hacim filtreli kollar Ağustos'ta başlıyor.
  Bunlar listeli tüm coinler değil, o saat arşivde bulunan sembollerdir.
- 2.366 coin-gün 5m USD-M kline işi: 153 önbellek + 2.135 yeni doğrulanmış ZIP;
  78 günlük dosya resmî arşivde yok, 0 indirme hatası. İlk yarıda indirilenler
  sonraki çalıştırmada önbellekten kullanıldı; benzersiz mevcut dosya 2.288.
- S2 için ayrıca gereken 70 coin-günün tamamı indirilip doğrulandı.
- Kaynak: <https://github.com/binance/binance-public-data>; ZIP'ler resmî
  `.CHECKSUM` SHA-256 değerleriyle karşılaştırıldı.

Yerel özel kanıt paketi (Git dışı): `research/data/forward-oi-review-2026-11-07/`.
İçinde kaynak kod hash'leri, girdi hash'leri, dondurulmuş girdiler, olaylar,
resmî fiyat kaynakları, tüm 126 hücre, birincil olay sonuçları, eşleştirilmiş
karşılaştırmalar ve S2 sonuçları vardır.

```powershell
.\.venv\Scripts\python.exe -X utf8 -u research/run_forward_oi_review.py --source 'C:\Users\serha\Documents\Trade1-Backup' --output research/data/forward-oi-review-2026-11-07 --download --workers 12
.\.venv\Scripts\python.exe -X utf8 -u research/review_s2_forward_outcomes.py --snapshot research/data/forward-oi-review-2026-11-07/input --output research/data/forward-oi-review-2026-11-07 --download
```

Yeni kaynak yedeği geldiğinde **yeni bir output dizini** kullanılmalıdır; araç
farklı içeriği mevcut dondurulmuş girdi üzerine yazmayı reddeder. Aynı sabit
girdiyi ağsız tekrarlamak için `--download` kaldırılır; fiyat önbelleği korunur.
Günlük dosyaların daha sonra yayımlanması kapsamı değiştirebilir; ilk fiyat
kapsamı `price_sources.json` ve `download_summary.json` ile kayıtlıdır.

## Sabit yöntem

Mevcut `PREREG_FORWARD_OI_BARRIERS.md` kuralları değiştirilmedi:

- Koşullar: `explore_forward_oi.py` P0–P5/Q1, coin başına 24h cooldown.
- Giriş: gözlem saatinden sonraki tam UTC saatin 5m **kontrat** mum açılışı.
- TP: fiyat +%2 / +%3; SL: −%1 / −%1,5 / −%2; ufuk: 4 / 12 / 24 saat.
- Birincil gösterim: SL %1,5 ve 4h; aynı mumda TP+SL ise stop önce.
- Stop ötesine açılış boşluğunda zarar stop seviyesine sabitlenmez; açılış kullanılır.
- Timeout: ufuk içindeki son kapanış. Bir mum bile eksikse sonuç `unavailable`.
- Aşağıdaki “net” yalnız **12 bp = %0,12 gidiş-dönüş maliyet** düşülmüş fiyat
  getirisidir. Funding nakit akışı ve ayrıca kayma modellenmez; hesap ROI'si değildir.
- 20/30 bp maliyet duyarlılığı aynı olaylarda uygulanır; örneklem seçilmez.

Bu, tekrar tekrar incelenmiş bir keşif arşividir; OOS veya yeni sinyalin başarı
olasılığı değildir. 126 hücre bağımsız 126 deney değildir. Bootstrap payları
klasik düzeltilmiş p-değeri veya sonraki işlemin kazanma ihtimali olarak kullanılmaz.

## Birincil sonuç: %1,5 stop, azami 4 saat

“TP önce” stop görülmeden hedefe ulaşma oranıdır; timeout kârları bu orana dahil
değildir. N, tam fiyat yolu bulunan olay sayısıdır; satırlar birbirinden bağımsız
stratejiler gibi toplanamaz.

| Kural | Anlamı | N / eksik | TP2 önce | TP2 ort. net | TP3 önce | TP3 ort. net |
|---|---|---:|---:|---:|---:|---:|
| P0 | İlk-10 yükselen, en az +%5 | 1277 / 40 | %33,6 | −%0,2043 | %21,3 | −%0,2162 |
| P1 | P0 + 2 kat hacim | 836 / 16 | %36,8 | −%0,1649 | %25,5 | −%0,1323 |
| P2 | P1 + herhangi bir OI artışı | 721 / 14 | %35,1 | −%0,2408 | %24,4 | −%0,2207 |
| P3 | P1 + OI en az +%2 | 396 / 5 | %37,4 | −%0,2088 | %27,3 | −%0,1876 |
| P4 | P3 + short hesap çoğunluğu | 45 / 2 | %42,2 | −%0,0926 | %31,1 | −%0,0525 |
| P5 | P4 + 6h funding yükselişi | 11 / 0 | %36,4 | −%0,2029 | %27,3 | +%0,0476 |
| Q1 | Yükselen + short çoğunluğu + OI düşüşü + taker alış | 19 / 1 | %31,6 | −%0,4340 | %26,3 | −%0,3550 |

Bütün birincil hücrelerin medyanı **−%1,62**. Q1'de aynı mum belirsizliği
yüksektir: TP2 oranının alt/üst sınırı %31,6/%47,4; ana sonuç muhafazakâr alt
sınırdır. TP3 için %26,3/%36,8. Bu aralık bir güven aralığı değildir.

### Kapsam ve eksikler

78 mevcut olmayan coin-gün: 35'i 6–7 Kasım günlük yayını, 18'i 28 Ekim,
25'i Temmuz/Ağustos tarihleri. Eski eksiklerde bazı kontrat adları 1000x
sözleşmelerle ilişkili olabilir; otomatik eşleme/ölçek düzeltmesi yapılmadı.
İsim veya fiyat tahmin ederek eksikler tamamlanmadı.

7 Kasım yaklaşık 01:50 TRT olgunluk kontrolünde P0'ın 40 eksik olayının 3'ü
henüz 4h ufkunu doldurmamıştı; 37'sinde süre dolmuş ancak gereken günlük fiyat
dosyası yoktu. P4'ün iki eksiği bir pending + bir fiyatı eksik olgun olaydır.
Bu yüzden kapsam ve missingness etkisi nihai kabulden önce tekrar incelenmelidir.

## Dayanıklılık ve yeni dönem

| Kontrol | Bulgu |
|---|---|
| P0/P1/P2/P3/Q1, tüm 18'er sabit hücre | Ortalama netin tamamı negatif |
| P4 pozitif ortalamalı hücreler | Yalnız 3/18; medyanlar negatif. Bu hücreler seçilerek “en iyi” ilan edilmedi. |
| P5 pozitif ortalamalı hücreler | 6/18; N=11 ve medyanlar negatif |
| P4 TP3, 4h, SL1,5 günlük-blok %95 aralık | −%0,661 ile +%0,615; pozitif avantaj doğrulanmıyor |
| P5 TP3, 4h, SL1,5 günlük-blok %95 aralık | −%1,067 ile +%1,275; çok belirsiz |
| P5 aynı plan 20 bp maliyet | Ortalama −%0,0324; küçük pozitif sonuç kayboluyor |
| P4 son yeni dönem | 31 Ekim sonrası ölçülebilen 5 olayın tamamı stop; TP3 net ortalama −%1,62 |

P4 TP3/SL1,5/4h aylık ortalamaları: Ağustos −%0,893 (N=9), Eylül +%0,743
(N=23), Ekim −%0,656 (N=10), Kasım −%1,620 (N=3). Bu bir rejim etkisi
hipotezidir, haber veya piyasa rejiminin neden olduğunu kanıtlamaz.

Ek güven aralıklarında UTC giriş günleri bütün bloklar halinde 10.000 kez
yeniden örneklendi; ana ortalama olay-ağırlıklıdır. Eski raporun eşit-gün
ağırlıklı bootstrap ölçüsü de ayrıca korunmuştur. Günler arası bağımlılık,
çoklu denemeler ve tekrar bakış etkileri tamamen çözülmüş değildir.

### Short çoğunluğu hiç ek bilgi taşımıyor mu?

Bağımsız cooldown'lar nedeniyle P4 olay listesi, P3 listesinin basit alt kümesi
değildir. Bu nedenle aynı **P3 olayları** içinde ayrıca karşılaştırma yapıldı:

- TP3/SL1,5/4h, short çoğunluğu olan 40 olay: ortalama +%0,0309.
- Short çoğunluğu olmayan 356 olay: ortalama −%0,2121.
- Short grubunun %95 günlük-blok aralığı: −%0,623 ile +%0,712.

Göreli bir iyileşme ipucu var; fakat mutlak kâr ve istatistiksel üstünlük
doğrulanmış değil. Eşleştirme gözlemseldir, nedensellik testi değildir. Bu
karşılaştırma yeni bir eşik seçmek veya canlı filtre açmak için kullanılmadı.

## S2: yeni ileri olayların sonuçları

18 olayın tamamında sonraki saat girişinden itibaren 72h kesintisiz USD-M 5m
yolu doğrulandı. Tarihsel protokolle uyumlu birincil ölçü **100×log(çıkış/giriş)
−0,12**; aşağıdaki oranlar basit fiyat getirisiyle karıştırılmamalı.

| Grup | N | Ortalama maliyet-sonrası log getiri | Medyan | Pozitif sonuç |
|---|---:|---:|---:|---:|
| Funding daha negatif + hesap L/S yükseliyor | 5 | +%2,208 | −%5,242 | %40 |
| Aynı aday koşulu yok | 13 | +%0,456 | +%0,059 | %53,8 |

Filtreli beş olay yalnız 5 gün / 3 coin. En iyi tek INJ olayı çıkarıldığında
ortalama **−%4,368** oluyor. Beş olayın günlük-blok aralığı −%6,379 ile +%15,879;
72h örtüşme ayrıca bağımlılık yaratıyor. Bu olumlu ortalama sağlam kanıt değil.

**OI artışı + top-position short çoğunluğu:** 18 olayın tamamında top-position
eksik; sonuç 0 başarılı/18 başarısız değil, **18 UNKNOWN**. Bu aday test edilmedi.
Geçmişten alınacak metrics, ileri zamanda gerçekten mevcut kayıt gibi
etiketlenemez. Eski eğitim/test kapıları atlanmadı.

## Veri kalitesi bulguları

Hash doğrulaması dosyanın tablet manifest'iyle aynı olduğunu gösterir; ekonomik
ölçümün kusursuz olduğunu göstermez. Veri denetiminde:

- 6.784 tekrar sembol/zaman kaydı; bunların 5.148'inde alanlar farklı.
- Mevcut keşif yükleyicisinin aynı saat tekilleştirmesi değiştirilmedi; en geç
  satır zamanı seçilir, eşit zaman durumunda ilk kayıt korunur.
- 230.619 kayıtta ayrı `received_at_utc` yok; toplu tarama zamanı gerçek alınma
  zamanı değildir. Kaynak OI ve premium zamanları çoğunlukla satır saatinden
  sonradır; **bilinen kaynak zamanlarının hiçbiri planlanan sonraki saat girişine
  ulaşmıyor/geçmiyor**. Bu, bilinmeyen alınma gecikmesini kanıtlamaz.
- 663 global L/S ve 669 taker örneği 15 dakikadan eski. Kurallar değiştirilip
  kötü sonuç veren kayıtlar seçici dışlanmadı.

Bu açıklar ileri ölçümün kayıt tasarımında düzeltilmeli; geçmişte olmayan
alınma saatleri uydurulmamalı. Kâr bulunamaması sadece bu açıklara bağlanamaz.

## Sonraki karar

1. Bu ailelerden hiçbirini bu rapora dayanarak yeni canlı stratejiye terfi ettirme.
2. S2 top-position erişimini ayrı doğrula; yeni kayıtların tamamlandığını ölç.
3. İleri kayıt sürümünde gerçek alınma saatleri ve çelişkili tekrar politikası
   kesinleşmeden yeni OOS başlatma. Bu sürüm değişikliği ayrı çalışma olmalı.
4. Yeni alternatif araştırılacaksa giriş gecikmesi/teyidi veya rejim gibi sınırlı
   bir hipotez ailesini önceden kaydet; bu tabloda sonradan eşik arayıp kazanan seçme.
5. S1+S4'ün ayrı 5 Kasım ileri protokolü ve G1-likidasyonun 29 Kasım takvimi
   değişmedi. Bu çalışmanın negatif sonucu o bağımsız çalışmaları iptal etmez.

## Doğrulama

37 odaklı ağsız test geçti: mevcut forward özellik/TP-SL motoru, kaynak/S2
denetimleri ve yeni inceleme araçlarının snapshot, gizlilik, eksik veri,
bootstrap ağırlığı ve 72h çıkış testleri. Tüm depo testleri çalıştırıldı iddiası
yoktur. Kullanıcının önceden mevcut değişiklikleri korunmuştur; GitHub'a push,
tablet deploy'u, Telegram yayını veya gerçek emir yapılmamıştır.
