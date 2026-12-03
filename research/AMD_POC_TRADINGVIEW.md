# AMD/POC Pine v6: TradingView kullanımı

Dosya: [amd_poc_baseline.pine](amd_poc_baseline.pine).
Python başlangıç sonucu: [AMD_POC_REPORT_2026-10-03.md](AMD_POC_REPORT_2026-10-03.md).

Pine kaynak kodu gözden geçirildi; bu ortamda TradingView derleyicisi yoktu.
TradingView üzerinde derleme/çalıştırma henüz doğrulanmadı. Python'da mekanizma
ve backtest çalıştırıldı, Pine ile birebir trade eşliği iddia edilmiyor.

## Kurulum

1. TradingView'de Binance USD-M perpetual sembolünün **standart mum** grafiğini aç.
   SHORT araştırması için spot yerine doğru perpetual kontratı kullan.
2. Zaman dilimini 15 dakika veya 1 saat seç.
3. Pine Editor'de yeni boş strategy oluştur. Pine dosyasının tümünü tek parça yapıştır.
   Save, ardından Add to chart ile derle. Hata çıkarsa derleyici satırı/metnini sakla.
4. Settings / Inputs'ta başlangıç sürümü için varsayılanları koru:
   12–30 bar, 2.5 ATR, %4 genişlik, 40 satır, 0.1 ATR sweep, strict close-inside,
   Close cross, 30/12 bar geçerlilik, 0.1 ATR stop buffer, 2R, Both.
5. Settings / Properties'ta başlangıç sermayesi, commission ve slippage'i ayarla.
   Script varsayılanı: 10.000 sanal sermaye, işlem başına %0.05 komisyon,
   2 tick kayma, %100 margin. Bunlar gerçek borsa ücretinin doğrulanması değildir.
6. Strategy Tester/strategy report'un kendi kapalı işlem, net profit, profit
   factor ve drawdown verilerini esas al. Grafik tablosu bu yerleşik sayıları gösterir.
7. Debug Mode ile ACCUMULATION, SWEEP, RE-ENTRY, POC onayı ve EXPIRED sırasını incele.
   Aralığı gösteren kutu geçmiş mumları kapsar ama **setup ancak kutunun sağ
   sınırındaki kapanışta** bilinir. Kutunun sol kenarı geçmiş giriş sinyali değildir.

Grafikte tarihsel veri erişimi hesabın/grafiğin erişebildiği barlarla sınırlı
olabilir. Python testi 24 aylık kesintisiz 30-coin 15dk veriyle çalıştı;
TradingView'de tek grafiğin birkaç bin mumu aynı örneklem değildir.

## Çalışma ayrıntıları ve farklar

- Aralık, POC ve ATR kilitlenir. Gelecek volume profile eklenmez. Pivot,
  request.security, ileri veri, lookahead veya her-tick sinyal hesabı yok.
- Sweep mumunda POC onayıyla giriş yapılmaz. Re-entry'den sonraki kapanış
  onayından sonra market emri oluşturulur; varsayılan emulator girişi sonraki açılış.
- `calc_on_order_fills=true` yalnız stop/TP'yi gerçek **emulator ortalama giriş**
  üzerinden kurmak için kullanılır. Dolum geçişinde setup algoritması çalışmaz.
  High/low/close ile fill-pass sırasında yeni karar alınmaz. Kilitli stop değişmez.
- SL ATR veya tick olabilir; POC onayı Close cross / Close beyond olabilir.
  Python baseline yalnız ATR + Close cross sürümünü test etti. Alternatif input'lar
  test edilmiş optimum değildir.
- Risk %1 miktarı sinyal kapanışında tahmin edilir. Sonraki açılış gap'i, kayma,
  point value, minimum contract ve equity/notional sınırı gerçek emulator riskini
  değiştirebilir. Maksimum notional %100 olduğundan kaldıraçlı büyüklük üretilmez.
- Stopun yanlış tarafındaki gap: Python fiyat araştırması geçersiz girişi ayırır;
  Pine'da market emir zaten dolmuşsa hemen kapatılır. Başlangıç veri çalışmasında
  geçersiz giriş sayısı sıfırdı; genel farkı gizlemiyoruz.
- Backtest End **yeni giriş sınırı**dır. Mevcut SL/TP emirleri yönetilmeye devam
  eder. Python kaynak verisi sona erdiğinde açık trade'i pending bırakır;
  daha ileri barları bulunan TradingView onu sonradan kapatabilir.
- Python maliyet %0.20/%0.40 toplam yüzde kesintisi uygular, funding'i
  `not_modeled` tutar. Pine komisyonu işlem notional'ına, slippage'i tick'e uygular;
  bunlar aynı ekonomik model değildir.
- Python belirsiz mumda stop önce sayar. TradingView emulator'un mum içi sıra
  varsayımı/bar magnifier sonucu farklı olabilir. Kaynaklar aynı olsa bile bu
  farklılık performansı değiştirebilir.
- Emir miktarı/dolar değerleri yalnız TradingView'in **sanal strategy testi**ne
  aittir; botun gerçekleştirdiği emirler veya kullanıcı trade journal'ı değildir.

[Resmî TradingView strategy dokümanı](https://www.tradingview.com/pine-script-docs/concepts/strategies/)
emulator, Properties, commission/slippage ve fill-recalculation davranışını açıklar.
