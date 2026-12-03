# S3 ayı rejimi — ileri test ön kaydı (3 Aralık 2026)

Sürüm: `s3-bear-forward-v1`. Bu belge ve `research/eval_s3_bear_forward.py`, ileri
penceredeki hiçbir olayın sonucu görülmeden donduruldu: pencere 4 Aralık 2026'da açılır,
kayıt anında içinde 0 olay var. Kural, kapı veya ölçüm ileri veri toplanırken değişmez;
değişiklik gerekirse yeni sürüm ve yeni ileri dönem açılır.

Araç SHA256: `7f2ba6eeca2b7fc2727c137d8008aa8a45aceb5e2efacb9134c760c755286528`

## Soru

Bot sinyal anında piyasa rejimini **AYI** olarak etiketlediğinde, S3 sinyalleri 4 saatlik
ufukta maliyet sonrası ortalama olarak kaybettiriyor mu?

## Neden bu hipotez

Aynı rejim tanımı (`btc-daily-regime-v1`), aynı ölçüm (sonraki saat açılışı → 4. saat
kapanışı, 12 bp):

| Veri | BOĞA | GEÇİŞ | AYI |
|---|---|---|---|
| Tarih, Eylül incelemesi (2024-07 → 2026-06, core30) | 530 olay / 167 gün · +%0,571 | 186 / 78 · −%0,021 | 287 / 97 · +%0,103 |
| Canlı (26 Tem – 30 Kas 2026, olgunlaşmış sinyaller) | 97 / 40 · +%0,53 | 23 / 8 · +%0,78 | 60 / 17 · −%0,69 |

- 1 Aralık'taki keşif amaçlı canlı rejim kırılımında (tüm stratejiler, depoya girmedi)
  tarihteki rejim farklarının çoğu canlıda tersine döndü. İki veride de aynı yönü gösteren
  tek desen "S3 boğada ayıdan iyi" oldu.
- Dürüst not: tarihte S3 ayıda negatif değildi (+%0,10), geçiş ise ayıdan da zayıftı.
  H1 (ayıda ortalama < 0) canlı gözlemin yönüne dayanıyor; tarih "sıfır civarı" diyor.
  Bu yüzden karar yalnız ileri veriyle verilir.
- Bu tablolar hipotezi üretti; teste girmez. Test yalnız pencere içindeki olaylarla yapılır.

## Kohort ve ölçüm

- Kaynak: botun `signals.log` dosyası. `strategy = S3`; aynı (sembol, `bar_time`) için ilk
  kayıt geçerli. Teslim veya bastırma durumu fark etmez, ölçüm fiyat yolundan yapılır.
- Referans zamanı: sinyal barının kapanışı (`bar_time` + 1 saat).
  Pencere: 2026-12-04 00:00 UTC ≤ referans < 2027-07-01 00:00 UTC.
- Yapılandırma: S3 `config_version = 2026-07-24-v2` (son S3 kayıtlarının tamamı, core30).
  Farklı `config_version` taşıyan ilk S3 kaydı pencereyi o anda kapatır; o kayıt ve
  sonrası hariç tutulur.
- Rejim: botun sinyal anında dondurduğu `market_regime` etiketi. Bu tanımda AYI, BTC günlük
  kapanışının 200 günlük ortalamanın %2'den fazla altında olması ve ortalamanın 20 günlük
  eğiminin negatif olması demektir. Kartta görünen ve olası bir filtrenin kullanacağı
  etiket budur. UNKNOWN veya eksik etiket hariç tutulur ve sayılır.
- Kollar: **AYI**; **AYI-DIŞI** = BOĞA + GEÇİŞ.
- Sonuç: spot 1 saatlik mumlar (`performance_symbol`, yoksa `symbol`); giriş sinyal
  barından sonraki saatin açılışı, çıkış 4. saatin kapanışı (`signal_outcomes.hourly_outcome`,
  ufuk 4), uzun yön. Net = brüt − 0,12 puan. Funding, kayma ve dolum modellenmez.
- Ölçülemeyen olay (eksik mum vb.) kayıp veya sıfır sayılmaz; hariç tutulur ve raporlanır.

## Kapı (sonuç-kör)

- AYI olayları referans zamanının UTC gününe göre gün gün eklenir. Birikimli olarak en az
  **30 olay**, **28 ayrı olay günü** ve **8 ISO takvim haftası** sağlandığı **ilk gün**
  kohort kesilir: o güne kadarki (o gün dahil) bütün AYI olayları.
- Sonradan gelen veri kohortu değiştirmez. Araç ne zaman çalıştırılırsa çalıştırılsın aynı
  kohortu değerlendirir; isteğe bağlı durma yoktur.
