# G1: hedefe dokunmak, stoplu sonuç ve toplam kârlılık — 8 Kasım 2026

## Düzeltilen çıkarım

Önceki giriş/stop raporundaki **%30,1**, G1'in genel +%3'e dokunma oranı
değildi: ilk tam dakika açılışıyla **TP%3'ün SL%2'den önce gelme oranıydı**.
Bu sonucu G1'in tüm çıkış planlarının başarısızlığı olarak genişletmek doğru
olmaz. Hedefi sık gören ama az sayıda büyük kayıpla bozulan yapı ayrıca
incelenmeliydi. Bu denetim o açığı kapatır; önceki sayıları sessizce değiştirmez.

## Veri ve bağımsız kontrol

- Aynı sabit kohort: 11 Ekim–6 Kasım 2026, 83 olgun yeni-v3 G1 olayı.
  Yedek zamanı 6 Kasım 22:28 UTC; 1 bekleyen olay olgun sonuçlara alınmadı.
  8 Kasım'a kadar gelen bütün yeni sinyallerin raporu değildir.
- Olay state'i önceki manifest SHA-256 kanıtıyla tekrar doğrulandı. Bildirim
  anındaki özellikler hash-doğrulanan `signals.log` içinden 83/83 olaya eşlendi;
  yalnız izinli sayısal özellikler çıktıya alındı. Sırlar/alıcılara ait alanlar yok.
- 83 kısa fiyat penceresi resmi Binance USD-M `/fapi/v1/klines` REST kaynağından
  8 Kasım'da bağımsız alındı. Sadece bu 4 saatlik güncel pencereler gerektiğinden
  tüm günlük arşivi indirmek yerine olay başına tek public istek kullanıldı.
  Hesap/API anahtarı, emir veya Telegram kullanılmadı.
- 83/83 pencere tam; hesapta **19.837 tam 1dk mum** kullanıldı. Yanıtlar,
  parametreler, indirme zamanı ve SHA-256 özel `minute_cache` klasöründe.
- Ask bazlı hedef durumu/zamanı ve önceki ilk-dakika TP3/SL2 sonuçları yeniden
  hesaplandı: **249 karşılaştırmada 0 uyuşmazlık**. Ayrıca 166 stopsuz
  TP2/TP3 sonucu ayrı basit hesapla doğrulandı.
