# G2 TP/SL taraması — 2 Ekim 2026

Kullanıcının daha iyi kâr için hedef/stop araması isteği üzerine yeni keşif.
Önceki dar TP2/TP3 protokolünün sonucu korunur; bu ayrı bir deneydir. Eski
A/B/C dönemleri daha önce görülmüştür; hiçbir bölümü yeni OOS diye sunulmaz.

## Sonuç görülmeden sabitlenen arama

- Aynı 252 G2 olayı; aynı 67 sözleşme, giriş kapanış+60dk, 1dk OHLC, 24s ufuk.
  Sinyal, evren, giriş, 24s cooldown ve canlı bildirimler değişmez.
- TP: %1, 1.5, 2, 2.5, 3, 4, 5, 6. SL: %0.75, 1, 1.5, 2, 2.5, 3.
  Toplam 48 kombinasyon. Trailing, breakeven, kademeli çıkış yok; sınırdaki
  kazananı gördükten sonra bu turda aralık genişletilmez.
- Aynı mum TP+SL: stop önce; stop altı açılışta açılıştan çıkar. Hedef üstü
  açılış hedef fiyatından sayılır. Long coin fiyat yüzdesi; kaldıraçlı ROI değil.
- İşlem maliyeti toplam 20 ve 40 bp. Mevcut Binance fundingRate arşivi ayrıca
  kullanılır. Long fonlama maliyeti = rate × mark / giriş × 100. Giriş ve
  intrabar çıkış dakikasındaki funding sırası bilinmediği için yalnız maliyet
  yönünde hesaba katılır (pozitif ödenir, negatif kredi varsayılmaz).
  Kesin elde tutulan arada negatif funding kredi, pozitif funding maliyettir.
  Azami 8s+1dk funding boşluğu ve arşiv tarih kapsamı denetlenir; daha kısa
  ödeme aralıklarındaki tüm olası eksikleri bu kontrol garanti etmez.
- 1440 dakika veya funding kapsamı eksik olay bütün kombinasyonlardan birlikte
  çıkar ve sayısı açıklanır. Kaynak checksum/hash kayıtları tutulur. Kaynaklar
  yeterli değilse sonuç üretilmez; funding sıfır uydurulmaz.

## Seçim

1. A ve B (97+84) yalnız seçim içindir. 24s sonuç pencereleri C başlangıcını
   aşamaz. C sonuçları seçime, tie-break'e veya seçim eşiklerine girmez.
2. Her ayar için `min(A ortalama net40/SL, B ortalama net40/SL)` hesapla.
   Aynı nominal fiyat getirisi daha geniş stopla daha çok risk alabilir;
   bu nedenle seçim eşit stop riski başına sonuç kullanır. Bu portföy getirisi
   veya gerçek pozisyon miktarı değildir.
3. Adayın komşuluğu: grid'deki kendisi ve tek eksende bir adım sağ/sol/yukarı/aşağı.
   Sıralama anahtarı: bu komşuluğun yukarıdaki skorlarının medyanı; sonra kendi
   skoru; sonra küçük stop; sonra küçük hedef. Böylece tek sivri maksimuma
   bağımlılık azaltılır. Pozitif skor garantisi varsayılmaz.
4. Seçilen adayın kimliği C istatistikleri hesaplanmadan diske dondurulur;
   başarısızsa ikinci adaya geçilmez. C'de eski TP3/SL2 ve TP2/SL2 ile karşılaştır.
5. Bütün 252 olayın en yüksek ortalama net20 ayarı ayrıca yalnız **geçmişi
   en iyi açıklayan ayar** diye gösterilir; tavsiye veya doğrulanmış kazanan değil.

## Rapor ve karar

Hedefe stop öncesi ulaşma, net pozitif oran, net20/net40 ortalama, medyan,
q10, ortalama negatif kuyruğun en kötü %10'u, zarar serisi ve bekleme süresi.
Zarar serisi sinyal-zamanı sırasındaki teşhis sayısıdır; eşzamanlı pozisyonlar
nedeniyle portföy drawdown'ı denmez. R=net/SL, funding dahil.
Seçilmiş adayın C'deki eski TP3/SL2'ye farkı için 7 takvim günlük blok bootstrap,
2000 tekrar, seed 20261002. 28 olay gününden azsa aralık yayımlanmaz.
Canlı kullanıma terfi yok: eski C yalnız 22 gün, veri tekrar kullanılmıştır,
Hyperliquid ALO dolumu modellenmemiştir. Yeni ileri dönem olmadan “en iyi ve
güvenilir” ayar ilan edilemez. Canlı kişisel hedef ve TP/SL değiştirilmez.

Kaynak ve metodoloji:
- [Binance funding geçmişi](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)
- [Bailey vd., The Probability of Backtest Overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)
