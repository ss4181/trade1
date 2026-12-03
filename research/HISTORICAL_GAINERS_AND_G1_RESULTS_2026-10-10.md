# Tarihsel dinamik coin evreni ve G1 hipotezi — 2026-10-10

## Kısa sonuç

Günlük/30 coin sabit listesinden bağımsız, o saatte gerçekten yükselen ilk 10 arşiv sözleşmesini seçmek mümkündü ve ön-kayıtlı P0/P1 testi tamamlandı. Ancak sonraki 4 saat kapanış getirisi hem 20 hem 40 bp maliyet varsayımında tüm dönemlerde negatiftir. 24 saatte %2–%3'e dokunma oranları yüksek görünse de bu, net kârlılık değildir; hedefe ulaşan örneklerde hedef mumunun en kötü fiyatı çoğu dilimde hedef büyüklüğünde veya daha kötü ters hareket gösterir.

OI artışı + global hesap short çoğunluğu (G1: OI 1 saatte en az %2 artmış, global hesap long/short <1) eklendiğinde sonuç P0/P1'e göre bazı dilimlerde iyileşiyor, fakat net 40 bp ortalaması üç dilimin de tamamında negatiftir. En güncel dilimin güven aralığı sıfırı içerir ve G1 saatlerinin yalnız %81.14'ü gerekli arşiv metrikleriyle eşleşmiştir. Bu nedenle hipotez desteklenmiş, istatistiksel olarak güvenilir bir strateji olarak doğrulanmış değildir.

**Karar: P0, P1, G1 veya AMD/POC için canlı strateji/bildirim/emir değişikliği yok; yeni eşik seçilmedi.** Fiyat hedef dokunuşlarını tek başına başarı saymıyoruz.

## Veri ve protokol