- OHLC biçimi ve USD-M kaynak bağlantısı:
  [Binance Public Data](https://github.com/binance/binance-public-data).

## Tanımlar: kârın hesabında bütün olaylar var

Giriş referansı ayrı tutulur: (a) Telegram'daki ask, gerçekleşmiş dolum değil;
(b) teslimden sonraki ilk tam 1dk mumunun açılışı, yine gerçek dolum değil.
İlk kısmi dakika bilinmez; önceki ölçümle aynı başlangıç ve bitiş korunur.

Yeni karşılaştırma **sabit fiyat stopu olmadan TP2 veya TP3**:
hedefe ulaşırsa hedef fiyatında; ulaşmazsa teslimden itibaren dört saatin
son tam dakika kapanışında çıkış. Bu süre kullanıcının sonsuza kadar bekleme
planı değildir. Süresiz açık zararı kâr hesabından çıkarmak veya hedefe bir gün
mutlaka gelecek varsaymak geçerli bir toplam kârlılık ölçümü değildir.

Hesaplar aynı büyüklükte varsayımsal olayların coin fiyat getirileridir;
gerçek portföy, dolar PnL veya kaldıraçlı ROI değildir. Funding **not_modeled**,
tasfiye/mark-price/pozisyon büyüklüğü modellenmedi. Stopsuz plan, özellikle
kaldıraçta uygulanması önerilen bir plan değil, muhasebe karşılaştırmasıdır.
Maliyet 12/20/40bp ayrı varsayımlar; gerçek kullanıcı komisyonu iddiası yok.

## 1. Hedefe dokunma gerçekten daha yüksek

İlk tam dakika açılışı referansı, 83 aynı olay:

| Fiyat hedefi | Hedefe ulaşan | Dokunma oranı | Stopsuz 4s brüt ortalama | 12bp sonrası ortalama | 20bp sonrası | 40bp sonrası |
|---|---:|---:|---:|---:|---:|---:|
| +%2 | 61/83 | **%73,49** | −%0,0448 | −%0,1648 | −%0,2448 | −%0,4448 |
| +%3 | 52/83 | **%62,65** | −%0,3379 | −%0,4579 | −%0,5379 | −%0,7379 |

Bildirim **ask** referansıyla oranlar farklı: TP2 58/83 **%69,88**;
TP3 51/83 **%61,45**. Ask'ten stopsuz TP2 net40 ortalaması −%0,7522.
Referansları veya eski v1/v2 olaylarını aynı başarı paydasında birleştirmedim.

İlk tam dakika girişinde TP2/SL2 net40 ortalaması −%0,6496; TP3/SL2
−%0,8303. Yani **dar stopun G1'de sonucu kötüleştirebildiği** burada da görülüyor.
TP2'yi sonunda gören 61 olayın 26'sında hedef mumundan *önce* −%2 veya daha
fazla düşüş; sekizinde −%5 veya daha fazla düşüş var. Bu yalnız aynı mumun
high/low sırası belirsizliği değil. TP2 öncesi en kötü düşüş −%10,818.

## 2. Yüksek isabet varken neden toplam eksi?

İlk-dakika / TP2 / fiyat stopsuz / 4s planında:

- 61 hedef kazancı: `61 × 2 = +122,000` yüzde-puan.
- Hedefi görmeyen 22 kapanış: toplam `−125,722` yüzde-puan;
  bunların ortalaması **−%5,715**. Bir küçük pozitif süre kapanışı da dahildir.
- Toplam `−3,722 / 83 = −%0,0448` brüt olay ortalaması; maliyet sonradan düşer.

Bu yüzde-puan toplamı hesap/portföyün −%3,722 kaybettiği iddiası değildir.
Eşit olay büyüklüğü varsayımı altında neden ortalamanın negatif olduğunu
gösteren muhasebedir.

En kötü üç dört-saat kapanışı:

| Olay | İlk dakika referansından, TP2 gelmeyince 4s kapanış |
|---|---:|
| SUSDT, 13 Ekim | −%21,545 |
| IDOLUSDT, 30 Ekim | −%21,254 |
| EVAAUSDT, 1 Kasım | −%17,591 |

Bu üçü toplam −60,389 yüzde-puan getiriyor. **Üçünü sonradan kusursuzca
çıkarabilseydik**, kalan 80 olayın 40bp sonrası ortalaması **+%0,3083** olurdu.
Bu, kullanıcının “büyük kayıpları ayırma” fikrinin önemli olduğunu destekleyen
bir teşhistir; önceden kullanılabilir filtre bulunduğunu kanıtlamaz.

Diğer açık karşı örnek: bildirim anında ilk-3 yükselen grubunda 35 olayın
31'i TP2 görmüş (**%88,6**), ama stopsuz 4s net40 ortalaması **−%0,380**.
Yüksek dokunma yüzdesi tek başına zarar edilemez anlamına gelmiyor.

## 3. Büyük kayıpları girişteki verilerle ayırma denemesi

Sonuçlar hesaplanmadan altı kaba eşik sabitlendi: 24s artış %20, hacim 10x,
OI1s %10, LS 0,5, spread 10bp, sıra ilk-3. Bunlar daha önce görülmüş veri
üzerinde **keşif gruplarıdır**, eğitim/test başarısı veya yeni canlı filtre değil.
Filtre dışındaki kazançlar da sayılır; yalnız kaybeden coinler silinmez.

En dikkat çeken ayrım, bildirimden önceki 24s artışta:

| Girişte bilinen 24s artış | N | TP2 oranı | TP2 gelmeyen ve 4s kaybı ≥%5 olan | Net12 ort. | Net40 ort. |
|---|---:|---:|---:|---:|---:|
| ≥%20 | 45 | %82,2 | 6 | −%0,492 | −%0,772 |
| <%20 | 38 | %63,2 | 1 | **+%0,222** | −%0,058 |

Bu ayrım yedi büyük kaybın altısını riskli gruba koyuyor; fakat **37 hedef
kazancını da aynı gruba koyuyor**. Daha yüksek isabetin daha iyi kâr olmadığı
burada tekrar görülüyor. Alt grubun 12bp'de artıya, 40bp'de eksiye geçmesi
maliyet ve likiditeye duyarlı olduğunu gösterir; “%20'yi geçeni kapat” emri değil.

Diğer tekil özellikler (hacim, OI, LS, spread, sıra) de bu örneklemde sağlam
bir pozitif maliyet-stres sonucu üretmedi. Spread≥10bp grubunda tek olay,
LS<0,5 grubunda üç olay var; anlamlı ayrım iddiası yapılamaz. Altı karşılaştırma,
az sayıda büyük kayıp ve aynı verinin önceki kullanımı aşırı uyum riski taşır.

**Sonuç:** “G1 tamamen işe yaramıyor” doğru çıkarım değil. “G1 sık hedef
görüyor; nadir fakat büyük kayıpları önceden sınırlayan, iyi toparlanmaları
gereksiz yere kesmeyen ve maliyeti karşılayan bir yönetim planı henüz
doğrulanmadı” daha doğru çıkarım. Ne stopsuz kalma ne stopu körlemesine
genişletme öneriliyor.

## Devam sınırı

Bir sonraki sınırlı deney, toplam kaybı azaltmayı hedeflemeli: girişte bilinen
aşırı uzama/likidite özellikleri ve gerekirse giriş sonrasında yalnız kapanmış
veriyle bir riskten çıkış kuralı; kaçırılan kazançlarla birlikte ölçülmeli.
Önce iyi görünen kuyruğu silip ardından aynı veriyi doğrulama diye kullanmamak
için kurallar dondurulup yeni ileri olaylarda sınanmalı. Bu tur bu filtreler
canlıya eklenmedi; yeni model eğitildiği veya uygulanabilir kazanç garantisi
bulunduğu iddia edilmiyor. Önceden kayıtlı G1 ATR çıkış deneyinin erken
inceleme kapısı değiştirilmedi/açılmadı.

## Dosyalar ve test

- `research/audit_g1_profit_definition.py`: salt araştırma; bot/secret import etmez.
- `tests/test_g1_profit_definition.py`: hedef/stop ayrımı, büyük kayıp muhasebesi,
  fiyat referansı, aynı mum belirsizliği, eksik veri ve gelecekteki özellik koruması.
- 7 yeni test; ilgili üç test paketinde **44 test geçti**.
- `research/data/g1-profit-definition-2026-11-07/`: isim önceki gün ayrıldı,
  bağımsız fiyat indirme ve hesap 8 Kasım'da tamamlandı. `audit_definition.json`,
  `report.json`, `outcomes.json` ve hash kanıtlı `minute_cache/` özel/git-ignored.
- `signal_bot.py`, `g1_entry.py`, `shadow_experiments.py` değişmedi. Sinyal
  koşulları, eşikler, cooldown, bildirim politikası ve gerçek emir davranışı aynı.
  GitHub'a push/deploy yapılmadı; başka kullanıcı değişiklikleri korundu.
