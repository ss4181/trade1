# G1 Binance Futures testnet pilotu — otomatik demo giriş / çıkış

Bu modül **araştırma amaçlı deneme sürümüdür, doğrulanmış kârlı bir bot değildir**.
Yalnız Binance USD-M **demo** hesabına emir verebilir. Gerçek hesaba giden mod,
host ayarı veya üretim anahtarına geçiş yoktur. Ana sinyal botundan ayrı çalışır;
stratejileri, eşikleri, evreni, cooldown'u, Telegram politikasını ve QC CSV'lerini
değiştirmez. Mevcut gerçek SENT pozisyonunu görmez, kapatmaz veya korumaz.

## SENT mesajındaki ayrım

- `ask=0.02324` alış kotasyonudur, kişisel dolum fiyatı değildir.
- TP2 `0.0237048`, TP3 `0.0239372` bu referansa göre doğru hesaplanmış.
- Eski arşiv `75/92=%81.5`, **stop öncesi başarı / net kâr / yeni G1 sürümünün
  başarı olasılığı değildir**. Yeni son beş “ölçülemedi” ise yeni ölçümde kanıt yoktur.
- Önce %2 yükselen bir coin sonra %10 düşebilir. Stop yoksa “hedefe dokundu”
  başarılı görünürken gerçek pozisyon zarar edebilir.
- Kullanıcının SENT hedefi %15 **kaldıraçlı ROI** idi. 5x'te yaklaşık %15 ROI,
  fiyatın %3 hareketidir; fiyatın %15 artışı değildir.
  Ücret/funding ve margin değişimi bu basit eşitliği değiştirir. Gerçek dolum ve
  zaman olmadan kişisel işlemin nedeni/sonucu doğrulanamaz.

## Sabit pilot — optimize edilmiş en iyi parametreler değildir

| Kontrol | Deneme kuralı |
|---|---|
| Kaynak | Yeni, teslim kanıtlı, bastırılmamış G1 v3 fresh-ask LONG, USD-M |
| Eski olaylar | İlk aktivasyondan önceki veya 30 saniyeden eski teslimlere giriş yok |
| Sözleşme | Aynı sembol demo borsasında TRADING/USDT/perpetual olmalı; başka coine dönüşüm yok |
| Fiyat | Demo book ≤5sn; spread ≤10bp; sinyal referansından mutlak fark ≤%0.5 |
| Giriş | Tick-yuvarlanmış demo ask LIMIT/FOK; dolum GET ile teyit edilir |
| TP / SL | **Gerçek demo dolumu** üzerinden fiyat TP%3 / SL%2; MARK_PRICE, reduce-only market |
| Süre | Azami 4 saat; worker çalışıyorsa reduce-only süre çıkışı |
| Kaldıraç / margin | 1x / isolated / one-way / single-asset; otomatik margin ekleme kapalı; başka pozisyon/emir yok |
| Demo bütçe | Azami 50 USDT; tek işlem notional ≤25 USDT; aynı anda bir pozisyon |
| Boyut | Stop%2 + maliyet rezervi%0.2 + gap rezervi%0.5 ile modellenen kayıp ≤0.50 USDT |
| Minimumlar | Giriş ve market çıkış lotları uygun olmalı; min-notional engelinde boyut büyütülmez |
| Fren | UTC gününde en çok üç giriş denemesi; demo net günlük sonuç ≤−1.50 USDT ise yeni giriş yok |

TP3/SL2 mevcut G1 giriş gölge karşılaştırmasının kontrol planıdır. Diğer
limitler mühendislik emniyet kurallarıdır; geçmiş kârı artırmak için seçilmedi.
50 USDT gerçek para yatırma önerisi değildir. Rezerv gerçek kaybı kesin
0.50 USDT ile sınırlamaz: gap, slippage, funding veya API arızası aşabilir.

## Koruma ve kesintiler

Niyet diske yazılır, client-ID ile sorgulanır; restart/timeout sonrası ikinci BUY
yapılmaz. Stop önce, TP sonra gönderilir; POST ACK değil GET parametre teyidi
aranır. Stop/TP teyidi yoksa reduce-only kapatma denenir, yeni girişler kilitlenir.
Beklenmedik kısmi dolumda kalan giriş iptal edilir; bilinen demo miktarı kapatılır.
Dolumdan sonra disk arızası da risk azaltan kapatma denemesini engellemez.

Kapatma timeout'unda pozisyon/client-ID sorgulanır. Yalnız açık, pilotun bildiği
pozisyon + açık NOT_FOUND durumunda reduce-only kapatma yeniden denenebilir;
BUY tekrar edilmez. Borsa/ağ kapalıysa kapatma da garanti değildir.
State dosyasını silmeyin: dedup, sahiplik ve risk sayacı kaybolur. Emniyet freni
otomatik kaldırılmaz; `halt_reason` inceleme gerektirir.

Giriş ile stop kabulü arasında **atomik olmayan korumasız pencere** vardır.
Worker kapanınca teyitli borsa TP/SL kalır, fakat 4h süre çıkışı ve diğer emir
temizliği çalışmaz. Reduce-only ters SHORT açılmasını önler. Başka programın
demo pozisyonuna veya mevcut gerçek pozisyona bağlanılmaz.

## Kurulum — bu dosyalar tablete aktarıldıktan sonra

