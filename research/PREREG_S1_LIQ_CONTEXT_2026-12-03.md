# S1 bağlamı: günlük uyumsuzluk + tahmini likidasyon dengesi — ileri test ön kaydı (3 Aralık 2026)

Sürüm: `s1-liq-context-v1` (`s1_liq_context.py`). Kural ve eşikler, bu sürümle
puanlanmış hiçbir S1 olayının sonucu görülmeden donduruldu. Değişiklik gerekirse
yeni sürüm ve yeni ileri dönem açılır.

## Soru

S1 ailesi (S1, S1+S4, S5, S6) long sinyali geldiğinde, fiyatın **yukarısında**
belirgin miktarda bekleyen short likidasyonu ve **aşağısında** belirgin olarak daha
az long likidasyonu varsa ("yukarıda yakıt var, aşağısı boş"), sinyal +%2 hedefe
diğer S1 sinyallerinden daha sık ulaşıyor mu?

İkincil (tanımlayıcı): günlük grafikte de bullish RSI uyumsuzluğu olan S1
sinyalleri farklı mı?

## Veri ve model (ücretsiz Binance verisi)

Binance bekleyen likidasyon seviyelerini yayınlamaz. Seviyeler tahmindir:

- Kaynak: USD-M perp 15 dk açık pozisyon geçmişi (`openInterestHist`,
  `sumOpenInterestValue`) ve 15 dk perp mumları; sinyal anında çekilir.
- OI artışı, o 15 dk mumun (Y+D+K)/3 fiyatında yeni pozisyondur; %50 long, %50 short.
- Kaldıraç dağılımı: 10x %35, 25x %30, 50x %20, 100x %15. Bakım marjı %0,5.
  Long likidasyon ≈ giriş × (1 − 1/K + 0,005); short ≈ giriş × (1 + 1/K − 0,005).
- OI düşüşü bekleyen bütün seviyeleri aynı oranda küçültür.
- Sonraki mumun dibi/tepesi seviyeye değdiyse seviye temizlenmiş sayılır.
- Pencereler: son 12, 24 ve 48 saatte açılan pozisyonlar. Bant: güncel fiyatın ±%12'si.
- 15 dk adımlarının %90'ından azı eşleşirse pencere `incomplete` olur ve uyarı vermez.

## Uyarı kuralı (birincil pencere: 24 saat)

Hepsi birlikte:

1. Yukarı (bekleyen short likidasyonu) ≥ **250.000 USD**,
2. Yukarı ≥ güncel açık pozisyon değerinin **%3'ü**,
3. Aşağı (bekleyen long likidasyonu) ≤ yukarının **yarısı** (oran ≥ 2; aşağısı boşsa geçer).

Günlük uyumsuzluk: spot günlük mumlarda RSI(14); son kapanmış ya da süren günlük
mumun dibi, son 3 gün hariç önceki 30 günün en düşüğünün altında ve RSI o dipteki
değerinin üstünde. Süren mumun yalnız o ana kadarki fiyatı kullanılır.

## Sıklık denetimi (sonuca bakılmadan)

Eşikler veriyle kalibre edilmedi (bulut oturumunun Binance erişimi yok). Bu yüzden:
bağlamı tam olan **ilk 20** S1 kaydında uyarı oranı %5'in altında veya %80'in
üstündeyse, eşikler **yalnız bu dağılıma bakılarak** (sonuç alanları okunmadan) bir
kez yeniden ayarlanır, sürüm `v2` olur ve ileri sayım baştan başlar. Rapor bu
durumu `frequency_out_of_band` olarak işaretler.

## Ek — geçmiş S1 sinyalleriyle ön kalibrasyon (3 Aralık 2026, veri görülmeden yazıldı)

Canlı deneme (38 coin, S1 olmayan anlar) uyarıyı hiç üretmedi (oran 0,89–1,93).
İleri sayım başlamadan eşikler, sonuca bakılmadan şöyle bir kez ayarlanır:

- Araç: `tools/calibrate_s1_context.py`. Panodaki `data.json`'dan yalnız strateji,
  sembol ve sinyal mumu zamanı okunur; getiri/hedef/fiyat sonucu alanları okunmaz.
- Her S1 ailesi sinyali için **sinyal anına kadarki** OI ve 15 dk perp mumlarıyla
  24 saatlik tahmini denge hesaplanır (Binance OI geçmişi ~30 gün; daha eskisi dışarıda).
