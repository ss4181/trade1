# G1: son beş başarı ve giriş fiyatı denetimi

3 Ekim 2026 · Canlı sinyal değişikliği, emir veya yeni OOS sonucu değildir.

## Sonuç ve önceki değerlendirmeye düzeltme

**Güncel G1'de 5/5 hedef başarısı var. Eski sabit 89-coin testinin negatif
sonucunu bunun yerine kullanmak yanlıştı.** Güncel bildirimin +%2/+%3'e
dokunması, dört saat sonunda getirisi ve stoplu işlem sonucu farklı ölçülerdir.
Bu çalışma yalnız güncel G1 bildirimlerini aynı USD-M kontratının 1dk fiyatıyla
yeniden kontrol eder. Başka stratejinin ayarı G1'e aktarılmadı.

Kullanıcı mesajında olay kimlikleri yoktu. Aşağıdaki açıkça tarihli beşli,
kayıtlardaki ardışık başarılı seridir; kullanıcının gördüğü ekranın olay
kimliklerini bildiğimiz iddia edilmiyor. 3 Ekim'de yeni sinyaller geldiği için
hareketli “son beş” artık bu grupla aynı değildir.

## Veri ve bağımsız kontrol

- Gerçek pano kaynağı: [trade1-data/data.json](https://raw.githubusercontent.com/ss4181/trade1/trade1-data/data.json).
  Pages kökündeki eski `data.json` 6 Ağustos görüntüsüydü; güncel kaynak değildir.
- Dondurulan görüntü: **3 Ekim 2026, 21:00:19 TRT** / 18:00:19 UTC.
  110 G1 kaydından 73'ünde teslim kanıtı var.
- Teslim kanıtlı **son 20** olay başarıya göre elenmeden seçildi: 26 Eylül–3 Ekim.
  19 olgun olay, 8 olay günü; 1 olay henüz bekliyor. Eksik 1dk fiyat yolu yok.
- [Binance resmi USD-M public klines](https://github.com/binance/binance-futures-connector-python/blob/main/binance/um_futures/market.py)
  üzerinden 20 kısa 1dk pencere alındı. REST yalnız fiyat okudu; hesap anahtarı
  veya emir kullanılmadı. Bu küçük güncel pencere için günlük arşivin yayımlanmasını
  beklemek yerine her olay için tek istek yeterli oldu.
- 1dk mumlardan mevcut 5dk izleyici yeniden oluşturuldu: **20 olayın tamamında
  dört hedefin dokunma/miss durumu ve dokunulan 5dk mum zamanı pano ile eşleşti.**
  Dolayısıyla aşağıdaki fark aynı ölçümü yanlış toplamaktan değil, başlangıç
  dakikası ve giriş referansı farkından kaynaklanıyor.
- Ham yanıtlar, parametreler ve SHA-256 bilgisayardaki git-ignored araştırma
  klasöründe. Snapshot SHA-256:
  `86c0024553aeded7f591f2fca3babe59ac6009f8c39e48b79006713e56035df8`.

## 1–2 Ekim'deki ardışık beşli

Tüm zamanlar TRT. “İlk tam dakika”, Telegram'ın tesliminden sonraki tam 1dk
mum açılışıdır; kullanıcının gerçek dolumu değildir. Hedefler dört saat içinde,
stop şartı olmadan ölçüldü. Yüzdeler coin fiyat değişimi, kaldıraçlı ROI değil.

| Olay / bildirim zamanı | Bildirim referansı | İlk tam dakika açılışı | +%2 / +%3 dokundu mu? | Referanstan +%2 öncesi düşüş | İlk tam dakika girişinden +%2 öncesi düşüş |
|---|---:|---:|---|---:|---:|
| MOVR · 1 Ekim 16:00 | 2,8882 | 2,8929 | İkisi de evet | −%14,47 | −%14,61 |
| SYN · 1 Ekim 18:00 | 0,18641 | 0,19021 | İkisi de evet | −%1,76* | −%3,73 |
| US · 1 Ekim 20:00 | 0,035125 | 0,034894 | İkisi de evet | −%1,45 | −%0,80 |
| CAP · 1 Ekim 20:00 | 0,08463 | 0,08478 | İkisi de evet | %0,00 | −%0,18 |
| CT · 2 Ekim 11:00 | 0,60391 | 0,60737 | İkisi de evet | −%1,87 | −%2,43 |

*SYN referans hedefi ilk tam dakikanın açılışında zaten aşılmıştır. Aynı 1dk
mumun tüm low'sunu içeren −%1,76 muhafazakâr sınırdır; bu düşüşün referans
hedefinden önce olduğu söylenemez. Denetim JSON'unda hedef mumunu hariç/dahil
iki MAE sınırı ayrı saklanır. MOVR'un −%14,47 düşüşü ise hedef mumundan **önce**
gerçekleşti; yalnız mum içi sıra belirsizliği değil.

Bu beş olayın hepsi fiyat hedefini görmesine rağmen:

- Bildirim referansından varsayımsal TP%2/SL%2: **4 hedef, 1 stop**.
- İlk tam dakika açılışından TP%2/SL%2: **2 hedef, 3 stop**.
- İlk tam dakika açılışından TP%3/SL%3: **3 hedef, 2 stop**.

Bu beşlide stop/TP aynı 1dk mumda belirsiz değildi. Bununla birlikte gerçek
dolum, spread, emir gecikmesi ve funding kaydedilmediğinden gerçek işlem
kârı iddia edilmiyor. **5/5 dokunma, %100 işlem güvenilirliği değildir.**

## Girişte tespit edilen sorunlar

### 1. Fiyatlar aynı şey değil

`scan_g1()` önce toplu USD-M ticker'ı alıyor, sonra mum/OI/long-short koşullarını
kontrol ediyor. Bildirimdeki `price`, o toplu ticker'ın `lastPrice` değeri.
Telegram teslim anındaki alış fiyatı veya gerçek emir dolumu değil. Koşullar
kontrol edilirken fiyat hareket edebilir; kod teslim öncesi taze ask fiyatı
almıyor. Önbellekteki `notification_quote` da ayrı alan; hedeflerin girişini
değiştirmiyor.

İncelenen 20 olayda referans fiyat **teslim dakikasının fiyat aralığındaydı**;
yanlış kontrat/1000-kat ölçek hatasına rastlanmadı. Bu kontrol ticker'ın tam
hangi saniyede geçerli olduğunu veya o fiyattan dolum alınabileceğini kanıtlamaz.
İlk tam dakika açılışıyla fark −%0,86…+%2,04; mutlak farkın medyanı %0,255.
SYN'de sadece bir dakikaya geçiş, %2 hedef kadar fiyat farkı yaratmış.

Pano olgun kayıtlardaki `entry` için saatlik performans açılışını kullanırken,
kişisel hedefler `price_target.entry_ref` yani bildirim referansını kullanıyor.
Bu iki farklı başlangıcı tek “giriş fiyatı/başarı” gibi yorumlamak hatalı.

### 2. G1'de bir saat daha bekleme kuralı yok

G1 koşulu kapanmış saatlik mumdan hesaplanıyor. “Sonraki 1s açılışı”, bu mumun
bitişindeki yeni saattir; Telegram geldikten **bir saat sonrası değildir**.
Bu 20 bildirimin teslimi koşul kapanışından 8–15 saniye sonra.
G2'nin koşul kapanışından +60dk sonraki planı G1'e taşınmamalı.
Kapanmış koşulu bilerek kapanıştan beş dakika önce kesin bildirmek mümkün değil.

### 3. İlk beş dakikada ölçüm kör noktası var

Mevcut hedef izleyici, bildirimden önce oluşmuş high'ı başarı saymamak için
teslimi içeren 5dk mumu **tamamen atlıyor**. Güvenli ancak kaba bir yaklaşım:
örneğin 13:00:10 teslim için izleme 13:05'ten başlıyor. Aradaki meşru hedef veya
düşüş kaçabilir.

**30 Eylül MOVR:** teslim 13:00:09 TRT, 1dk veride referanstan +%2'ye
13:01–13:02 arasında, +%3'e 13:02–13:03 arasında dokunuyor. Mevcut 5dk takip
13:05'ten başladığından +%2'yi kaçırıp dört saat sonunda başarısız gösteriyor.
Dolayısıyla 1 Ekim akşamındaki CAP/US/SYN/MOVR(1 Ekim)/MOVR(30 Eylül) beşlisi
de 1dk fiyat ölçümünde 5/5, mevcut 5dk hedef kaydında 4/5.

1dk ile bile teslimi içeren ilk kısmi dakikanın sırası bilinmiyor. Bu denetim
o dakikayı da saymaz; tam saniye/gerçek dolum için trade/quote arşivi gerekir.
Eski hedef sürümüne yeni sonuçları sessizce yazıp istatistikleri karıştırmadık.

## Daha geniş son grup ve giriş karşılaştırması

19 olgun olayın **17'si (%89,5)** bildirim referansından +%2'ye 1dk yolda ulaştı.
Mevcut 5dk başlangıçla 16/19 (%84,2); fark yukarıdaki 30 Eylül MOVR.
Referans +%3 dokunması 15/19 (%78,9). İlk tam dakika açılışından iki hedef de
17/19; hedef fiyatları farklı olduğu için bu iki oran aynı ölçü değildir.

Kural çeşitleri fiyatları indirmeden önce [protokole](PROTOCOL_G1_LIVE_ENTRY_AUDIT_2026-10-03.md)
yazıldı. Bu yine de yeni OOS değildir; önceki pano sonuçlarını zaten görmüştük.

| Giriş yaklaşımı | Giriş / 19 fırsat | TP%2, SL%2'den önce | İşlem başına ortalama, %0,40 maliyet sonrası / funding hariç |
|---|---:|---:|---:|
| İlk tam 1dk açılışı | 19 | 10/19 · %52,6 | −%0,295 |
| Bundan 5dk sonraki açılış | 19 | 11/19 · %57,9 | −%0,084 |
| Bundan 15dk sonraki açılış | 19 | 13/19 · %68,4 | +%0,337 |
| İlk 5 tam dakikada kapanış teyidi | 4 | 4/4 | +%1,600 |

Teyit: son kapanış ilk açılıştan ve önceki kapanıştan yüksek; son low önceki
low'dan düşük değil. Teyit gelmeyen **15 fırsatta giriş yok**. Teyitli satırın
%100'ü, tüm sinyallerin %100 kazandığı veya doğrulanmış filtre bulunduğu anlamına
gelmez; yalnız dört gerçekleşme var. Karşılaştırma yalnızca 8 gün/19 olayda.
15dk bekleyişin daha iyi görünmesi de evrensel “15dk bekle” kuralı değildir.

TP%3/SL%3 duyarlılığında ilk dakika 12/19, +5dk 14/19, +15dk 13/19 hedef-önce
verdi. Hangi satır güzel görünüyorsa onu seçmek yerine daha geniş, farklı rejimli
dönem ve yeni ileri veri gerekir. En iyi giriş/TP/SL bulundu iddiası yok.

Tüm kapanışlar teslim +4s ile sınırlı; bekleyen girişe fazladan süre verilmedi.
Ücret+kayma varsayımları %0,20 ve %0,40 ayrı çıktılandı. Funding `not_modeled`;
fiyat dokunmasını ölçmeye engel değil, funding dahil net kâr iddiasına engel.

## Bütün G1 için yayımlanmış oranlar

Bu bölüm son 20'nin 1dk yeniden ölçümünden ayrı, mevcut panonun **5dk** yöntemidir.
73 teslim kanıtlı olayın 64'ü uyumlu/olgun/tam yol; 1 bekleyen, 8 uyumsuz/eksik.

| Hedef | Olgun başarı / olay | Dokunma oranı |
|---|---:|---:|
| +%2 | 52/64 | %81,25 |
| +%3 | 44/64 | %68,75 |
| +%5 | 40/64 | %62,50 |
| +%10 | 19/64 | %29,69 |

64 olayı 1dk ile yeniden hesapladığımız iddia edilmiyor. Eksik sekiz kayıt başarı
veya başarısızlık sayılmadı. Son beşli başarısını küçümsemek de, bütün G1 için
%95+ gelecek başarı olasılığı gibi sunmak da yanlış.

## Ne değişti, sonraki doğru adım ne?

- `audit_g1_live.py`: doğru public kaynak, teslim/tekrar/eksik/pending ayrımı.
- `audit_g1_entries.py`: 1dk bağımsız fiyat kontrolü ve sabit giriş karşılaştırması.
- `tests/test_g1_live_audit.py`: **21 yeni test**; tüm izole proje paketi
  **39/39 başarılı**. Testler canlı dosyalar/Telegram/ağdan izole çalıştı.
- Önceki tüm-strateji raporuna güncel G1 kapsam düzeltmesi eklendi; eski gerçek
  sonuçlar silinmedi. README'de bu rapor bağlantısı var.
- **Bu denetimde canlı sinyal/strateji, bildirim veya emir kodu değiştirilmedi;
  push/deploy yok.** Önceden bulunan G2 değişiklikleri korundu.

Uygulama için önerilen ayrı çalışma: bildirimde koşul referansı, taze fiyatın
zamanı/yaşı ve gerçek dolumun bilinmediğini ayırmak; kişisel hedefin başlangıcını
seçilen girişe bağlamak; bildirim sonrası ilk dakikaları ayrı **ölçüm sürümünde**
takip etmek. Taze quote, gerçek dolum değildir. G1 koşulları korunarak bu giriş
adayları gölgede ölçülmeli; dört/beş kazanç üzerinden canlı filtre/stop seçilmemeli.

Tekrar çalıştırma (mevcut dondurulmuş yerel snapshot/cache ile, ağsız):

```bash
python research/audit_g1_live.py --output research/data/g1-live-audit-2026-10-03
python research/audit_g1_entries.py
python tests/run_isolated.py
```

Eksik fiyat cache'i için `audit_g1_entries.py --download` public fiyatları indirir.
Güncel pano almak için `audit_g1_live.py --fetch --output <yeni-klasor>` kullan;
bu raporun dondurulmuş snapshot'ını yeni bir tarihle üzerine yazma.
