# Giriş/stop araştırması ve canlı bildirim takibi — 7 Kasım 2026

**8 Kasım kapsam eki:** G1 için bu rapordaki %30,1, TP3'ün SL2'den önce
gelmesidir; genel hedef dokunması değildir. Aynı 83 olayı bağımsız 1dk fiyatla
yeniden doğrulayan [kârlılık tanımı denetimi](G1_PROFIT_DEFINITION_AUDIT_2026-11-08.md)
ilk dakika girişinde TP2 dokunmasını %73,49, fiyat stopsuz dört-saat kapanışı
brüt ortalamasını −%0,0448 buldu. Önceki hesaplarda uyuşmazlık yok; sonuçların
bütün olası G1 çıkış planlarına genellenmemesi ve büyük kayıpların ayrıca
incelenmesi gerekir.

## Karar

**Yeni bildirim açmak veya canlı TP/SL değiştirmek için doğrulanmış üstün bir
plan bulunmadı.** Bu, hiçbir iyileştirme olamaz demek değil; test edilen
alternatiflerin kanıt sınırıdır. Mevcut bildirimler, eşikler ve canlı motor
değişmedi. Emir, push, deploy veya tablet müdahalesi yapılmadı.

Bekleme tamamen boş geçmemiş: gerçek tablet yedeğinde G1 için **83 tamamlanmış
beş-kollu giriş karşılaştırması**, S1/S3/G2 için **118 tamamlanmış ileri olay**
var. Fakat önceki P0–P5/Q1 araştırması canlı stratejilerin tamamının optimizasyonu
değildi. Bu rapor iki veri grubunu ayrı gösterir.

## Kaynak ve hesap sınırı

- Yedek üretimi: **6 Kasım 2026 22:28 UTC / 7 Kasım 01:28 TRT**. Tabletin şu anki
  bağlantı durumuna veya sonradan gelen olaylara ilişkin iddia değil.
- `.price_target_state.json` ve `.execution_shadow_state.json`, yedek manifestinin
  dosya boyutu ve SHA-256 değerleriyle doğrulandı. Orijinaller değiştirilmedi.
- Özel kopyalar `research/data/live-entry-review-2026-11-07/input/` altında;
  git-ignored. `.env`, kimlik bilgileri ve abone dosyası kopyalanmadı.
- Getiriler **coin fiyatına göre varsayımsal olay/fırsat getirisi**. Gerçek
  emir, dolum, dolar PnL, kaldıraçlı ROI veya portföy getirisi değildir.
- Tablolarda maliyet toplam **40bp = %0,40**; 20bp duyarlılığı JSON'da.
  USD-M funding `not_modeled`; funding dahil net kâr iddiası yok.
- Aynı mumda TP/SL sırası bilinmiyorsa stop önce; stop altı açılışta kötü
  açılış fiyatı. Stop mesafesi azami gerçekleşen zarar garantisi değildir.
- NO_ENTRY fırsat paydasında sıfır; eksik veri UNKNOWN, olgunlaşmayan PENDING.
  MAE/MFE çıkış mumunun tüm aralığını içerir, gerçekleşebilir dip/tepe dolumu değil.

## 1. P0–P5/Q1: bu tur yapılan yeni giriş/stop taraması

Yeni karşılaştırmanın hesabından önce
`PREREG_FORWARD_OI_ENTRY_STOP_2026-11-07.md` yazıldı. Daha önce görülmüş veri
üzerinde ikinci keşiftir; dokunulmamış OOS olarak sunulmaz.

Her kuralda **5 giriş × 2 hedef × 4 stop = 40**, toplam **280 kol**:

- İlk sonraki saat açılışı; +5dk; +15dk; 5dk teyit; 15dk teyit.
- Teyit, kapanmış ilgili pencerenin son kapanışı ilk açılıştan yüksekse
  sonraki mumda giriş; yoksa giriş yapılmaz.
- TP %2/%3; SL %1/%1,5/%2/%3. Ortak son saat ilk referans +4 saat.
- Aynı olay evreni ve 24 saat cooldown korunur; gecikmiş girişe ek süre verilmez.

