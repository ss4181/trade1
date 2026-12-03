# G1 + gerçekleşmiş likidasyon proxy keşfi — sonuç (1 Aralık 2026)

## Karar

**Aday yok. G1'e likidasyon filtresi eklenmiyor; bu proxy ailesi bu ön kayıtla
kapanır.** Birincil kohortta üç likidasyon kuralının da 4 saatlik net ortalaması
ve medyanı negatif; üçü de aynı özelliğe sahip olaylardaki eşleştirilmiş G1
tabanından daha kötü ve sol kuyruğu (q10) daha kalın. Canlı G1 koşulu, eşikleri,
güven etiketi, bildirimi ve emir davranışı değişmedi. OOS dönemi başlatılmadı.

## Veri ve kapılar

- Ön kayıt: [`PREREG_G1_LIQUIDATION_PROXY.md`](PREREG_G1_LIQUIDATION_PROXY.md),
  SHA-256 `acc92c7412098f9f5cf215bd374597aa3a6c2b432d8b4e11148c6526043bc8e3`
  (değişmedi). Araç: `eval_g1_liquidation_proxy.py`,
  `g1-liquidation-proxy-v2-causal-audit`.
- Kaynak: PC'deki tablet yedeği; `backup_verify.py` ok (44 dosya, 21,2 saat).
  Araç yalnız G1 gölge olaylarını ve likidasyon arşivini okur; 8 kaynak dosya
  manifest SHA-256 değerleriyle eşleşti, okuma sırasında değişmedi.
- Likidasyon arşivi: 31 Ağustos–29 Kasım 2026, 90,3 takvim günü, 91 olay günü,
  3.794.567 gerçekleşmiş force-order kaydı; bozuk, tekrar veya gelecek zamanlı
  satır yok.
- G1: 310 olgun olay, 309'unun 4 saatlik fiyat yolu ölçüldü. Fiyat: Binance
  resmî `data.binance.vision` USD-M 5 dakikalık günlük ZIP'leri, CHECKSUM
  doğrulamalı; 329 dosyanın 328'i alındı, 1'i resmî arşivde yok, indirme hatası
  yok.
- Beş giriş kapısının beşi de geçti (90 gün, 30 olay günü, 30 olgun G1, ayrıştırma
  kalitesi, kaynak bütünlüğü).
- Ölçüm ön kayıttaki gibi: giriş koşul mumundan sonraki tam saatin açılışı,
  çıkış 4 saat sonraki kapanış, 12 bp gidiş-dönüş maliyet; funding ve kayma
  modellenmedi. Bu bir bildirim dolumu veya canlı işlem sonucu değildir.

## Aday seçim kuralı (sonuç görülmeden yazıldı)

Ön kayıt keşifte adayın nasıl seçileceğini tanımlamıyordu. Kural, sonuç tablosu
açılmadan yazılıp hash'lendi (git dışı kanıt klasöründe,
SHA-256 `54e0fd93ca00fdc60b952bdf43f538a77f2a3b45443b45ae8c87b81c37065240`).
Birincil kohort legacy olmayan en güncel ölçüm sürümüdür; bir kuralın OOS adayı
olması için hepsi gerekir:

1. N ≥ 30 ve bağımsız olay günü ≥ 30.
2. Net ortalama > 0 ve net medyan > 0.
3. Win rate ≥ %52.
4. q10 > −%5.
5. Net ortalama, aynı özelliğin bulunduğu olaylardaki eşleştirilmiş tabandan yüksek.
6. Gün-kümeli bootstrap p(ortalama ≤ 0) ≤ 0,20.
7. Legacy kohortta aynı kural N ≥ 30 ise, orada da eşleştirilmiş tabanın altında değil.

| Kural | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|
| G1_LQ1_SHORT_BURST | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |
| G1_LQ2_UP_ZONE | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ |
| G1_LQ1_AND_LQ2 | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ |

## Birincil kohort: G1 v3 taze ask (3 Ekim–29 Kasım), 172 olay

| Kural | N | Gün | Ort. net | Medyan | Win | q10 | +%2 stoptan önce | p |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BASE_G1 | 172 | 49 | −%0,90 | −%1,45 | %37,8 | −%13,9 | %35,5 | 0,498 |
| LQ1 kısa-likidasyon patlaması | 113 | 45 | −%0,92 | −%1,41 | %39,8 | −%16,5 | %35,4 | 0,745 |
| LQ2 üst fiyat kümesi | 101 | 42 | −%1,07 | −%0,97 | %41,6 | −%16,6 | %33,7 | 0,665 |
| LQ1 ve LQ2 | 66 | 37 | −%1,45 | −%1,06 | %40,9 | −%20,4 | %34,9 | 0,919 |

