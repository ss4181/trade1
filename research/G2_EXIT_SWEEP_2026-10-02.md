# G2 için TP/SL araştırması — 2 Ekim 2026

**Araştırma adayı: TP %4 / SL %3, azami 24 saat.** Yalnız ilk iki eski dönemle
seçilen bu ayar, daha sonraki eski C döneminde mevcut TP3/SL2'den iyi görünüyor.
Gelecekte en iyi veya güvenilir olduğu kanıtlanmadı; canlı ayarlar değiştirilmedi.
Tüm geçmişe bakıp maksimumu seçersek TP5/SL3 önde; bu ayrı bir geriye dönük
uydurma sonucudur, aday seçiminin yerine geçirilmedi.

## Deney

Önce [protokol](PREREG_G2_EXIT_SWEEP.md) kaydedildi. Aynı 252 olay, 67 sözleşme,
66 ayrı sinyal günü ve 460 günlük checksum-doğrulanmış 1dk dosyası kullanıldı.
Giriş kapanış+60dk ve 24s takip korunuyor. Eksik/reddedilen olay yok.

TP = %1 / 1,5 / 2 / 2,5 / 3 / 4 / 5 / 6; SL = %0,75 / 1 / 1,5 / 2 / 2,5 / 3:
**48 kombinasyon**. Aynı mumda TP+SL için stop önce, stop altı açılışta açılıştan
çıkış kuralı sabit. Bu veride belirsiz çift-dokunmalı çıkış görülmedi.

Toplam %0,20 işlem maliyeti temel varsayım, %0,40 hassasiyet. Önceki dar
karşılaştırmadan farklı olarak bu tur **tarihsel Binance funding** de dahil:
long ödemeleri düşülür, kesin elde tutulan aralıkta negatif funding kredi sayılır.
Giriş/çıkış dakikasındaki belirsizlik maliyet yönünde ele alınır. Sonuçlar Binance
fiyat/fonlama senaryosudur; Hyperliquid limit/ALO dolumu, kaçan giriş veya o
borsanın funding'i test edilmedi. Ücretler kullanıcının gerçek komisyon oranı değil.

## Nasıl seçildi?

- A: 97 olay / 23 gün; B: 84 / 21. Her ayarın kötü olan dönemindeki %0,40
  maliyet sonrası **stop riski başına ortalama** hesaplandı. Komşu grid ayarları
  da seçim puanına dahil edildi. 48 ayardan 12'si her iki dönemde bu masrafla
  pozitif ortalama verdi.
- Seçim: TP4/SL3. Kimliği `frozen_selection.json` içine **C hesaplanmadan önce**
  kaydedildi. C'ye bakıp ikinci aday seçilmedi.
- C: 71 olay / 22 gün, 20 Ağustos–11 Eylül 2026 girişleri. A/B sonuç pencereleri
  C'ye taşmıyor. Ancak C dahil tüm bu dönemler daha önce incelenmişti: **yeni
  OOS veya temiz bağımsız doğrulama değildir**.

## Sonuçlar: bütün eski olaylar

| Ayar | TP stop öncesi | Net pozitif sonuç | Ortalama net (%0,20 maliyet) | Ortalama net (%0,40 maliyet) |
|---|---:|---:|---:|---:|
| TP3 / SL2 (mevcut) | %40,87 | %46,03 | +%0,081 | −%0,119 |
| TP2 / SL2 | %54,37 | %55,56 | +%0,066 | −%0,134 |
| **TP4 / SL3 (A/B seçimi)** | **%40,48** | **%51,19** | **+%0,352** | **+%0,152** |
| TP5 / SL3 (tüm-geçmiş maksimumu) | %31,35 | %48,41 | +%0,390 | +%0,190 |

Ortalamalar fonlama dahil **olay başına fiyat getirisi** senaryosudur; portföy,
hesap, günlük veya kaldıraçlı ROI değildir. Net pozitif oran TP oranından farklı:
hedefe ulaşmadan 24s sonunda kârla kapanan olaylar da olabilir.

TP4/SL3'te 102 TP, 101 stop, 49 süre sonu var. Tüm çıkışların medyan süresi
501,5 dakika (8s 21,5dk); yalnız TP olanların medyanı 364,5 dakika.
Bu ayar birkaç dakikalık scalping çözümü değil.

## Seçimden sonraki eski C dönemi

