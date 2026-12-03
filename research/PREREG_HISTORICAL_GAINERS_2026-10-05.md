# Tarihsel, zamana bağlı evren — 2026-10-05 ön kaydı

Bu çalışma yalnız araştırmadır. Canlı botun evrenini, eşiklerini, cooldown,
bildirim veya emir davranışını değiştirmez. Sonuç görüldükten sonra kazanan
coinler seçilmez; bugün listeli olmayan sözleşmeler de arşivde varsa korunur.

## Veri ve evren

Resmî Binance arşivinin sayfalı S3 klasör listesi alınır. USD-M aylık kline
klasörlerindeki `^[A-Z0-9]+USDT$` sözleşmeleri kapsanır; tarihli/çeyreklik
adlar, BUSD, USDC ve COIN-M karıştırılmaz. Ham sözleşme adları korunur:
yeniden adlandırılanlar/birim değişiklikleri geriye doğru birleştirilmez.

2019-09-01–2026-10-01 UTC, yalnız mevcut tamamlanmış aylık 1h ZIP'ler ve
CHECKSUM doğrulaması. İlk gerçek mevcut mumdan başlanır, boşluk doldurulmaz.
Binance USD-M için olmayan 10 yıllık veri uydurulmaz. Mevcut arşiv envanteri
geçmişteki TRADING statüsünün veya dosyanın yayın zamanının birebir kaydı
değildir; sonuç bu sınırlamayla "arşivde gözlenen tarihsel evren" diye sunulur.
Envanter/dosya hataları, eksik 404 ve veri boşlukları ayrı raporlanır; eksik
coin yüzünden sıralama bozulabileceği için indirme hatası varsa değerlendirme
başlatılmaz. Bugünkü exchangeInfo listesi seçim için kullanılmaz.

## Geleceğe bakmadan seçme

Her kapanmış saat için en az 25 kesintisiz saatlik mumu olan sözleşmelerin
`close[t]/close[t-24]-1` getirisi hesaplanır. Sonuç azalan getiri, eşitlikte
artan sözleşme adıyla sıralanır. İlk 10 ve geçmiş 24h getirisi >=%5: P0.
Bu liste, takip eden saatin açılışından ÖNCE bilinen mumlara dayanır.
Gelecekte ay/yıl içinde en çok yükselenler seçilmez. Evrenin o saatteki
büyüklüğü saklanır. P1 = P0 ve son saat quote_volume / önceki TAM 24 saatin
quote_volume medyanı >=2. Eksik mum/hacim varsa koşul hesaplanmaz.
P0/P1 coin başına false→true kenarı ve 24h cooldown; eşik taraması yok.

P0/P1, G1'in OI ve short çoğunluğu şartlarını taşımayan KONTROL gruplarıdır;
G1 başarısı diye sunulmaz. Asıl G1 için arşiv daily metrics ayrıca gerekir.
Saatlik OI kıyaslaması için kapanmış sinyal barının açılışına ve bir saat
öncesine ait TAM saat damgalı snapshot gerekir. LS aynı bar açılışından
alınır. 55. dakika verisi saat başıymış gibi kullanılamaz, geleceğe taşıma
ve doldurma yok. Eksik alan başarısız trade veya sıfır OI sayılmaz.
G1 eşikleri korunur: OI1h >=%2 ve global hesap long/short <1.
Hesap oranı pozisyon büyüklüğü veya likidasyon haritası değildir.

## AMD/POC karşılaştırması

Mevcut Rules() ve config hash
`bdd21c10689a49ec9375ad3e5ae3a8c669a6844cbeb46d0d09cbc691e80437a5`
aynen kalır. Önce tüm arşiv sözleşmelerinde 1h baseline; ayrıca yalnız
POC teyidinin kapandığı saatte P0 şartını taşıyan AMD sinyalleri.
Filtre gerçek sinyal üretim anında uygulanır: reddedilen giriş sanal pozisyon
açıp sonraki kurulumları bloke etmez. P0/AMD eşikleri optimize edilmez.
LONG ve SHORT ayrı; LONG birincil, SHORT tanısal karşılaştırma.

## Sonuç ve bağımsızlık

Giriş sonraki 1h open; fiyat geçmişinde teslim/ask olmadığı için gerçek dolum
iddiası yok. P0/P1 birincil çıkış: girişten 4 saat sonraki ufkun son mum
kapanışı; tanısal 24h high/low ile %2/%3/%5/%10 dokunmaları, MFE/MAE.
AMD çıkışı mevcut sabit 2R, stop önce, gap stop open fiyatıyla. 1h içinde
hedef/stop sırası bilinmediğinden iyimser/muhafazakâr sınırlar ayrı kalır.
%20/%40 değil, **20/40 baz puan** toplam maliyet; funding `not_modeled`.
Fiyat dokunması net kârlı trade veya güven olasılığı değildir.

Bölümler: 2019-09–2024-06 eski tarihsel kontrol;
2024-07–2026-06 daha önce başka evrenlerde görülmüş dönem;
2026-07–2026-09 yakın tarihsel kontrol (önceki 30 coin çalışmasında görüldü).
Hiçbiri ileri canlı OOS diye adlandırılmaz. Sınırı aşan çıkış veya 24h fiyat
yolu ilgili ölçümde pending olur. Takvim yılı ve LONG/SHORT ayrı raporlanır.
Haftalık blok bootstrap %95 CI; en az 30 olgun olay ve 28 ayrı olay günü.

Dakikalık devam için kapı: LONG birincil sonucun eski ve yakın bölümlerde
20/40bp sonrası pozitif ortalaması; yakın bölümde haftalık CI alt sınırı >0.
Geçmezse 5m/1m ile "kurtarılmış en iyi eşik" aranmaz. Geçerse ayrı,
önceden dondurulmuş olay-penceresi 1m giriş/TP/SL çalışması başlatılır.
G1'in eksik metrics dosyalarının tamlığı ayrıca kontrol edilir; bu kapı
P0/P1'i G1 diye veya AMD'yi mevcut canlı strateji diye etkinleştirmez.
Bu çalışma sonunda hiçbir canlı strateji otomatik açılmaz.
