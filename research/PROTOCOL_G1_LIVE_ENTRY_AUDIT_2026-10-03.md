# Güncel G1 giriş denetimi — 3 Ekim 2026

Bu çalışma eski 89-coin vekil testinin yerine güncel bildirimi inceler. Yeni
strateji veya OOS testi değildir. Pano hedef sonuçları önceden görüldü;
aşağıdaki fiyat karşılaştırmaları sonuçlar hesaplanmadan sabitlendi.

- Kaynak: `trade1-data/data.json`; 2026-10-03 18:00:19 UTC anlık görüntüsü.
- Ana grup: teslim kanıtlı son **20** G1, başarıya göre eleme yok. Eksik veya
  henüz olgunlaşmamış kayıtlar kayıp/başarılı eski kayıtlarla değiştirilmez.
- Kullanıcının beşli serisiyle karşılaştırma: 1 Ekim 13:00–2 Ekim 08:01 UTC
  arasındaki ardışık MOVR, SYN, US, CAP, CT. Bu grup açıklayıcıdır; parametre
  seçmek veya gelecekte %100 başarı iddia etmek için kullanılmaz.
- Yalnız aynı Binance USD-M kontratının resmi 1dk OHLC verisi. 20 kısa pencere
  için public `/fapi/v1/klines`; API anahtarı gerekmez. Ham yanıt, istek
  aralığı ve SHA-256 yerel araştırma klasöründe korunur. Eksik bar uydurulmaz.
- Teslimin içinde olduğu kısmi mum giriş hesabında kullanılmaz. İlk tam 1dk
  mumun açılışı erişilebilir giriş **vekili**; gerçek dolum/ask fiyatı değil.
- Son zaman teslim +4 saattir; bekleyen girişe ek süre verilmez. Yalnız bu
  aralıkta tamamen kapanan mumlar kullanılır; ilk/son kısmi dakikalar bilinmez.
  Yayın anından sonraki fiyatlar bu anlık görüntüye eklenmez.
- Ayrı hesaplar: bildirim referansı + 1dk yol, ilk tam dakika açılışı,
  bundan 5dk ve 15dk sonraki açılışlar. Ek teyit: ilk 5 tam mum kapandıktan
  sonra son kapanış ilk açılıştan ve önceki kapanıştan büyük, son low önceki
  low'dan düşük değilse altıncı mum açılışı. Aksi halde `no_entry`.
- TP %2/%3/%5/%10 dokunması stopsuz brüt fiyat ölçümüdür. TP %2/%3 ile sabit
  SL %2/%3 ayrı tanısal karşılaştırmadır. Aynı 1dk mumda ikisi görülürse
  stop önce; açılış zaten bariyer dışındaysa açılış sırası bilinir. Stop altı
  gap daha kötü açılıştan hesaplanır. Ücret+kayma toplam %0,20 ve %0,40;
  funding **not_modeled**, bunlar funding dahil net kâr değildir.
- Hedef öncesi MAE için hedef mumunu hariç/dahil iki sınır raporlanır. Geleceği
  görerek dipten giriş/tepeden çıkış yok; fiyat düşüşü tek başına kod hatası değil.
- G1 canlı koşulları, evren, zamanlama, TP/SL veya Telegram değiştirilmez.
  Bir aday geçmiş beşlide iyi görünürse otomatik canlıya alınmaz.