| Ayar | TP stop öncesi | Ortalama net (%0,20 maliyet) | Ortalama net (%0,40 maliyet) |
|---|---:|---:|---:|
| TP3 / SL2 | %39,44 | −%0,054 | −%0,254 |
| TP2 / SL2 | %57,75 | +%0,155 | −%0,045 |
| **TP4 / SL3** | **%43,66** | **+%0,247** | **+%0,047** |
| TP5 / SL3 — seçimde kullanılmadı | %38,03 | +%0,495 | +%0,295 |

Seçili adayın mevcut ayara göre farkı C'de +0,30083 yüzde puan. C yalnız 22
ayrı sinyal günü içerdiğinden protokoldeki 28 gün kapısı geçilmedi; bootstrap
aralığı verilmedi. **İstatistiksel üstünlük veya gelecek başarı garantisi yok.**

Geniş masraf varsayımında adayın marjı çok ince: C ortalaması +%0,047.
Fonlama katkısını çıkardığımızda aynı %0,40 masrafla C ortalaması −%0,018 olur.
Başka borsada farklı fonlama/komisyon bunu tersine çevirebilir.

## Risk ve hassasiyet

- Stop %2'den %3'e çıkıyor: aynı pozisyon büyüklüğünde planlanan stop kaybı
  %50 artar. Eşit nominal stop riski karşılaştırması için büyüklük eski miktarın
  2/3'üne iner; bu oran kaldıraç veya tasfiye güvenliği önerisi değildir.
- TP4/SL3'te ortalama en kötü %10 net sonuç −%3,208; en kötü tek olay −%3,220.
  Sinyal sırasına göre art arda 9 negatif sonuç görüldü. Bunlar eşzamanlı
  pozisyonları birleştiren portföy drawdown hesabı değildir.
- C'de komşu TP4/SL2,5 ayarı %0,40 masrafla −%0,131; TP3/SL3 −%0,164.
  Dolayısıyla ilk iki dönemdeki komşuluk tutarlılığı ileri eski dönemde tüm
  komşulara yayılmıyor; çok sağlam/geniş bir optimum bulunduğu söylenemez.
- SL %3 aranan aralığın sınırında. Sonucu gördükten sonra daha geniş stop
  aramadık; “evrensel en iyi” değeri bulduğumuz iddia edilmiyor.

## Kullanıcı için anlamı

İleri izlemeye alınacak aday **%4 hedef / %3 stop / 24 saat** olabilir.
LONG giriş referansı E ise hedef `E × 1,04`, stop `E × 0,97` olur.
Örnek olarak E=100 ise 104 ve 97; bu herhangi bir coin için güncel giriş önerisi
değildir. Gerçek dolum fiyatı ve işlem yapılan borsanın fiyat adımı ayrıca gerekir.

Bu sonuçla botun TP/SL'sini veya kişisel hedefini otomatik değiştirmedik.
Sonraki doğru adım: TP4/SL3 adayını sabitleyip **yeni ileri dönem** G2 olaylarında
mevcut TP3/SL2 ile eş zamanlı sanal ölçmek; gerçek borsanın masrafları, fonlaması
ve dolumları ayrıca kaydedilmeden kazancı kesin varsaymamak.

## Dosyalar ve yeniden üretim

- [sweep_g2_exits.py](sweep_g2_exits.py): çevrimdışı tarama, seçimi C'den önce dondurur.
- [test_g2_exit_sweep.py](../tests/test_g2_exit_sweep.py): 7 test geçti; eski TP3/SL2
  paritesi, değişken stop, gap, funding işareti/zaman sınırı/kapsamı ve C'nin
  seçime girmemesi doğrulandı.
- Sonuçlar `research/data/g2-exit-sweep-2026-10-02/`: plan, dondurulmuş seçim,
  48 ayarın tüm dönem istatistikleri, olay bazlı sonuçlar ve kaynak hash'leri.
- `report.json` SHA-256:
  `6e768de30961a2a39099a70c251803410cc31e4fd199891eb99af200f5fd4281`.

```powershell
.\.venv\Scripts\python.exe research/sweep_g2_exits.py --funding C:/Users/serha/.codex/worktrees/7270/trade1/research/data/coinalyze/study-2026-09-13/funding
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_g2_exit_sweep.py
```

Yeni veri indirilmedi. Ham önceki olaylar, dakika önbelleği ve funding arşivi
bilgisayarda hazırdı; bu komutlar botu import etmez ve Telegram'a mesaj göndermez.

Metodoloji: çok sayıda ayardan geçmiş maksimumunu seçmek geleceğe ilişkin
kanıt değildir ([Bailey vd.](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)).
Funding kaynağı: [Binance resmi API açıklaması](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History).
