# Tarihsel G1 metrics ek protokolü — 2026-10-06

2026-10-05 tarihsel evren ön kaydının OI/LS ayağını ayrıntılandırır.
Henüz bu evrenin getiri sonuçlarına bakılmadı; eşik veya evren değiştirmez.

Yalnız P1 koşulu doğru olan saatlerin sözleşme-günleri ve bir önceki bağlam
günü için resmî USD-M daily metrics ZIP + CHECKSUM indirilir. Eski, checksum
kanıtı olmayan parquet dosyaları doğrulanmış veri yerine geçmez. Arşiv 404,
ağ/parse/checksum hatası ve alan eksikliği ayrı saklanır. Ağ/veri işleme
hatası varken G1 değerlendirme çalışmaz. 404 olan dönemlerden sonuç uydurulmaz:
çalışma yalnız eşleşen alt örneklem ve tamlık oranıyla sunulabilir.

OI: bar açılışı t ve t-1h TAM saat damgası; LS: t TAM saat damgası.
Her iki OI pozitif, LS sonlu ve >=0 olmalı. 5m metrics kaydı saat başına
yuvarlanmaz; t+55m veya t+1h gelecekteki snapshot kullanılmaz. Yayın gecikmesi
arşivde yoktur: bu eşleşme gerçek zamanda erişilebilen API ile tam eşdeğer
olduğu iddiasını taşımaz. OI biriminin aynı ham sözleşmede kaldığı varsayılır.

Koşul P1 & OI değişimi >=%2 & hesap LS<1, 24h coin cooldown. P1 false ise
G1 kesin false, ancak 25 kesintisiz mum yoksa fiyat koşulu da UNKNOWN'dır.
P1 true ve metrics eksikse durum UNKNOWN; false yapılmaz.
UNKNOWN/boşluktan sonra gelen ilk true yeni kenar sayılamaz: önce bilinen
false, sonra true gerekir. Bu muhafazakâr seçimde bastırılan kenarlar ayrıca
sayılır. Yeni listedeki ilk bilinen false→true normal çalışır. Eksik veri
başarısız işlem diye paydaya eklenmez, ancak eksik kapsam görünür kalır.

Ölçüm önceki ön kayıttaki sonraki 1h open / 4h horizon close, 20/40bp,
funding not_modeled, 24h %2/%3/%5/%10 dokunmaları. Gerçek teslim fiyatı,
gerçek dolum, likidasyon haritası veya botun güncel canlı başarı oranı değil.
Bölüm sınırlarını aşan yollar pending; gap unavailable. OOS diye sunulmaz.
Saatlik olumlu sonuç dakikalık giriş araştırması için yalnız aday oluşturur;
90 günlük ileri gözlem olmadan canlı strateji/eşik değişmez.