- Aday ızgara: oran ≥ {1,5; 2; 2,5; 3} × yukarı ≥ OI'nin {%1; %2; %3; %5}'i ×
  yukarı ≥ {100; 250; 500} bin USD.
- Seçim: uyarı oranı **%25'e en yakın** birleşim; eşitlikte daha sıkı oran, sonra
  daha yüksek OI yüzdesi, sonra daha yüksek USD tabanı.
- Seçim v1'den farklıysa sürüm `s1-liq-context-v2` olur; ileri sayım v2'nin tablette
  çalışmaya başladığı andan başlar. "İlk 20 kayıt" sıklık denetimi v2 için de geçerlidir.
- Gerekçe: %25 hedefiyle günde ~1,8 S1 sinyalinde 30 uyarılı olay ~2 ayda birikir.

## Kalibrasyon sonucu (3 Aralık 2026)

- Araç: `tools/calibrate_s1_context.py`, `trade1-data` dalındaki pano `data.json`'u
  (3 Aralık). Yalnız strateji, sembol ve sinyal zamanı okundu; sonuç alanlarına
  bakılmadı.
- Panoda **85** S1 ailesi sinyali (2 Kasım – 3 Aralık). **82**'sinde 24 saatlik denge
  tam ölçüldü; 3'ünde Binance OI geçmişi alınamadı (~30 günlük sınır).
- Dağılım (82 ölçüm): oran medyanı 1,16 (%90'lık dilim 1,51); yukarı/OI medyanı
  %2,95; yukarı medyanı 0,31 mn USD.
- Kurala göre seçilen: **oran ≥ 1,5 · yukarı ≥ OI'nin %2'si · yukarı ≥ 100 bin USD**
  → uyarı oranı **4/82 (%4,9)**. OI %1 de aynı oranı verdi; eşitlik kuralıyla daha
  yüksek %2 seçildi. v1 eşikleri (2 · %3 · 250 bin) bu örnekte hiç uyarı üretmedi.
- **v2 bu eşiklerle; ileri sayım v2 tablette çalışınca başlar.** Sürüm:
  `s1-liq-context-v2`. Kohort tanımındaki sürüm alanı buna göre okunur.
- Kayıt notu: ızgaranın ulaşabildiği en yüksek uyarı oranı %4,9; %25 hedefine
  yaklaşılamadı. Bu oran, "ilk 20 kayıt" sıklık denetiminin %5 alt sınırının hemen
  altında. Kural gereği seçim uygulanır; bu not seçimi değiştirmez.

## Kohort ve ölçüm

- Bu sürüm tablette çalışmaya başladıktan sonra teslim edilen, `s1_context.version =
  s1-liq-context-v1` ve `status = ok` taşıyan S1 ailesi sinyalleri. Eski sinyaller
  geri doldurulmaz.
- Sonuç: mevcut fiyat-hedefi gözlemi — +%2 hedefe sinyal süresi (24 saat) içinde
  dokundu mu (`targets["2"].hit_at`); süre doldu ve dokunmadıysa başarısız.
  Sonuç henüz yoksa olay sayılmaz.

## Hazırlık kapısı ve karar

- En az **30 uyarılı** ve **30 uyarısız** sonuçlanmış olay ve **15** ayrı olay günü.
  Kapıdan önce rapor yalnız sayıları ve uyarı sıklığını gösterir.
- **DESTEKLENDİ:** uyarılı − uyarısız +%2 oranı farkının gün-blok bootstrap %95
  aralığının alt sınırı > 0.
- Aksi halde "fark gösterilemedi". Günlük uyumsuzluk karşılaştırması tanımlayıcıdır,
  karar üretmez.

## Sınırlar ve davranış

- Kartta yalnız gerektiğinde görünür: `🔥 Yukarıda likidasyon yakıtı: … · test
  ediliyor` ve `📅 Günlük uyumsuzluk: var`. S1 koşulu, eşikleri, bildirim kapısı ve
  hedefleri değişmez. Bağlam alınamazsa sinyal aynen gider, satır görünmez.
- Model kaba bir tahmindir: gerçek kaldıraç dağılımı, kapanan pozisyonun hangisi
  olduğu ve spot/perp farkı bilinmez. Sonuç olumlu olsa bile filtre otomatik açılmaz.

## Rapor

`python research/review_s1_liq_context.py` (tablette: `signals.log` +
`.price_target_state.json`). Ağ, Telegram, emir yok.
