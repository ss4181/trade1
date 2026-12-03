# AMD + yaklaşık hacim profili POC: başlangıç testi

2026-10-03. Ek metindeki mekanizma uygulanır; ilk testte optimizasyon yok.
Veriler önceki araştırmalarda görüldü. Kronolojik kontrol yeni OOS sayılmaz.
Botun canlı strateji/evren/eşik/bildirimlerine eklenmez.

## Önceden sabitlenen kurallar

- Kapanmış mumlardan, son 12–30 mumun **en uzun uygun** aralığı ilk bulunduğu
  anda kilitlenir. Genişlik <= 2.5 x Wilder ATR(14), ayrıca orta fiyata göre
  <= %4. ATR, aralık sınırları ve POC bu anda kilitlenir.
- Hacim profili 40 fiyat satırı: her mumun hacmi high-low ile satır kesişimine
  orantılı dağıtılır. Sıfır aralıklı mum hacmi tek satıra verilir. Eşit maksimumda
  alttaki satır seçilir. Bu OHLCV yaklaşımı, gerçek işlem-fiyatı profili değildir.
  VWAP kullanılmaz; sweep ve gelecek mumlar profile girmez.
- Range kilitlenen mumda sweep aranmaz. Sonraki mumda en az 0.1 kilitli ATR
  sarkma gerekir. İki tarafı aynı mumda aşan setup iptal edilir.
- Varsayılan Require Close Back Inside=true: sweep mumunun kapanışı aralık
  içinde olmalı. false seçilirse ayrı re-entry kapanışı beklenir. Her durumda
  POC onayı **re-entry mumundan sonraki** kapanışta aranır.
- LONG: downside sweep -> aralığa dönüş -> önceki close <= POC ve yeni close
  > POC. SHORT simetrik. Sweep öncesi POC cross işlem üretmez.
- Sweep uç noktası onaya kadar takip edilir. Onayda LONG stop = en düşük fiyat
  -0.1 kilitli ATR, SHORT stop = en yüksek fiyat +0.1 kilitli ATR; stop kilitlenir.
- Range sonrası en fazla 30 mum, sweep sonrası en fazla 12 mum geçerli.
  Süre aşımı/gap/reset eski sweep'i yeni POC cross'una bağlayamaz.
- Giriş onaydan sonraki mum açılışı; TP = gerçekleşen araştırma girişine göre
  2R. Gap stopun yanlış tarafına açılırsa giriş geçersiz sayılır. Tek pozisyon
  / sembol, pyramiding=0. TP/SL sabit; veri sonunda açık olan pozisyon pending.
- Aynı mumda TP/SL bilinmeyen sıra: stop önce, belirsizlik sayısı ayrıca.
  Açılışta aşılan bariyer önce bilinir; stop gap'i açılıştan fiyatlanır.
- LONG ve SHORT ayrı raporlanır. Brüt ve %0.20/%0.40 toplam maliyet sonrası
  getiri/R; funding **not_modeled**. Portföy/gerçek dolum/hesap PnL iddiası yok.
- Kullanıcının ölçüsü ayrıca: girişten 24s içinde %2/%3/%5/%10 hareket,
  hedef öncesi ters hareket, süre, MFE/MAE. Bunlar 2R TP/SL sonucu ile karışmaz.

## Veri ve kontrol

- 1h: mevcut 89 Binance USD-M kontratı, 2024-07-01–2026-07-01. Yerel parquet
  ve manifest kaynakları; bunların özgün ZIP checksum'ları bu turda mevcut
  değildir. Kaynak SHA-256 ve OHLC/zaman/gap denetimi yapılır.
- Birincil kısa TF kontrolü: eski core30'un aynı USD-M kontratları için 15m,
  aynı 24 ay, resmi aylık Binance ZIP + CHECKSUM. Eksik ay uydurulmaz.
- İlk 18 ay (2024-07–2025-12) açıklayıcı keşif; son 6 ay (2026-01–2026-06)
  sabit parametreli tarihsel kontrol. Sınır aşan çıkışlar ilgili bölüme girmez.
  Kontrol sonucu sonrası ikinci parametreye geçilmez.
- Piyasa rejimi yerine ilk raporda takvim çeyrekleri ayrıca görünür. Güncel
  coin listesi survivorship yanlılığı taşır; “tüm listeli coinler” diye sunulmaz.
- En az 30 olgun kayıt ve 28 farklı olay günü olmadan başarı oranı güven puanı
  gibi kullanılamaz. Yeterli örnek de tek başına güvenilirlik kanıtı değildir.

## Pine eşliği

Pine v6 dosyası aynı setup/state/POC mantığını gösterir. Commission, slippage ve
initial capital Strategy Properties üzerinden değiştirilir; bunlar strategy()
bildiriminde sabit tür istediği için sahte input bağlantısı yapılmaz. Emir dolumu
yeniden hesabında yalnız position_avg_price ve önceden kilitlenmiş stop okunur;
dolum mumunun high/low/close'u yeni sinyal veya pozisyon miktarı için kullanılmaz.
TradingView broker-emulator/bar-magnifier sırası Python stop-first ile aynı
olmayabilir. Pine derleyicisinde canlı doğrulama yapılamazsa açıkça bildirilir.