Eşleştirilmiş tabanlar (özelliğin hesaplanabildiği olaylar): LQ1 için −%0,82
(N=167), LQ2 için −%0,68 (N=160), ikisi için −%0,80 (N=158). Kurallar tabandan
sırasıyla −0,1, −0,4 ve −0,65 puan geride. En büyük tek sembol payı %4–7;
sonuç birkaç coine yığılmış değil.

## İkincil kohort: G1 v2 legacy fiyat referansı (1 Eylül–3 Ekim), 124 olay

| Kural | N | Gün | Ort. net | Medyan | Win | q10 | p |
|---|---:|---:|---:|---:|---:|---:|---:|
| BASE_G1 | 124 | 39 | +%1,99 | −%0,27 | %47,6 | −%10,7 | 0,006 |
| LQ1 | 69 | 28 | +%1,20 | −%0,85 | %44,9 | −%14,0 | 0,111 |
| LQ2 | 66 | 35 | +%3,19 | +%0,76 | %51,5 | −%9,7 | 0,008 |
| LQ1 ve LQ2 | 42 | 23 | +%2,10 | +%0,07 | %50,0 | −%13,4 | 0,070 |

Legacy ölçüm referansı v3'ten farklıdır; iki kohort birleştirilmedi. LQ2 burada
tabanın 1,44 puan üstünde görünüyor ama birincil kohortta 0,40 puan altında:
işaret dönemden döneme değişiyor. Tek dönemde iyi görünen bir filtrenin yeni
dönemde tersine dönmesi, keşifte aday seçmemenin nedenidir.

## Gözlemler (karar değil)

- **Taban G1 ikinci kez negatif.** Aynı tam-saat girişiyle birincil kohortta
  G1'in kendisi −%0,90 ortalama, %37,8 kazanma ve −%13,9 q10 veriyor. Bu,
  forward OI raporundaki P4 (G1 eşikleriyle aynı) ve arşiv testleriyle uyumlu.
- **Likidasyon koşulları yön değil oynaklık seçiyor.** Üç kuralda da medyan
  MAE ve q10 tabandan kötü (−%6,7…−%7,8 / −%16,5…−%20,4).
- **Üst küme dokunuşu bilgi taşımıyor.** +%0,25…+%3 aralığındaki küme
  olayların %83–90'ında 4 saat içinde görülüyor; kurallar arasında fark yok.
- **Kayıplar kalabalık günlerde.** Taban G1'in olay ağırlıklı ortalaması
  −%0,90 iken gün ağırlıklı bootstrap p'si 0,50; yani çok sinyalli günler
  ortalamayı aşağı çekiyor. Bu sonradan görülen bir desen; ancak ayrı bir
  ön kayıtla sınanabilir.

## Tekrar üretim

İki çalıştırma aynı kaynak hash'leriyle birebir aynı sonucu verdi (136 kural
istatistiği hücresinde 0 fark). İlki 30 Kasım 11:49 UTC'de bu inceleme
oturumunun dışında yapılmıştı; karar o çalıştırmaya bakılmadan, seçim kuralı
dondurulduktan sonra yapılan 1 Aralık çalıştırmasıyla verildi.

```powershell
.\.venv\Scripts\python.exe -X utf8 -B research\eval_g1_liquidation_proxy.py --dir '<PC yedek klasörü>' --download --json --output <yeni git dışı klasör>\report.json
```

## Sonraki adım

- G1 değişmez. Bu proxy ailesi (LQ1, LQ2, birleşimi) için OOS başlatılmaz;
  aynı veriyle eşik taraması yapılmaz.
- Gerçek likidasyon haritası (CoinGlass benzeri) ancak lisansı doğrulanmış,
  karar anından önce alınmış snapshot'larla ve ayrı ön kayıtla sınanabilir
  ([`G1_HEATMAP_CAPTURE_SPEC.md`](G1_HEATMAP_CAPTURE_SPEC.md)). Taban G1'in
  negatif olduğu ve likidasyon koşullarının kuyruğu kalınlaştırdığı göz önüne
  alınınca bu düşük önceliklidir.