- Kaynak: Binance'in resmi `data.binance.vision` USD-M aylık 1 saatlik mum arşivi; her ZIP'in SHA-256 CHECKSUM doğrulaması yapıldı. Arşivdeki mevcut ve delist edilmiş sözleşmeler kullanıldı; bugünkü 89 coin evreni seçim için kullanılmadı.
- 895 arşiv sözleşmesi, 22,221 aylık ZIP ve 15,887,385 saatlik mum indirildi/doğrulandı; indirme, parse veya checksum hatası kalmadı. 112 gerçek saat boşluğu 60 sembolde korundu, doldurulmadı.
- İstenen 2019-09'dan daha eski/uzun veri Binance arşivinde yoktu: kullanılabilir mumlar 2020-01-01 00:00 UTC–2026-09-30 23:00 UTC, yaklaşık 6 yıl 9 ay. Bu 10 yıllık test değildir. Arşiv klasörünün varlığı, sözleşmenin o gün kesin işlemde olduğunu veya verinin o gün yayımlanmış olduğunu kanıtlamaz.
- Her kapanmış saatte yalnız önceki 24 saatlik getiriye göre ilk 10 içindeki, en az %5 yükselmiş coinler P0; ayrıca son saat hacmi önceki 24 saatin medyanının en az 2 katı olanlar P1. Gelecekteki kazanan coin seçimi yapılmadı. Tetikleme kapalı mumda; referans giriş sinyalden sonraki 1 saatlik mumun açılışı; birincil çıkış 4 saat sonraki mumun kapanışıdır.
- Birincil fiyat ölçümü 20/40 baz puan toplam maliyet sonrası 4 saatlik kapanış getirisi. Funding, gerçek spread/slippage, teslim fiyatı, emir dolumu ve piyasa etkisi modellenmedi. %2/%3/%5/%10 dokunuşlar ayrı 24 saatlik tanısal ölçümlerdir; hourly high/low ile ölçülür, mum içi hedef-stop sırası ve tam dokunma zamanı bilinmez. Dokunma oranı başarı/işlem kârı değildir.
- Dönemler: `older_history` (ön-kayıt 2019-09–2024-06; fiili fiyat verisi 2020-01'de başlıyor), `previously_seen` (2024-07–2026-06) ve `recent_control` (2026-07–2026-09). Bunlar gerçek ileri OOS değildir; sonuç görüldükten sonra eşik ayarlanmadı. 95% aralıklar haftalık blok bootstrap'tir.

## P0/P1: yalnız fiyat/hacim yükseliş sinyali

Getiriler yüzde; `net40` ana ihtiyatlı kıyaslamadır. Hedef dokunuş yüzdeleri yalnız tam 24 saatlik fiyat yolu mevcut olan olaylara aittir. `TP3 MAE` hedefin görüldüğü saatlik mum dahil en kötü fiyat hareketinin medyanıdır; mum içi sıra bilinmediği için bu, kesin olarak hedeften önce gerçekleşmiş zarar diye yorumlanamaz.

| Kural / dönem | Olgun olay N | Net20 / Net40 ort. | Net40 isabet | +%2 / +%3 dokunuş | +%3 hedef mumuna kadarki MAE medyanı |
|---|---:|---:|---:|---:|---:|
| P0 / eski | 24,027 | -0.293% / -0.493% | 37.6% | 74.6% / 63.9% | -1.75% |
| P0 / previously seen | 16,142 | -0.424% / -0.624% | 38.1% | 80.2% / 71.8% | -2.35% |
| P0 / yakın kontrol | 2,316 | -0.575% / -0.775% | 39.2% | 81.2% / 72.7% | -2.64% |
| P1 / eski | 19,618 | -0.263% / -0.463% | 37.7% | 75.7% / 65.3% | -1.82% |
| P1 / previously seen | 14,077 | -0.370% / -0.570% | 38.3% | 80.4% / 72.0% | -2.48% |
| P1 / yakın kontrol | 2,091 | -0.549% / -0.749% | 39.4% | 80.7% / 72.7% | -2.80% |

Net40 haftalık blok %95 CI P0 için sırasıyla eski `[-0.565, -0.424]`, orta `[-0.753, -0.496]`, yakın `[-1.167, -0.372]`; P1 için `[-0.552, -0.375]`, `[-0.729, -0.409]`, `[-1.110, -0.408]`. Üç dönemin tamamında sıfırın altında. P1 hacim filtresi düşüşü az miktarda hafifletiyor, ancak sonucu pozitif yapmıyor; ön-kayıtlı dakikalık devam kapıları P0/P1 için geçmedi.

## G1: P1 + OI artışı + short çoğunluğu

G1, P1 olayına ek olarak OI'nin iki **tam saat** snapshot'ı arasında en az %2 yükselmesini ve Binance global **hesap** long/short oranının 1'in altında olmasını ister. Bu oran pozisyon büyüklüğü, likidasyon haritası veya bütün borsalardaki short hacmi değildir.

| Dönem | G1 olayı / 4h olgun | 24h yolu tam | Net20 / Net40 ort. | Net40 isabet | +%2 / +%3 dokunuş | +%3 hedef mumuna kadarki MAE medyanı |
|---|---:|---:|---:|---:|---:|---:|
| Eski | 2,834 / 2,833 | 2,827 | -0.153% / -0.353% | 39.9% | 79.3% / 70.1% | -1.70% |
| Previously seen | 3,534 / 3,534 | 3,529 | -0.300% / -0.500% | 41.2% | 84.4% / 77.2% | -2.58% |
| Yakın kontrol | 426 / 426 | 421 | +0.076% / -0.124% | 44.4% | 84.8% / 76.0% | -2.95% |

Yakın dönemde 20 bp varsayımıyla küçük pozitif ortalama var, fakat 40 bp'de negatif; Net40 blok CI `[-0.797, +0.674]` sıfırı içeriyor. Eski ve orta dönem Net40 ortalamaları da negatif; CI'ları sırasıyla `[-0.550, -0.152]` ve `[-0.851, -0.133]`. Bu, hipotezin farklı dönemde tekrarlanan net bir avantaj verdiğini göstermiyor.

Metrics için 75,976 sözleşme-gün isteğinin 61,299'u arşiv ZIP'iyle doğrulandı, 14,677'si resmi arşivde 404 döndü, kalan teknik/parse hataları hedefli tekrarlarla sıfırlandı. G1 için 197,615 P1 aday saatinin 160,346'sı gerekli exact-time metrikleriyle eşleşti (**%81.14 kapsama**); kalan saatler UNKNOWN kabul edildi ve G1 sinyali sayılmadı. Dört çakışan geceyarısı snapshot'ı seçmek yerine silinip UNKNOWN bırakıldı.

Arşivdeki bazı günlük metrics kayıtları sınırda 55 saniyeye kadar ertesi güne taşabiliyor, birkaç saniyelik timestamp jitter'ı ve birebir kopyalar da var. İçe aktarıcı ham saati yuvarlamadan korur, sadece birebir aynı OI/LS snapshot tekrarlarını tekilleştirir; çelişkili aynı-zaman gözlemlerini UNKNOWN yapar. G1 eşleşmesi yalnız tam saat damgasına bakar. Arşiv yayın gecikmesi bilinmediğinden sonuç gerçek zamanda aynı verinin erişilebilir olduğunu kanıtlamaz.

## AMD/POC kontrolü ve sonraki adım

Mevcut, değiştirilmemiş AMD/POC kuralları tüm arşivde LONG tarafında Net40 ortalamasıyla eski dönemde `-0.437%` (N=13,354), orta dönemde `-0.556%` (N=19,266), yakın dönemde `-0.197%` (N=4,234) verdi; ön-kayıtlı kapı geçmedi. Yalnız top-gainer anlarında AMD LONG örnekleri N=108, 19 ve 3'tür; bu örnekler güvenilir kazanç iddiası için yetersizdir.

Öneri: P0/P1/G1 eşiklerini veya bot evrenini değiştirmeyin; live G1 bildirim/emir açmayın. G1'in %2–%3 dokunma oranları, stop/TP sırası ve maliyet sonrası beklentiyi göstermediğinden, ancak yeni ve ayrı bir ön-kayıtlı bariyer testiyle (giriş, net ücret/funding, TP/SL yolu ve mum içi belirsizlik sabitlenerek) tekrar araştırılabilir. P0/P1 ve mevcut AMD kuralları için şu an daha ince 1m/5m eşik araması yapmak başarısız bir 4h beklentisini iyileştirmek amacıyla OOS'a bakmak olur; bu nedenle yapılmadı.

### Üretilen araştırma varlıkları

- [Ön-kayıt: dinamik tarihsel evren](PREREG_HISTORICAL_GAINERS_2026-10-05.md)
- [Ön-kayıt: G1 metrikleri](PREREG_HISTORICAL_G1_METRICS_2026-10-06.md)
- [Arşiv seçimi ve olay üretimi](historical_universe.py)
- [P0/P1 ve AMD değerlendirmesi](eval_historical_universe.py)
- [G1 metrics indirme/değerlendirme](historical_g1_metrics.py)
- Sonuç ve ham arşiv özeti: `research/data/historical-universe-2026-10-05/results.json`, `g1_results.json`, `metrics_manifest.json`; büyük ZIP/parquet dosyaları yerel araştırma cache'inde tutulur.
