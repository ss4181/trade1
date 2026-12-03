# AMD + POC başlangıç testi — 3 Ekim 2026

Yeni stratejinin sabit başlangıç sürümü test edildi. **Sinyal sayısı artıyor;
15dk LONG/SHORT sürümünde maliyet sonrası avantaj bulunmadı.** Saatlik SHORT
son altı ayda olumlu görünse de önceki 18 ayda aynı üstünlüğü göstermiyor.
Bu sürüm araştırma adayı olarak tutuldu; canlı bildirime terfi ettirilmedi.

## Mekanik tanım

LONG: dar aralık -> alt sınırın en az 0.1 ATR altına sarkma -> aralık içinde
kapanış -> sonraki mumlarda kilitli POC'nin yukarı kapanışla geçilmesi ->
sonraki mum açılışından araştırma girişi.

SHORT: üst sınır sarkması -> aralıkta kapanış -> POC'nin aşağı geçilmesi ->
sonraki mum açılışı. POC geçişi tek başına yetmez. Sweep ile POC onayı aynı
mumda giriş sayılmaz. Eski/iki tarafı birden aşılmış setup iptal edilir.

Aralık: kapanmış son 12–30 mumun en uzun uygun parçası; genişlik <= 2.5 ATR(14)
ve <= orta fiyatın %4'ü. Aralık, ATR ve 40 satırlık POC kilitlenir. Hacim,
mumun high-low aralığının fiyat satırlarıyla kesişimine göre dağıtılır; POC,
en çok hacim biriken satırın orta fiyatıdır. Geleceğin hacmi eklenmez.

Stop: sweep uç noktasının 0.1 kilitli ATR ötesi. Hedef: sonraki açılıştaki
girişten 2R; aynı sembolde tek araştırma pozisyonu. Stop ve hedef hareket etmez.
Kurallar [ön-kayıtta](PREREG_AMD_POC.md) sonuçlar hesaplanmadan sabitlendi;
başarısız sonucu değiştirmek için parametre taraması yapılmadı.