Ana botu durdurmak gerekmez. Ayrı, boş **Binance Futures DEMO** hesabı kullan.
Resmi demo ekranından demo API anahtarı oluştur; one-way ve margin ayarlarını
kontrol et. Gerçek hesap anahtarı girme; hiçbir anahtarı sohbete/Telegram'a yazma.
Host, resmi `https://demo-fapi.binance.com` adresine sabittir.

```bash
cd ~/trade1
cp .env.testnet.example .env.testnet
nano .env.testnet
python testnet_pilot.py --status
python testnet_pilot.py --preflight
```

Yalnız `BINANCE_TESTNET_API_KEY`, `BINANCE_TESTNET_API_SECRET` ve
`BINANCE_TESTNET_ORDERS_ENABLED` kullanılır; sonuncu ilk aşamada `false` kalmalı.
Preflight salt okunurdur. Üretim `.env` yüklenmez; yeni pip bağımlılığı yoktur.
Preflight geçince **sanal emir** vermeyi kabul edip yerelde son ayarı `true` yap:

```bash
python -u testnet_pilot.py --run-testnet --confirm-testnet-orders
```

`one_way_mode_required` veya `single_asset_mode_required` çıkarsa demo arayüzünde
ilgili hesap modunu düzelt; pilot bütün hesap modunu kendiliğinden değiştirmez.
`dedicated_empty_demo_account_required` başka demo emir/pozisyon bulunduğunu
gösterir: zorla devralma yoktur, yalnız bu pilota ayrılan demo hesabını kullan.
API hatalarında yalnız sayısal kod gösterilir; anahtar veya hata yanıtı yayımlanmaz.

İki açık onay yoksa POST/DELETE yoktur. Ana bot yeni G1'i teslim etmelidir;
eski logdan işlem açılmaz. Demo fiyat/likidite/evren uymuyorsa atlanır,
gerçek borsaya fallback yapılmaz. `rejection_counts` nedenleri gösterir.

Yeni girişleri kesip açık demo korumayı izlemeyi sürdürmek için:

```bash
touch .stop-testnet-pilot
python testnet_pilot.py --status
```

Bu dosya worker'ı öldürmez. Ctrl+C worker'ı durdurur, borsa korumalarını kaldırmaz;
süre çıkışı için worker açık kalmalı. `new_entries_halted=true` sonrası state
silme; durumu incelet. `--status` ağsızdır ve dosya oluşturmaz. Farklı PC/tablet
process'leri ayrı yerel kilitlerle aynı demo hesabını paylaşmamalıdır.

## Kabul ve araştırma kapıları

1. Çevrimdışı yaşam döngüsü ve tüm mevcut testler geçmeli.
2. Gerçek demo preflight ve en az bir entry → SL+TP teyidi → çıkış → temizleme
   cihazda izlenmeli. Bu özel hesap testi bu oturumda yapılmadı.
3. Restart, ağ kesintisi, eksik stop/TP ve risk freni demo tatbikatı yapılmalı.
4. İleri örnekler eski dokunma kohortundan ayrı ölçülmeli: net getiri, masraf,
   stop öncesi hedef, rejim, MAE/MFE, kaçırılan/reddedilen fırsatlar. Avantaj
   ayrıca OOS ile doğrulanmalı. Demo likiditesi gerçek piyasayı doğrulamaz.
5. Gerçek demo fill/USDT-fee/funding uzlaştırması yoksa `net_pnl=null`. Gecikmiş
   kapanış kayıtları için ilk 24 saatte her kapalı kayıtta dakikada en çok bir salt-okunur tekrar
   denenir; sorgu kapanışta gözlenen zamanla sınırlandırılır, sonraki işlemlerle
   karıştırılmaz. Dokunmadan dolar kâr uydurulmaz; demo defteri ana QC sinyal
   CSV'lerine katılmaz.
6. **Gerçek para aşaması yoktur**; teknik testler kârlılık kanıtı değildir.

## Bu hazırlığın doğrulaması — 13 Ekim 2026

- Pilotun **38 çevrimdışı testi** geçti: dolum/koruma/çıkış, belirsiz emir,
  restart, dosya arızası, günlük fren, hesap modu, market lotu ve sır redaksiyonu.
- Çalışma kopyasındaki **49 Python test paketi, 0 hata**; ağ kapalı ve canlı
  `.env`/state dosyaları kopyalanmadan çalıştırıldı. Pano JavaScript testleri geçti.
- Salt-okunur açık demo API kontrolünde SENTUSDT sözleşmesi, gerekli miktar
  filtreleri, book zamanı ve bid/ask alanları bulundu. Özel hesap sorgusu veya
  emir gönderimi yapılmadı. `--status`: started=false, validated=false.
- Gerçek demo hesabında SL/TP kabulü ve dolum zinciri **henüz doğrulanmadı**.
  Bu dosyalar henüz main'e gönderilmedi; tabletten `git pull` ile alınamaz.
  Aktarım için yalnız pilot dosyaları/belge ekleri seçilmeli; diğer araştırma ve
  G2 çalışma kopyası değişiklikleri bu pakete karıştırılmamalı.

Kaynaklar: [Binance General Info](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/general-info)
ve [USD-M trade API](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade).
Güncel conditional TP/SL için `/fapi/v1/algoOrder` kullanılır.