Önceki hash kanıtlı resmi Binance USD-M arşivinden yalnız gerekli **1.458**
5dk günlük dosya yeniden okundu. Gereken 1.502 dosyanın 44'ü önceki donmuş
envanterde yok; fiyat uydurulmadı, yeni ağ çağrısı yapılmadı.
Format/kaynak: [Binance Public Data](https://github.com/binance/binance-public-data).

Takvim A: 21 Temmuz–25 Eylül; B: 25 Eylül–17 Ekim; C: 17 Ekim sonrası mevcut
kapsam. UTC sınırını aşan sonuç pencereleri A/B'den çıkarıldı. C daha önce
görülmüş dönemdir, yeni OOS değildir. A/B seçimi C sonuçları hesaplanmadan
dosyaya yazıldı. Seçim; iki dönemde pozitif net40 ve kontrole üstünlük,
minimum giriş/gün sayısı, stop mesafesine göre risk-normalizasyonu gerektirir.

| Kural | Tam ölçülen 4s olay | 40bp'de tüm dönem pozitif kol / 40 | A/B kararı |
|---|---:|---:|---|
| P0: ilk-10 yükselen, ≥%5 | 1.277 | 0 | 40 kolun hiçbiri iki dönemde pozitif değil |
| P1: P0 + hacim | 836 | 0 | Aynı |
| P2: P1 + OI artışı | 721 | 0 | Aynı |
| P3: P1 + OI ≥%2 | 396 | 0 | Aynı |
| P4: P3 + short hesap çoğunluğu | 45 | 4 | A/B örnek sayısı yetersiz |
| P5: P4 + funding yükselişi | 11 | 18 | A/B örnek sayısı yetersiz |
| Q1: OI düşüşlü squeeze vekili | 19 | 0 | A/B örnek sayısı yetersiz |

P0–P3'te toplam 20bp maliyetle de **40 kolun tamamı tüm dönemde negatif**.
P4'ün pozitif dört kolu da B ve C'de negatife dönüyor. Örneğin 5dk teyit,
TP2/SL1 toplamda +%0,057 fırsat getirisi gösterse de B ve C ayrı ayrı
−%0,525; bu dönemlerde sadece üçer giriş var. Bu sonradan seçilmiş olumlu
satır bir öneri veya yeni aday değildir. P5'te 11 olaydan çıkan yüksek
oranlar ve pozitif ortalamalar da doğrulama sayılmaz.

Önceden seçili TP3/SL1,5 planında fırsat başına net40:

| Kural | İlk giriş | +5dk | +15dk | 5dk teyit | 15dk teyit |
|---|---:|---:|---:|---:|---:|
| P0 | −%0,496 | −%0,475 | −%0,490 | −%0,241 | −%0,267 |
| P1 | −%0,412 | −%0,463 | −%0,496 | −%0,244 | −%0,265 |
| P2 | −%0,501 | −%0,491 | −%0,479 | −%0,172 | −%0,222 |
| P3 | −%0,468 | −%0,428 | −%0,399 | −%0,177 | −%0,192 |

**Daha az zarar, pozitif beklenti değildir.** Stopu genişletmek de tek başına
doğrulanmış çözüm çıkmadı. Takvim dolması bu olumsuz sonuçları geçerli stratejiye
dönüştürmez.

## 2. Canlı G1 bildirimleri: gerçekten neler ölçüldü?

221 arşiv G1 kaydını tek orana toplamadım: 84'ü yeni
`G1-prereg-2026-10-03-v3-fresh-ask` / `signal-reference-touch-1m-v2` grubunda.
**83 olgun, 1 bekleyen, olgun olup beş planı eksik 0.**
Gözlenen yeni olay aralığı 11 Ekim–6 Kasım, yaklaşık 26 gün.
Giriş, bildirilen ask'ten yapılmış varsayılmaz: Telegram tesliminden sonraki
ilk tam 1dk mumunun açılışı referanstır. Bunlar P4 veya eski sabit-89 G1 değildir.

Beş planda TP3/SL2, teslimden itibaren ortak 4 saat:

| Giriş | Girilen / 83 | Girişsiz | TP önce | Net40 / fırsat | Net40 / girilen |
|---|---:|---:|---:|---:|---:|
| Hemen, ilk tam dakika | 83 | 0 | %30,1 | −%0,830 | −%0,830 |
| 5dk bekle | 83 | 0 | %36,1 | −%0,550 | −%0,550 |
| 15dk bekle | 83 | 0 | %33,7 | −%0,619 | −%0,619 |
| 5dk teyit varsa | 45 | 38 | %35,6 | −%0,294 | −%0,543 |
| 15dk teyit varsa | 47 | 36 | %23,4 | −%0,637 | −%1,124 |

Tümünün 20bp maliyet sonrası ortalaması da negatif. Giriş yapılanların
medyan net40 getirisi her planda −%2,40.

- 5dk teyit fırsat ortalamasını 0,536 puan iyileştiriyor; keşifsel hafta-blok
  %95 fark aralığı [+0,008; +0,987]. Çoklu karşılaştırma düzeltilmiş kanıt değil;
  **mutlak getirisi hâlâ negatif**. 90 günlük ileri hazırlık kapısı geçmedi.
- Teyitle girilenlerde fiyat medyan olarak ilk girişten **%0,944 daha pahalı**.
  38 atlanan olayda hemen giriş 34 kayıp / 4 kâr üretirdi. Aynı anda koşulsuz
  5dk girişe göre ise 24 kayıp önleniyor ama 14 kazanç kaçırılıyor.
- 15dk teyitli fiyat medyan **%1,355 daha pahalı**. Teyitsiz kalanlarda aynı
  gecikmedeki 18 kazanç kaçıyor, 18 kayıp atlanıyor.
- Bekleme penceresinde ilk referansa göre +%3'e dokunan 5dk'da 7, 15dk'da
  21 olay var. Bunlar sonradan giren işlemin kazanmış sayılmasını sağlamaz.
- 83 olgun olayın 82'si kayıt anındaki BULL etiketinde, 1'i UNKNOWN. Farklı
  rejimlere genelleme yapılamaz; “boğa filtresi eklenirse düzelir” kanıtı yok.

Sonuç: teyit bazı kötü fırsatları eliyor; bu örneklemde daha ucuz veya kârlı
bir G1 girişi gösterilmiş değil. +%2'ye sonradan dokunma oranı, TP'nin stoptan
önce gerçekleşmesi ya da gerçek işlem başarısı değildir.

## 3. Canlı S1/S3/G2 ileri çıkış planları

Tablette kayıtlı aktivasyon **12 Ekim 2026 22:03 UTC**. 118 kabul edilmiş
olayın tümü tamamlanmış; bilinmeyen/bekleyen 0. Motor/config/evren/piyasa
kohortları birleştirilmedi; bu veride ilgili gruplar BULL etiketli.

| Strateji / evren | Olgun olay / giriş günü | Kontrol TP3/SL2 | Önceden sabitlenen alternatif | Alternatif net40 / fırsat |
|---|---:|---:|---|---:|
| S1 / extended59 / spot | 12 / 3 | −%0,886 | Aynı giriş, TP6/SL3 | **+%0,968** |
| S3 / core30 / spot | 12 / 9 | −%0,805 | 15dk teyit, TP3/SL3 | −%0,342 |
| S3 / core30 / spot | Aynı 12 | −%0,805 | 15dk teyit, +%3 etkinleşen %3 takip stopu | −%0,342 |
| G2 / fixed87 / USD-M | 94 / 17 | −%0,671 | TP4/SL3 | −%0,731 |
| G2 / fixed87 / USD-M | Aynı 94 | −%0,671 | +%6'da yarım çıkış, kalana %3 takip | −%0,788 |

S1 alternatifi şimdilik olumlu ipucu; sadece **üç giriş günündeki 12 olay**
bağımsız doğrulama değildir. Daha geniş stop gerçek zararı artırabilir.
S3 teyidi 12 fırsatın yalnız üçüne girmiş; kalan dokuz NO_ENTRY. Fırsat
ortalamasının iyileşmesini kârlı işlem modeli diye yorumlamamalıyız.
G2'de uzak hedef/kısmi satış geçmiş araştırmadaki olumlu sonucu bu yeni
örneklemde tekrarlamadı. Hiçbiri 90 gün / 30 olgun giriş / 14 giriş günü
kapısını tümüyle geçmiyor.

## 4. Henüz tamamlanmamış kapsam — gizlenmeyen açıklar

- **G1 ATR çıkış gölgesi:** 16 kayıt, 15 tam, 1 aktif; 4 gün, 1 hafta.
  Ön-kayıt 30 tam olay / 20 gün / 4 hafta istiyor. Bu kapıdan önce TP2,
  yarım TP2, TP10 ve süre çıkışını sıralamak yasak; rapor yalnız sayıları verdi.
- **S2:** 2 Ekim tarihsel çalışmasındaki 144 plan A/B maliyet stresini
  geçmemişti. Son 18 türev olayı / 5 filtre olayı da ayrı araştırma; bu tur
  S1/S3/G2 canlı çıkış deneyine S2 eklenmedi. Yeni optimum S2 ilan edilmedi.
- **S1+S4:** ayrı spot/24s hesap-ileri protokolü var. S1/extended59 sonucu
  buraya veya kaldıraçlı vadeli işleme aktarılamaz; bu tur o protokol yenilenmedi.
- **S5/S6/DL1:** canlıca bildirim veya fiyat takip kaydı bulunması, her biri
  için yeterli giriş/stop deneyi bulunduğu anlamına gelmiyor. Bu tur onlar
  için başarı oranı veya optimum stop üretmedim. Özellikle DL1 başka borsada
  short/delist dolumu olmadan bu LONG fiyat deneyiyle değerlendirilemez.

## Sonraki kararlar

1. P0–P5/Q1 için yeni bildirim **açma**: mevcut tarama kabul edilebilir aday
   seçmedi. Mevcut araştırma radarını doğrulanmış alım önerisiyle karıştırma.
2. G1'de 5dk teyidi yalnız sabit ileri takipte tut. Yeni filtreyi sırf kaybı
   azaltıyor diye canlıya alma; mutlak net ve giriş yapılan olayları da ölç.
3. S1'in uzak hedef adayını aynı kuralla, daha fazla bağımsız günde takip et.
   Şimdiki olumlu üç günü nihai plan seçmek için kullanma.
4. G1 ATR çıkış kapısını koru. Yeterli olay/gün geldiğinde maliyet, eşlenmiş
   fark, kötü kuyruk ve büyük hareketlere bağımlılık birlikte incelensin.
5. Yeni bir aday değiştirilirse yeni sürüm ve ileri dönem başlat; aynı C
   dönemine tekrar tekrar bakarak “doğrulandı” etiketi verme.

Kullanıcının bu rapor için tablette yapması gereken işlem yok. Araştırma
dosyaları yerelde, özel veri klasörü git-ignored; GitHub'a gönderilmedi.

## Yeniden üretim ve doğrulama

```powershell
.\.venv\Scripts\python.exe -X utf8 research/review_live_execution_snapshot.py --source C:\Users\serha\Documents\Trade1-Backup --output research/data/live-entry-review-2026-11-07
.\.venv\Scripts\python.exe -X utf8 research/review_forward_oi_entry_stop.py --parent research/data/forward-oi-review-2026-11-07 --output research/data/forward-oi-entry-stop-2026-11-07
.\.venv\Scripts\python.exe -X utf8 tests/run_isolated.py
```

Yeni testler: kapalı mum teyidi, gecikmiş giriş/ortak son saat, stop-first,
gap fiyatı, purge, eksik/pending ayrımı, A/B dışından seçim yapılamaması,
deterministik istatistik ve hash/secret sınırı. **9 yeni test geçti.**
Projenin `.env`, canlı state ve ağdan arındırılmış test çalıştırıcısında
**66 paket, 0 başarısız**; Windows'ta Termux Widget paketinde 4 test skip.
Doğrudan aynı süreçte toplu unittest denemesi test import/yapılandırma
izolasyonu sorunları verdi; aynı paketler proje usulü ayrı/izole süreçte geçti.

Kaynak/motor/protokol hash'leri iki çalışmanın `source_evidence.json` dosyalarında.
`signal_bot.py`, `g1_entry.py`, `execution_shadow.py`, `execution_shadow_store.py`
ve `shadow_experiments.py` için çalışma ağacı diff'i boş. Kullanıcının önceki
değişiklikleri korunmuştur; canlı strateji veya bildirim davranışı değiştirilmedi.