- Neden gün ve hafta: S3 ayıda birkaç güne yığılıyor (Ağustos'ta 34 olay 6 günde, Kasım'da
  19 olay 6 günde). Olay sayısı tek başına bağımsız gözlem sayısını abartır. 28 gün şartı
  rejim protokolünün güven aralığı şartıyla aynıdır.
- Kapı geçilmeden araç yalnız sayıları gösterir ve ağa çıkmaz. `--evaluate` iki durumda
  reddeder: kapı yokken son tarih henüz geçmemişse, ya da kohortta 4+1 saati dolmamış olay
  varsa.
- Beklenen zaman: ayı rejimi sürerse kapı kabaca Şubat–Mart 2027'de gelir. Rejim değişirse
  daha geç gelir ya da hiç gelmez.
- Son tarih: pencere 1 Temmuz 2027'de (ya da yapılandırma değişince) kapanır. Kapı o zamana
  kadar gelmezse sonuç **YETERSİZ VERİ** olur: tanımlayıcı sayılar gösterilir, karar verilmez.

## Birincil hipotez ve karar

**H1:** AYI rejiminde S3'ün 4 saatlik net ortalama getirisi sıfırın altındadır.

- Belirsizlik: 7 takvim günlük dairesel hareketli bloklarla bootstrap, 2000 tekrar,
  seed 20260922, %2,5 / %97,5. Algoritma `research/market_regime_review.py` içindeki
  `block_interval` ile aynıdır; testte birebir karşılaştırılır.
- **DESTEKLENDİ:** ortalama < 0, %95 aralığın üst sınırı < 0 **ve** en kötü 3 olay
  çıkarılınca ortalama hâlâ < 0 (sonuç birkaç çöküşe dayanmasın diye).
- **REDDEDİLDİ:** %95 aralığın alt sınırı > 0 (S3 ayıda da kazandırıyor).
- **BELİRSİZ:** diğer her durum. Uzatma yok; bu sürüm kapanır.
- **VERİ KALİTESİ YETERSİZ:** kohortun %10'undan fazlası ölçülemezse karar verilmez.

## İkincil (tanımlayıcı, tek başına karar gücü yok)

- AYI-DIŞI kol aynı kapıyla kesilir. İki kol da kapıdan geçerse fark (AYI − AYI-DIŞI) ve
  bağımsız bootstrap aralığı (AYI-DIŞI seed 20260923) raporlanır. Rejim ayıda kalırsa bu
  kol büyük olasılıkla dolmaz.
- Kazanan oranı, medyan, ay kırılımı, en iyi ve en kötü 3 olay, sembol sayısı ve en büyük
  sembolün payı (sembol adı yazılmaz).
- Etiket duyarlılığı: rejim, Binance spot BTCUSDT günlük verisinden her bar kapanışı
  itibarıyla yeniden hesaplanır. Uyum ve yeniden hesapla AYI kalan olayların ortalaması
  gösterilir. Karar birincil etiketle verilir.

## Güç ve sınırlar

- Güç sınırlı. 4 saatlik S3 getirileri oynak ve olaylar günlere yığılıyor; 30 olay / 28
  günle aralığın tamamını sıfırın altına ancak belirgin bir ortalama kayıp itebilir. Canlıda
  görülen kayıp gerçek olsa bile sonucun BELİRSİZ çıkması olasıdır. BELİRSİZ, "S3 ayıda iyi"
  demek değildir.
- Takvim karışması sürer: ileri pencere de tek bir ayı dönemi olabilir. Sonuç "bu ayı
  döneminde" diye okunmalıdır.
- Birincil tek hipotezdir; ikinciller çoklu test düzeltmesi içermez ve karar gücü taşımaz.

## Sonuç olursa ne olur

- **DESTEKLENDİ:** kullanıcıya iki seçenek sunulur, otomatik değişiklik yapılmaz: AYI
  rejiminde S3 kartına uyarı notu, ya da AYI rejiminde S3 push'unu susturma. S3 eşikleri,
  evren ve diğer stratejiler değişmez; seçilen değişiklik ayrı sürüm alır.
- **REDDEDİLDİ / BELİRSİZ / YETERSİZ VERİ:** rejime göre S3 ayarı yapılmaz; hipotez bu
  sürümle kapanır.
- Bu bir araştırmadır, yatırım tavsiyesi değildir.

## Rapor

- `python research/eval_s3_bear_forward.py --signals <signals.log>`: sayım ve kapı durumu
  (ağsız, sonuç göstermez).
- `--evaluate`: karar. Yalnız Binance public GET; bot import edilmez, Telegram veya emir yok.
- `--format json` ve `--output <dosya>` JSON verir. Çıktı bu belgenin, aracın ve girdi
  dosyasının SHA256'sını taşır.
- Hatırlatmalar: 15 Şubat 2027 sayım kontrolü, 2 Temmuz 2027 son değerlendirme.