Bu POC **OHLCV yaklaşımıdır**. Mum boyunca hacmin hangi fiyatlarda gerçekten
işlem gördüğünü bilmiyoruz. TradingView'in kendi hacim profilleri daha küçük
zaman dilimlerinden veri kullanır; aynı profil olduğu iddia edilmiyor.
[Resmî hacim profili açıklaması](https://www.tradingview.com/support/solutions/43000502040-volume-profile-indicators-basic-concepts/).
Sweep de fiyat örüntüsüdür; gerçek stop/tasfiye birikimi ölçülmez.

## Veri ve ölçüm

- 2024-07-01–2026-07-01; ilk 18 ay keşif, 2026 ilk 6 ay sabit kontrol.
- 15dk: **30 USD-M kontratı, 2.102.400 mum**, 720 resmî aylık ZIP;
  SHA-256 CHECKSUM, açılış/kapanış zamanı ve OHLCV doğrulandı. Eksik ay/gap yok.
  ZIP toplamı 91.095.839 bayt (~86.9 MiB), bilgisayardaki araştırma cache'inde.
- 1s: mevcut 89 kontrat, **1.558.670 mum**. 88'i tam 24 ay; RENDER daha geç
  başlıyor (16.910 mum). RENDER öncesi RNDR fiyatı uydurulmadı. Kaynak parquet
  SHA-256 kaydedildi; eski özgün ZIP checksum'ları bu turda mevcut değil.
- 15dk toplam 12.777 giriş adayı, 12.769 kapanmış sonuç, 8 açık kayıt.
  1s toplam 8.454 aday, 8.439 kapanmış sonuç, 15 açık kayıt.
- Aynı mumda bariyer sırası bilinmiyorsa stop önce; açılış stopu aşıyorsa daha
  kötü açılış. Kontrolde 15dk iki yön toplamında belirsiz mum yok, 1s'te 1 olay var.
- Ücret+spread+kayma toplam **%0.20**, stres **%0.40**. Funding
  **not_modeled**: aşağıdaki netler funding hariç. Gerçek hesap/portföy getirisi,
  miktar, kaldıraç ve borsa dolumu modellenmedi.
- Aynı gün/hafta coin sinyalleri bağımsız sayılmaz; ortalama için 2.000 tekrar
  7 günlük blok bootstrap yapıldı. Bu betimsel aralıklar yeni OOS veya gelecekte
  kazanma olasılığı değildir. Bu fiyat dönemleri daha önceki çalışmalarda görüldü.
- 18 ayı aşan trade kapanışları keşif özetinden çıkarıldı. 24s kişisel hedefi
  kontrol dönemine sarkan keşif etiketleri de ayrıca dışarıda bırakıldı.
- Mevcut likit coin listeleri survivorship yanlılığı taşır. Tüm tarihsel listeli
  coinlerin tamamı test edilmiş sayılmaz.

## Son altı ay: 2R hedef / sweep stop sonucu

Getiriler araştırma pozisyonu başına, giriş fiyatının yüzdesidir.

| TF / evren / yön | Olgun N | Hedef stop öncesi | Ort. maliyet %0.20 sonrası | Ort. maliyet %0.40 sonrası |
|---|---:|---:|---:|---:|
| 15dk / 30 / LONG | 1.623 | %32.35 | −%0.296 | −%0.496 |
| 15dk / 30 / SHORT | 1.600 | %36.81 | −%0.046 | −%0.246 |
| 15dk / 30 / ikisi | 3.223 | %34.56 | −%0.172 | −%0.372 |
| 1s / 89 / LONG | 1.191 | %28.21 | −%0.733 | −%0.933 |
| 1s / 89 / SHORT | 971 | %40.06 | +%0.266 | +%0.066 |
| 1s / 89 / ikisi | 2.162 | %33.53 | −%0.284 | −%0.484 |

15dk iki yön maliyet %0.40 ortalamasının haftalık blok %95 aralığı
**−%0.484…−%0.253**; saatlik SHORT için **−%0.435…+%0.579**.
Saatlik SHORT stres ortalaması pozitif olsa da aralık sıfırı içeriyor.
Önceki 18 ay SHORT ortalaması %0.20 maliyette yaklaşık **−%0.001**, %0.40
maliyette **−%0.201**. Son altı ayın olumlu satırıyla strateji seçmek doğru değil.

Aynı 30 coinlik alt grupta, 1s kontrol 734 kapanmış aday, 15dk kontrol 3.223:
**4.39 kat** sıklık. Yaklaşık 4.1/gün -> 17.8/gün (iki yön, 181 gün).
1s/core30 ortalama net20 −%0.214; 15dk/core30 −%0.172. İkisi de negatif.
Daha çok sinyal burada güvenilir kazanç artışı getirmedi.

## Kullanıcının başarı ölçüsü: 24s hedefe dokunma

Bu tablo 2R çıkışından sonra oluşan fiyatları da kapsar. Stop öncesi kazanç
olasılığı veya işlem karı olarak okunmamalı. SHORT'ta +%2 başarı, fiyatın %2
düşmesi anlamına gelir; LONG'ta yükselmesi.

| TF / yön | Tam 24s fiyat yolu N | %2 | %3 | %2'ye ulaşanlarda medyan süre | %2 öncesi medyan ters hareket |
|---|---:|---:|---:|---:|---:|
| 15dk LONG | 1.616 | %49.75 | %34.65 | 390 dk | −%0.785 |
| 15dk SHORT | 1.596 | %54.45 | %38.35 | 405 dk | −%0.726 |
| 1s LONG | 1.195 | %48.95 | %34.56 | 420 dk | −%0.873 |
| 1s SHORT | 977 | %59.06 | %42.89 | 360 dk | −%0.716 |

Başarıya ulaşanların süre medyanı bile 6–7 saat. Bu başlangıç sürümü
birkaç dakikada %2–3 amaçlayan scalping planı değil. 15dk iki yönün medyan
stop mesafesi %1.045, 2R hedefi %2.090; stop/TP pozisyonunun medyan açık süresi
225dk. %2 hedefe dokunma süresiyle aynı ölçü değildir.

%5/%10 dokunması, MFE/MAE ve hedef öncesi ters hareket de olay JSON'larında
bulunur. Gelecekte görülen dipten giriş veya tepeden kusursuz çıkış kullanılmadı.

## Sinyal sayısı ve başarısını artırmak için öncelikler

1. **G1 giriş/ölçüm doğruluğu:** bildirim referansı, taze borsa fiyatı ve seçilen
   giriş ayrılmalı; bildirim sonrası ilk dakikalar izlenmeli. Önceki
   [G1 denetimi](G1_LIVE_ENTRY_AUDIT_2026-10-03.md) bunların somut etkisini gösterdi.
   Bu, yeni mum şekilleri eklemekten önce mevcut başarılı hareketleri doğru
   değerlendirmemizi sağlar.
2. **5dk/15dk giriş teyidi ayrı deney:** saatlik sinyalden sonra nedensel kısa
   mum teyidi/gecikme/advers hareket ölçülsün. Gölgede daha geniş veri ve sonra
   sabit ileri kontrol; son beş başarıdan filtre seçilmesin. Tarama sıklığını
   artırmak tek başına yeni saatlik kapanış sinyali oluşturmaz.
3. **Bağımsız aday ve rejim kontrolü:** bu AMD baseline'ı, G1'den farklı mekanizma
   sunsa da ilk testte üstünlük vermedi. Saatlik SHORT ancak ayrı ileri çalışma
   adayı olabilir. Sırf son dönemde iyi diye yön filtresi veya EMA kuralı ekleyip
   aynı kontrolü yeniden “geçti” saymayalım.
4. **Frekansı tek başına amaç yapma:** aynı coin/yön yinelenmeleri, spread,
   likidite, bildirim–giriş gecikmesi ve net beklenti beraber ölçülsün.
   Daha dar stop, fees'i riskin daha büyük payı haline getirir.
   Her yeni filtre güçlü bir iddia değil, test edilecek hipotezdir.

## Dosyalar ve tekrar çalıştırma

- [amd_poc.py](amd_poc.py): nedensel state machine, POC, giriş/çıkış ve fiyat yolu.
- [eval_amd_poc.py](eval_amd_poc.py): sabit veri indirme, checksum ve değerlendirme.
- [review_amd_poc.py](review_amd_poc.py): aynı-30 karşılaştırma, blok aralıkları,
  sınır-purge ve yerel ZIP doğrulaması.
- [amd_poc_baseline.pine](amd_poc_baseline.pine): tek parça Pine v6 başlangıç
  dosyası. Kaynak gözden geçirildi; **TradingView derleyicisinde çalıştırılmadı**.
  Python testi, Pine derlemesi veya Pine/Python birebir sonuç eşliği değildir.
- [TradingView kullanım ve farklar](AMD_POC_TRADINGVIEW.md).
- 26 yeni mekanik/veri-sızıntısı testi; izole proje **40 paket / 0 hata**.

```bash
python research/eval_amd_poc.py --tf 1h
python research/eval_amd_poc.py --tf 15m --download
python research/review_amd_poc.py --verify-cache
python tests/run_isolated.py
```

Ham çıktı: `research/data/amd-poc-baseline-2026-10-03/`, git-ignored.
`frozen_baseline.json` ilk hesaplamadan önce yazıldı. Config SHA-256:
`bdd21c10689a49ec9375ad3e5ae3a8c669a6844cbeb46d0d09cbc691e80437a5`.

Bu tur botun strateji, eşik, evren, cooldown veya canlı taraması değişmedi.
GitHub yayını/push/deploy yapılmadı; tablet arşivleriyle oynanmadı.
