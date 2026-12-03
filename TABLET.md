# Samsung tablette 7/24 çalıştırma (Termux) — önerilen ücretsiz yol

**13 Ekim demo denemesi:** Ana sinyal botundan ayrı, varsayılan kapalı
[Binance Futures testnet pilotu](TESTNET_PILOT.md). Yalnız yeni G1 bildirimlerini
sanal emirle dener; gerçek hesabı veya mevcut pozisyonları yönetmez. Kurulum
adımlarını dosyalar tablete aktarıldıktan sonra uygula; otomatik boot eklenmedi.

**24 Eylül güncellemesi:** İşlem dışı spot sembolleri taramadan ayırma ve
ortamda 10 sn kalan kapanış ayarını düzeltme:
[SPOT_AVAILABILITY_2026-09-24.md](SPOT_AVAILABILITY_2026-09-24.md).

**23 Eylül güncellemesi:** Gün içi rejim ve ufuk içi sinyal koşulu uyarıları:
[kurallar ve tablet adımları](SIGNAL_WATCH_2026-09-23.md).

**22 Eylül güncellemesi:** 5 saniyelik kapanış payı, bağlantı yeniden kullanımı
ve mevcut kurulumu güncelleme adımları [SCAN_SPEED_2026-09-22.md](SCAN_SPEED_2026-09-22.md).
Süre sınırı olmadan boğa rejimi TP2/TP3 hesapları
[araştırma raporunda](research/MARKET_REGIME_EVENTUAL_TOUCH_2026-09-22.md).

**11 Eylül güncellemesi:** Telegram gecikme düzeltmesi ve kalan sunum/ölçüm
işlerini birlikte alma adımları [TELEGRAM_LATENCY.md](TELEGRAM_LATENCY.md)
içindedir. Paket yayımlanmadan `git pull` yeni kodu getirmez.

Evde prize takılı bir Android tablet, bu bot için **ücretsiz bulutlardan daha
iyi** bir sunucudur: ev internetinin IP'si temizdir (Binance bulut paylaşımlı
IP'lerini yasaklıyor — Render'ın bu yüzden öldüğünü gördük), aylık ücret yok,
uyku/idle sorunu yok. Bildirimler Telegram ile geldiği için botun
NEREDE koştuğu fark etmez — tablet evde çalışır, sinyaller telefonuna düşer.

> iPhone bu iş için uygun DEĞİL: iOS, arka planda serbest işlem çalıştırmaya
> izin vermez (birkaç dakikada dondurur). Telefonda Telegram bildirimleri ve
> public GitHub Pages panosu kullanılır.

## Kurulum (bir kez, ~15 dk)

### 1) Termux'u kur
- Tabletin tarayıcısından [f-droid.org](https://f-droid.org) → F-Droid'i indir
  ve kur (bilinmeyen kaynak iznini onayla) → F-Droid içinden **Termux**'u kur.
- **Play Store'daki Termux'u KULLANMA** — eski ve bozuk; F-Droid sürümü gerekir.

### 2) Termux içinde botu kur
Termux'u aç, sırayla yaz:

```bash
pkg update -y && pkg upgrade -y
pkg install -y python
```

Kodu tablete indir (iki yoldan biri):

**Yol A — ZIP (kolay):** Tablet tarayıcısında GitHub'a gir →
`ss4181/trade1` → yeşil **Code** → **Download ZIP**. Sonra Termux'ta:
```bash
termux-setup-storage        # izin sorar, onayla
cd ~
unzip ~/storage/downloads/trade1-main.zip
mv trade1-main trade1
cd trade1
```

**Yol B — git/SSH (güncellemeler kolay, token geçmişe yazılmaz):**
```bash
pkg install -y git openssh
ssh-keygen -t ed25519 -C "trade1-tablet"
cat ~/.ssh/id_ed25519.pub
```
Çıkan public anahtarı GitHub → Settings → SSH and GPG keys bölümüne ekle.
Ardından:
```bash
git clone git@github.com:ss4181/trade1.git
cd trade1
```

Her iki indirme yolundan sonra proje bağımlılıklarını kur:

```bash
cd ~/trade1
pip install -r requirements.txt
```

### 2b) Python sürümünü sabitle (önemli)

CI ve `.python-version` **3.12** kullanır. Termux `pkg upgrade` Python'u
3.14'e çekince site-packages kaybolur ve bot günlerce düşebilir (2026-08-01).

```bash
python -V    # 3.12.x olmali; 3.14+ ise asagidaki uyarilari oku
```

- `pkg upgrade` yapmadan önce `python -V` not et; sürüm değiştiyse hemen
  `pip install -r requirements.txt` çalıştır.
- Python 3.14+ görürsen boot loguna `DIKKAT: Python 3.14+` yazılır. Mümkünse
  3.12'de kal (`pkg install python` ile yeni major'a geçme).
- Cloud tarayıcı ve tablet bekçisi de 3.12'ye hizalandı.

### 3) .env dosyasını oluştur
```bash
cp .env.example .env
nano .env
```
Şu 2 satırı kendi değerlerinle doldur (değerler sende — BotFather
panelinden; kimseyle paylaşma):
```
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
```
Kaydet: `Ctrl+O`, Enter, `Ctrl+X`.
Dosya izinlerini daralt:
```bash
chmod 600 .env
```

### 4) Test et
```bash
python signal_bot.py --test-notify   # Telegram'a TEST mesaji gelmeli
python signal_bot.py --check         # su an aktif kurulumlar
```

### 5) 7/24 başlat
```bash
termux-wake-lock
python -m uvicorn server:app --host 0.0.0.0 --port 8000
```
Bu birleşik mod hem tarama döngüsünü hem `/signals/latest` JSON API'sini
başlatır. Aynı anda ayrıca `python signal_bot.py` çalıştırma; tek-instance
kilidi ikinci tarayıcıyı reddeder.
Termux bildirimi durum çubuğunda kalır — **kaydırıp kapatma** (kapatırsan
işlem ölür). Ekran kapanabilir, sorun değil.

### 6) Samsung'un botu öldürmesini engelle (ÖNEMLİ)
One UI arka plan uygulamalarını agresif kapatır. İkisini de yap:
- **Ayarlar → Uygulamalar → Termux → Pil → Kısıtlanmamış (Unrestricted)**
- **Ayarlar → Pil (→ Arka plan kullanım limitleri) → Uyuyan uygulamalar**
  listesinden Termux'u çıkar / "Hiç uyutulmayan uygulamalar"a ekle.

Tableti prize takılı ve Wi-Fi açık tut.

## Telegram'dan komutla kontrol (tablete hiç dokunmadan)

Bot çalışırken **Telegram'dan bota komut yazabilirsin** — tabletin başına
gitmene gerek yok. Botunla sohbete şunları yaz:

- **/start** veya **/help** — bot yaşıyor mu + komut listesi
- **/check** — şu an aktif kurulumları getirir (birkaç saniye sürer)
- **/performans** — gerçekleşen sinyal sonuçları vs backtest beklentisi
- **/status** — kaç tarama yapıldı, son tarama ne zaman, hata var mı
- **/piyasa** — kapanmış BTC günlük verisiyle ayı/geçiş/boğa ve boğa alt türü

Ayrıca her gün saat ~09:00'da (TR) bölümlü bir **günlük özet** gelir. Özet;
son 24 saatteki olayları, gerçekten gönderilen/sessiz kalan kayıtları,
tarama sağlığını ve kısa canlı karnesini ayırır. Mesaj gelmiyorsa botu ve
Termux'u kontrol et.

Telegram raporları artık ortak, okunabilir kart düzenindedir:

- **Sinyal:** başlık, fiyat/ufuk, tetikleyen göstergeler, “neden geldi?”,
  kanıt/risk ve mekanik fiyat referansları.
- **/performans:** doğrulanmış canlı kohortlar ile S5/S6 gözlem kanalını
  birbirine karıştırmaz; kişisel TP dokunma karnesi ayrıca görünür.
- **/check:** o an aktif koşulları listeler; bildirim göndermez.
- **/status:** tarama, bildirim kapısı, S2 araştırma izni ve erişim durumunu
  ayrı bölümlerde gösterir.
- **Araştırma / Forward OI:** veri kapsamı, kalite kapıları, kural tablosu ve
  karar uyarısı ayrı başlıklardadır.

Bu raporlar gözlem ve ölçüm içindir; bot emir açmaz ve yatırım tavsiyesi
değildir.

### Pano ve Telegram ölçümlerini okuma

Mesajlarda ve panoda iki farklı sonuç göreceksin: `TP dokunması`, bildirim
referansından sonra coin fiyatının hedefe değmesidir; `Net zaman çıkışı` ise
sonraki saatlik açılıştan ufuk kapanışına kadar olan fiyat değişiminden
varsayılan 12 bp maliyetin düşülmesidir. Birincisi senin “%2–3 görünce
kapatırım” gözlemin için, ikincisi stratejilerin sabit zaman karşılaştırması
içindir; aynı başarı oranı değildir.

Pano tablosunda piyasa/evren ve ölçüm sürümü filtreleri bulunur. `UNKNOWN`,
`legacy_unknown`, `pending` ve `küçük N` değerleri veri eksikliği veya yetersiz
örneklem uyarısıdır; başarısız işlem olarak sayılmaz. S2 için funding nakit
akışı modellenmediğinden mevcut K/Z sayısı **funding hariçtir**; yanında
`not_modeled` bilgisi bulunur. Aktif satır geçici referanstan hesaplanan tahmin,
olgun satır zaman çıkışı ölçümüdür. Mevcut toplu arşivde eski/yeni motor ve
teslim kayıtları birlikte olabilir. Ölçüm sürümü bilinmeyen eski olaylar
hedef/MFE oranlarına katılmaz; ayrıca sayılır.

Yeni TP/SL deneyi için PC'de hazırlanmış JSON'u panodaki “Paper raporu seç”
alanından açabilirsin. Dosya yalnız tarayıcıda okunur; botun verisine eklenmez.
Rapor yoksa “Yeni yöntemle değerlendirilmedi” görünür. “Raporu kaldır” ve
sayfayı yenileme yerel görünümü temizler. Her kohortun N/ölçülen/pending/eksik
sayıları, motor ve deney ayarları ayrı gösterilir; USD-M tam net hesaplanmaz.
Ham signals.log veya özel outbox dosyasını bu alanda açma; yalnız üretilmiş
paper raporu JSON'unu seç. Veri hazırlama PC işidir, tablet taramasına eklenmez.

Yöntem kararlarının tam kaydı: [research/CORE_EXECUTION_PROTOCOL.md](research/CORE_EXECUTION_PROTOCOL.md).
Bu pano emir açmaz; hedefe dokunma verisi gerçek dolum veya garanti edilmiş
getiri anlamına gelmez.

Güvenlik: bot yalnızca **senin** ve **onayladığın** chat'lerden gelen
komutlara cevap verir; botu bulan bir yabancı yalnızca `/myid` ve `/katil`
kullanabilir (ikisi de hiçbir yetki vermez). Yönetim komutları
(`/onayla`, `/kaldir`, `/aboneler`) **sadece** `TELEGRAM_CHAT_ID`'de çalışır.
Bu kurulum açık port/public URL gerektirmez (bot Telegram'a *dışarı* bağlanır —
ev interneti arkasında sorunsuz).

İstersen komutların Telegram'da menü olarak çıkması için: BotFather'a
`/setcommands` yaz, botunu seç, şunu yapıştır:
```
start - bot yasiyor mu + komutlar
check - su an aktif kurulumlar
performans - canli sonuclar vs backtest
status - bot durumu
katil - botu kullanmak icin izin iste
myid - kendi chat ID'in
aboneler - abone listesi (yalniz sahip)
onayla - bekleyen istegi onayla (yalniz sahip)
kaldir - aboneligi kaldir (yalniz sahip)
```

### Düğmeler (komut yazmadan kullan)

Bota **`/start`** yaz → yazı alanının altında kalıcı düğmeler çıkar:
**🔎 Kontrol · 📊 Performans · 🌐 Piyasa · ℹ️ Durum · 🧪 Araştırma · ❓ Yardım** (sende ek olarak
**👥 Aboneler**). Bir daha komut yazmana gerek yok; düğmeler sohbette kalır.
Kaybolursa **`/menu`** yaz.

Ayrıca katılım isteği geldiğinde mesajın altında **✅ Onayla / ❌ Reddet**
düğmeleri çıkar — arkadaş eklemek tek dokunuş. Bu düğmeler yalnız sende
çalışır; başkası dokunursa bot "yalnız bot sahibine açık" der.

### Arkadaş ekleme — Yol 1: Telegram'dan onayla (en kolay, önerilen)

`.env` düzenlemek ve botu yeniden başlatmak **gerekmez**:

1. Arkadaşın botu açıp **`/katil`** yazar.
2. Sana Telegram'dan bildirim düşer: adı, chat ID'si ve **✅ Onayla / ❌ Reddet**
   düğmeleri.
3. **✅ Onayla**'ya dokun (ya da `/onayla <id>` yaz).
4. Bitti — arkadaşın anında onay mesajı alır, sinyaller ona da gitmeye başlar.
   Onaylılar diske yazılır, bot yeniden başlasa da korunur.

Diğer yönetim komutları (yalnız sende çalışır):
- **`/aboneler`** — kimler abone + bekleyen istekler
- **`/kaldir <id>`** — aboneliği kaldır

Güvenlik: `/katil` herkese açık ama **hiçbir yetki vermez** — yalnızca sana
istek iletir. Onaylı arkadaşlar **başka arkadaş ekleyemez** (`/onayla` yalnız
`TELEGRAM_CHAT_ID`'de çalışır). `.env`'deki sabit liste ve senin kendi
aboneliğin `/kaldir` ile silinemez.

### Arkadaş ekleme — Yol 2: Telegram grubu (tek sohbette herkes)

Herkesin aynı akışı görmesini istiyorsan grup kur; arkadaş eklemek tamamen
Telegram'ın kendi davet mekanizmasıyla olur:

1. Telegram'da bir grup oluştur, **botu gruba ekle**.
2. Grupta **`/myid`** yaz → bot grubun ID'sini verir (başında `-` olan negatif
   bir sayı, örn. `-1001234567890`).
3. Grupta **`/katil`** yaz → sana istek düşer → **`/onayla -100…`** de.
4. Artık sinyaller gruba düşer. **Yeni arkadaş eklemek = gruba davet etmek**
   (davet bağlantısı/kişi ekle) — botta hiçbir şey yapmana gerek yok.

Şerh: gruptaki **herkes** komut çalıştırabilir (`/check` gibi) ve tüm
sinyalleri görür; yönetim komutları yine yalnız sende. Gruptan çıkardığın kişi
otomatik olarak sinyalleri görmeyi bırakır. Grupta komutları `/check@botadi`
biçiminde yazmak gerekebilir (Telegram gruplarda böyle yönlendirir) — bot her
iki biçimi de kabul eder.

### Arkadaş ekleme — Yol 3: elle `.env` (eski yöntem)

Arkadaşların da `/check` / `/status` kullanabilsin ve otomatik sinyalleri alsın:

1. Arkadaşın botu Telegram'da açıp **/myid** yazsın → bot ona chat ID'sini verir.
2. Arkadaşın o ID'yi sana iletsin.
3. `.env`'de `TELEGRAM_ALLOWED_CHAT_IDS`'e virgülle ekle, örn:
   ```
   TELEGRAM_ALLOWED_CHAT_IDS=11111111,22222222
   ```
4. Botu yeniden başlat (`Ctrl+C` → `python -m uvicorn server:app --host 0.0.0.0 --port 8000`).

Artık listedekiler komut verebilir **ve** yeni sinyaller onlara da düşer.
İzin listesinde olmayan biri komut yazarsa bot yok sayar (yalnızca /myid'e
cevap verir). Tam açık mod istersen `.env`'e `TELEGRAM_OPEN=true` — ama o zaman
botu bulan herkes komut verebilir (otomatik sinyaller yine sadece listedekilere
gider).

## Günlük kullanım

- Sinyaller kendiliğinden Telegram'a gelir; tablete dokunman gerekmez.
- Mesajlar kısa bölümlere ayrılır: fiyat/ufuk, tetikleyen ölçümler, neden,
  dondurulmuş test + hedef/ters-dokunma kanıtı ve mekanik referanslar. S2
  bildirimleri özellikle **ARAŞTIRMA · Güven: DÜŞÜK** yazar; işlem teyidi
  değildir. S2'yi yeniden sessiz ölçmek istersen `.env` içine
  `S2_RESEARCH_PUSH=false` ekleyip botu yeniden başlat.
- Push edilen bir sinyalden sonra coin fiyatı bildirim fiyatına göre +%2 veya
  +%3 hedefe ulaşırsa bot ayrıca bir kez hedef bildirimi yollar. +%5 ve +%10
  hedefleri bildirim üretmeden pano analitiği için izlenir. Bu yüzde
  **brüt coin fiyat değişimidir; ücret/slippage düşülmez, kaldıraçlı ROE
  değildir** ve bot emri kapatmaz.
  Hedef geçmişi web panosunda da görünür. Kayıt `.price_target_state.json`
  dosyasında tutulur; dosyayı elle silme. Güncellemeden sonraki ilk çalışmada
  eski kayıtlar API yükünü sınırlamak için gruplar halinde sessizce tamamlanır;
  geçmiş hedefler için gecikmiş Telegram mesajı gelmez.
- Anlık kontrol için en kolayı Telegram'dan **/check** yazmaktır; çalışan
  Boot servisini durdurmaya gerek yok.
- Tablet yeniden başlarsa: ya aşağıdaki **Otomatik başlatma**yı kur (önerilir)
  ya da Termux'u açıp `cd trade1 && termux-wake-lock && python -m uvicorn server:app --host 0.0.0.0 --port 8000`.

## Otomatik başlatma (Termux:Boot — önerilir)

Tablet yeniden başladığında bot kendiliğinden kalksın:

1. F-Droid'den **Termux:Boot** uygulamasını kur ve **bir kez aç** (şart —
   açmazsan Android boot iznini vermez).
2. Termux'ta:
   ```bash
   mkdir -p ~/.termux/boot
   ln -sfn ~/trade1/termux/boot-signal-bot.sh \
     ~/.termux/boot/boot-signal-bot.sh
   ```
   Symlink kullanıldığı için sonraki `git pull`, Boot betiğinin güncel
   sürümünü otomatik kullanır; yeniden kopyalama gerekmez.
   `chmod +x` **gerekmez** — betik depoda çalıştırılabilir (`100755`) olarak
   kayıtlı. (2026-08-04'e kadar `100644` idi ve dokümanda `chmod +x` yazıyordu;
   Termux'ta `core.fileMode` açık olduğu için bu chmod *yerel değişiklik* sayılıp
   `git pull`'u bloke ediyordu, stash'lenince de betik `Exit 126` veriyordu.)
3. Test: tableti yeniden başlat → 1-2 dk sonra Telegram'dan `/status` at →
   cevap geliyorsa otomatik başlatma çalışıyor. Çıktılar `~/trade1/bot.out.log`
   dosyasına yazılır.

### Android güncellemesi / yeniden başlama sonrası (22 Kasım 2026 dersi)

Tablet bir sistem güncellemesiyle kapandı; bot saatlerce taramadı ve GitHub
bekçisinin uyarısı ancak 5,1 saat sonra geldi. İki ayrı sorun var:

**1) Açılışta bot neden kalkmayabilir?** Her açılışta boot betiği
`bot.out.log`'a iz bırakır. Yeniden başlamadan sonra kontrol et:

```bash
grep "boot betigi basladi" ~/trade1/bot.out.log | tail -n 3
```

Yeni satır yoksa Termux:Boot betiği hiç çalıştırmamıştır. Sık nedenler:

- **Ekran kilidi (PIN/desen/şifre):** Şifreli Android cihazlarda açılış
  olayı, yeniden başlamadan sonra **ilk kilit açılışına kadar** uygulamalara
  gelmez. Gece güncellemesinden sonra tablet kilit ekranında beklerse bot da
  bekler. Yalnız bot için kullanılan tablette ekran kilidini **Yok/Kaydırma**
  yap, ya da her güncellemeden sonra kilidi bir kez açmayı alışkanlık edin.
- **Pil kısıtlaması:** Termux **ve** Termux:Boot için Ayarlar → Uygulamalar →
  Pil → **Kısıtlanmamış**. Samsung'da "Uyuyan uygulamalar" listesinden çıkar;
  bazı markalarda ayrıca "Otomatik başlatma" izni gerekir.
- **Termux:Boot hiç açılmadı / güncellendi:** uygulamayı bir kez aç, sonra
  `ls -l ~/.termux/boot/` ile betik bağlantısının durduğunu doğrula.
- **Otomatik sistem güncellemesi:** Ayarlar → Yazılım güncelleme →
  otomatik indirme/yüklemeyi kapat; güncellemeyi sen yanındayken yap.
- Tablet güncellemeden sonra **kapalı kaldıysa** cihazda hiçbir ayar yardım
  edemez; geriye yalnız hızlı haber almak kalır (aşağıda).

Bot uzun bir boşluktan sonra (varsayılan 20 dk+) ilk taramasını yapınca
Telegram'a **"🟢 Bot yeniden ayakta"** mesajı gelir: boşluk süresi ve
tabletin o arada yeniden başlayıp başlamadığı yazar. Widget ile güncelleme
gibi kısa yeniden başlatmalar sessiz kalır (`LIVENESS_RECOVERY_MIN_GAP_MIN`).

**2) Hızlı haber al: dış canlılık bekçisi (önerilir).** GitHub'ın zamanlanmış
işleri yoğunlukta saatlerce gecikir; `watchdog.py` bu yüzden yalnız son
çaredir. Tablet her başarılı taramadan sonra bir bekçi servisine "canlıyım"
pingi atabilir; ping gelmezse servis kendisi haber verir (~20 dk):

1. [healthchecks.io](https://healthchecks.io) → ücretsiz hesap → **Add Check**.
   Schedule: **Period 5 dakika, Grace 15 dakika**.
2. **Integrations → Telegram** seç, ekrandaki adımlarla kendi sohbetine bağla
   (istersen e-posta da ekle).
3. Check'in ping adresini kopyala (`https://hc-ping.com/...`) ve tabletteki
   `~/trade1/.env` dosyasına ekle — adres gizlidir, repoya/sohbete yazma:
   ```
   HEARTBEAT_PING_URL=https://hc-ping.com/<senin-uuid>
   ```
4. Botu yeniden başlat (widget **Yeniden başlat**). Telegram `/status` içinde
   `Dış canlılık bekçisi: açık` görünmeli; healthchecks panelinde check
   birkaç dakika içinde **up** olur.
5. Test: botu widget ile durdur → ~20 dk içinde uyarı gelmeli → tekrar başlat.

Bot Binance'e ek istek atmaz; ping yalnız tarama başarılıysa gider, hata
olursa sessizce atlanır ve taramayı etkilemez.

> Boot betiği kuruluyken bot açılışta zaten çalışır. Elle ikinci kopya
> başlatma; tek-instance kilidi bunu reddeder. Durumu
> `pgrep -af "signal_bot.py|uvicorn server:app"` ile kontrol et
> (FastAPI kuruluysa ayrıca `http://127.0.0.1:8000/health`).

### Boot servisini güvenli durdur / güncelle / başlat

```bash
cd ~/trade1
touch .stop-signal-bot
pkill -f "uvicorn server:app"     # wrapper stop dosyasini gorup yeniden baslatmaz
pkill -f "python signal_bot.py" 2>/dev/null || true  # FastAPI yoksa dogrudan mod
termux-wake-unlock

git pull                          # gerekliyse guncelle
rm -f .stop-signal-bot
nohup ./termux/boot-signal-bot.sh >/dev/null 2>&1 &
```

Temiz kapanış veya stop dosyası wake-lock'u bırakır; gerçek bir çökmede wrapper
yeniden dener (ilk denemelerde 15 sn; 5 ardışık başarısızlıktan sonra 5 dk'ya
çıkar ve loga `DIKKAT: ... Bot AYAKTA DEGIL` yazar).

### Arıza: `No module named uvicorn` / paketler kayboldu

**Belirti:** `bot.out.log` aynı satırı sürekli tekrarlar, `pgrep -af "uvicorn
server:app"` boş döner, Telegram komutları cevapsız kalır (komut dinleyicisi
uygulamanın içinde çalıştığı için bot ayakta değilse hiçbir komut işlemez).

**Sebep:** Termux'ta `pkg upgrade` Python'u yükseltince site-packages sürüm
klasörüyle birlikte görünmez olur ve pip ile kurulmuş **tüm** paketler kaybolur.
2026-08-01'de bu yaşandı (Python 3.14'e geçiş); bot 3 gün ayakta değildi. Bulut
yedeği arada sinyal göndermeye devam ettiği için fark edilmesi gecikti.

**Çözüm:**
```bash
cd ~/trade1
git pull
pip install -r requirements.txt
```
Sonra yukarıdaki "güvenli durdur / güncelle / başlat" bloğunu çalıştır.

### `watchfiles` / `maturin` / Rust derleme hatası

Eskiden `uvicorn[standard]` kuruluyordu; extras içindeki **watchfiles** Rust ile
derleniyor ve Android/aarch64 için hazır wheel yok (`Target triple not supported
by rustup: aarch64-unknown-linux-android`). Bu yüzden bağımlılıklar ikiye
ayrıldı:

| Dosya | İçerik | Gerekli mi? |
|---|---|---|
| `requirements.txt` | `requests` + `websocket-client` — saf Python | **Zorunlu.** Tarama, Telegram ve geriye oynatılamayan USD-M likidasyon arşivi bununla çalışır |
| `requirements-server.txt` | + `fastapi`, `uvicorn` (extras YOK) | Opsiyonel. `/signals/latest`, `/health` ve `/ping` HTTP uçları için |

Boot betiği bunu kendi başına yönetir: çekirdek paket eksikse bir kez kurmayı
dener; FastAPI/uvicorn yoksa bir kez `requirements-server.txt` dener, yine
olmazsa **`python signal_bot.py`** ile doğrudan başlar. Bu modda HTTP API
devre dışıdır, **Telegram komutları ve LAN panosu çalışır**.

## Web panosu (telefondan/bilgisayardan izleme)

Bot çalışırken tablet, ev ağında bir izleme sayfası sunar:

1. Tabletin IP'sini öğren — Termux'ta:
   ```bash
   ifconfig 2>/dev/null | grep -A1 wlan0 | grep inet
   ```
   (ya da bot başlarken yazdığı `web panosu: http://...` satırına bak.)
2. **Aynı Wi-Fi'daki** telefonunun/bilgisayarının tarayıcısında aç:
   `http://<tablet-ip>:8181` — telefonda yer imlerine ekle.

Panoda: geçmiş + güncel tüm sinyaller (sessize alınanlar dahil, etiketli),
giriş referansı ve son çıkış zamanı, **AKTİF** sinyallerde güncel fiyata göre
anlık kâr/zarar, **OLGUN** sinyallerde gerçekleşen sonuç, TP2/TP3/TP5/TP10
dokunma oranları, hedef öncesi ters hareket ve MFE/MAE bulunur. Kişisel başarı
kriteri varsayılan olarak sinyal ufku içinde coin fiyatının +%2'ye dokunmasıdır;
aktif olaylar başarı oranının paydasına alınmaz. Alt tablo metin, strateji,
durum, güven, bildirim, hedef sonucu ve dönemle filtrelenip farklı ölçülere göre
sıralanabilir. Pozisyon tutarı girişi kaldıraçsız yaklaşık $ karşılığını gösterir.
Sayfa 60 sn'de bir kendini yeniler.

> Güvenlik: sayfa yalnızca ev ağında görünür (şifre yok). Modeminde port
> yönlendirme yapıp internete AÇMA. GitHub Pages yolu da şifreli değildir ve
> yayımlanan sinyal verisi herkese açık olur.

Birleşik Uvicorn ayrıca `0.0.0.0:8000` üzerinde `/signals/latest`, `/health`
ve `/docs` uçlarını LAN'a açar. Bunlarda varsayılan kimlik doğrulama yoktur;
yalnız güvendiğin Wi‑Fi/VPN'de kullan, modemden 8000/8181 port yönlendirmesi
yapma. CORS ayarı curl/native istemcileri engelleyen bir güvenlik duvarı değildir.

Panoda **strateji kartına** tıklayınca o stratejinin nasıl çalıştığı (giriş
koşulu, çıkış, backtest, risk) açılır; **sinyal satırına** tıklayınca o
bildirimin tam olarak hangi koşullarla geldiği ("Neden geldi") + fiyat
senaryoları açılır.

## Her yerden erişim (GitHub Pages — evden uzaktayken de)

LAN panosu sadece ev ağında çalışır. Telefonun mobil veriyle her yerden
erişebilmen için bot, pano verisini GitHub'a yazar ve GitHub ücretsiz bir
sayfa olarak sunar. **Not:** bu sayfa herkese açık olur (sen "sorun yok"
dedin); içinde sır yoktur (sadece sinyaller + fiyatlar — token/chat-id/anahtar
ASLA yayımlanmaz, `.env` gitignore'da).

**1) GitHub'da fine-grained token oluştur** (dar yetkili, güvenli):
- [github.com/settings/tokens](https://github.com/settings/tokens) →
  **Fine-grained tokens** → **Generate new token**.
- **Repository access** → *Only select repositories* → `trade1`.
- **Permissions** → *Repository permissions* → **Contents** → **Read and write**.
- Süre (expiration) uzun seç (örn. 1 yıl). **Generate** → token'ı kopyala.

> **"Zaten `git pull` yapabiliyorum, token'ım var" —** o token büyük olasılıkla
> yalnız **okuma** yetkili (git pull için yeterli). Yayımlama **yazma** ister;
> bot okuma-token'ıyla `403` alıp yayını kapatır ve sana net uyarı yazar. Yani
> yukarıdaki adımda **yazma-yetkili** bir token oluştur.

**2) Tablette `.env`'e ekle:**
```bash
cd ~/trade1
nano .env
```
Tek satır yeter — **repo adı git remote'undan otomatik bulunur**:
```
GITHUB_TOKEN=github_pat_...
```
Kaydet (`Ctrl+O`, Enter, `Ctrl+X`), botu yeniden başlat:
```bash
python -m uvicorn server:app --host 0.0.0.0 --port 8000
```
Açılışta `GitHub Pages yayini ACIK ... https://ss4181.github.io/trade1/`
satırını görmelisin. Bot ilk taramada iki branch'i **otomatik oluşturur**:

- `gh-pages`: yalnız değiştiğinde yazılan statik `index.html`
- `trade1-data`: sık güncellenen `data.json`

Bu ayrım, her veri güncellemesinin gereksiz bir Pages build'i başlatmasını
engeller. Senin git ile branch açman gerekmez.

**3) Repo'yu public yap + Pages'i aç** (ücretsiz Pages public repo ister):
- GitHub'da repo → **Settings** → **General** → en altta **Change visibility**
  → **Public** (onayla). *(Kod zaten sır içermiyor; `.env` yüklenmez.)*
- Repo → **Settings** → **Pages** → **Source: Deploy from a branch** →
  Branch: **gh-pages** / **(root)** → **Save**.
- 1-2 dk sonra `https://ss4181.github.io/trade1/` her yerden açılır (mobil
  veriyle de). Telefonda ana ekrana kısayol ekleyebilirsin.

Pano orada ~15 dakikada bir güncellenir (bot her yayında GitHub'a yazar).
Daha sık/seyrek istersen `.env`'e `PUBLISH_INTERVAL_MIN=10` gibi ekle.
Varsayılan branch adlarını değiştirirsen `GITHUB_PAGES_BRANCH` ile
`GITHUB_DATA_BRANCH` farklı kalmalıdır. Watchdog varsayılan olarak
`trade1-data/data.json` okur.

> İptal etmek istersen: `.env`'den `GITHUB_TOKEN`'ı sil → bot artık yayımlamaz;
> istersen GitHub'da token'ı da revoke et ve repo'yu tekrar private yap.

## Türev arşivi (otomatik — gelecek araştırma verisi)

Bot üç bağımsız arşiv ailesi tutar:

1. Her saat evrendeki sembollerin **OI + bazis + fiyat + genel hesap
   long/short + taker buy/sell + funding görüntüsünü**
   `market_archive_YYYY-MM.jsonl` dosyasına yazar. Long/short oranı hesap
   sayısıdır; yatırılan para/pozisyon büyüklüğü değildir.
2. Ayrı bir WebSocket worker'ı tüm USD-M piyasasındaki gerçekleşmiş
   likidasyon snapshot'larını ve bağlantı/kesinti anlarını
   `liquidation_archive_YYYY-MM.jsonl` dosyasına yazar. Bu, Binance'in sembol
   başına 1000 ms'deki son olayı veren snapshot akışıdır; eksiksiz tape değildir.
   Güncel Binance yolu `/market/ws/!forceOrder@arr` olmalıdır. 23 Nisan 2026'da
   kapanan eski `/ws/!forceOrder@arr` yolu heartbeat üretse bile olay vermez.
3. `shadow_market_YYYY-MM.jsonl` ve `shadow_events_YYYY-MM.jsonl`, G1'in tüm
   aktif USD-M evrenindeki ilk-10 yükselen incelemelerini ve DL1'in resmî
   tam-token delist + Binance/Bybit/OKX snapshot'larını tutar. Bunlar işlem
   değildir; tarihsel kapıları geçmemiş ileri araştırma olaylarıdır.
4. Gerçek bir S2 olayı oluştuğunda `shadow_events_YYYY-MM.jsonl` aynı zamanda
   OI-short build ve funding/L-S uyumsuzluğu özelliklerini sessizce kaydeder.
   Bu kanal Telegram bildirimi veya emir üretmez; mevcut S2'yi değiştirmez.

S2 türev ölçümündeki top-trader pozisyon oranı için Binance market-data API
anahtarı gerekir. Binance'te yalnız okuma/market-data yetkili, **trade ve para
çekme yetkileri kapalı** bir anahtar oluştur; sonra tablette `.env` dosyana
yalnız şu değişken adlarını ekle (değeri hiçbir mesaja veya Git'e yazma):

```bash
S2_DERIVATIVES_SHADOW_ENABLED=true
BINANCE_MARKET_DATA_API_KEY=BURAYA_KENDI_DEGERIN
```

Anahtar eklenmezse bot çalışmaya devam eder; global L/S uyumsuzluğu ölçülür,
fakat top-position eksik olduğundan OI-short build kaydı “tam” sayılmaz.

12 Ekim S2 denetimi: [bulgular ve yapılacaklar](research/S2_REVIEW_2026-10-12.md).
S2 kayıtlarını botu başlatmadan, bildirim göndermeden kontrol etmek için:

```bash
python research/audit_s2_forward.py --dir .
```

Bu araç başarı oranı hesaplamaz. Eksik oranı `UNKNOWN` tutar; anahtarın var
olması yerine kaydedilmiş gerçek alanların tazeliğini kontrol eder. Tablet ana
arşivinde yedek manifesti yoksa `source_manifest_verified=false` normaldir;
PC kopyasının bütünlüğünü ayrıca `backup_verify.py` ile doğrula. Yeni kodun
tablete aktarılması ve anahtar eklendikten sonra **tek bot kopyasının yeniden
başlatılması** gerekir; yalnız `.env` dosyasını düzenlemek çalışan süreci
güncellemez.

Yeni sürümü çektikten sonra bağımlılığı ve botu yenile:

```bash
cd ~/trade1
touch .stop-signal-bot
pkill -f "uvicorn server:app" 2>/dev/null || true
pkill -f "python signal_bot.py" 2>/dev/null || true
termux-wake-unlock 2>/dev/null || true
git pull
pip install -r requirements.txt
rm -f .stop-signal-bot
nohup ./termux/boot-signal-bot.sh >/dev/null 2>&1 &
```

Başlangıç logunda `USD-M likidasyon arsivi basladi`, `golge deneyler acik` ve
`S2 turev golgesi acik` görünmelidir. Son satırda `top-position anahtari=hazir`
yazması ilgili okuma anahtarının yüklendiğini doğrular; anahtarın kendisi hiçbir
zaman loglanmaz. Başka bir
terminalden dosya kapsamını istediğin an kontrol edebilirsin:

```bash
cd ~/trade1
python signal_bot.py --archive-status
python signal_bot.py --shadow-status
python signal_bot.py --research-status
ls -lh market_archive_*.jsonl liquidation_archive_*.jsonl shadow_*.jsonl 2>/dev/null
```

Telegram'da `/arastirma` yazınca OI/funding/long-short/basis alanlarının
doluluğunu, saat kapsamasını, likidasyon günlerini ve ilk değerlendirmeye kalan
süreyi; ayrıca S2 türev gölgesinin olay/tam/adaya dönüşen kayıt sayılarını
görürsün. Bot aynı raporu varsayılan olarak her pazartesi 09:00 Türkiye
saatinden sonraki ilk taramada otomatik gönderir. Bu haftalık döngü yalnız veri
sağlığını günceller; strateji eşiklerini otomatik değiştirmez.

Mesajdaki `Kaynak: Termux / tablet` satırı doğru süreci doğrular. `Render /
bulut` görünürse eski bulut servisinin Telegram tokenını kaldır veya servisi
kapat. `ARŞİV BULUNAMADI` uyarısı gelirse `.env` düzeltmesi çalışan sürece henüz
yüklenmemiştir; botu yeniden başlat. Otomatik rapor artık arşiv yokken yanıltıcı
sıfır tablosu göndermez.

Protokol: ilk 90 gün keşif ve veri-kalitesi, ardından aday kuralın ön-kaydı;
`RESEARCH_OOS_START_UTC` bu dondurma anında yazılır ve sonraki 90 gün yalnız
dokunulmamış OOS veri toplanır. 180 günlük döngü tamamlanmadan OI stratejisi
canlı/güvenilir etiketi alamaz.
Birleşik ilk 90 gün, tam OI alanları ile ilk gerçek likidasyon olayının daha geç
olanından başlar; eski heartbeat günleri araştırma yaşı sayılmaz.

Eldeki veriyi keşif amaçlı hemen ölçmek için:

```bash
python research/explore_forward_oi.py --dir .
python research/eval_forward_oi_barriers.py --dir .
python signal_bot.py --archive-status
```

İlk komut stratejiyi değiştirmez; sabit filtre merdiveninin 4 saatlik sonuçlarını
ve +%2/+%3 hedefe 4/12/24 saat içinde dokunma oranlarını gösterir. Hedef hesabı
saatlik snapshot kullandığından mum içinde görülüp saat başına kadar geri verilen
hareketleri yakalayamaz; oranlar muhafazakâr alt sınırdır. İkinci komutta `events`
değeri yeni sürümden sonra artmalıdır. Aradaki yeni 5m komutu, aynı P0–P5/Q1
olaylarında +%2/+%3 hedef ile −%1,5 stop sırasını resmî USD-M mumlarıyla ölçer.
İlk çalıştırma birkaç dakika sürebilir ve yalnız gereken günlük ZIP'leri
`research/data/forward_oi_5m/` altında saklar. Bu dosyalar Git'e gönderilmez.

Bu 5m testini elle tekrar etmene gerek yoktur. Bot yeni sürümle ilk başarılı
sürekli taramada `.forward_oi_report_state.json` sayacını oluşturur; **30 gün
sonra** tam testi ayrı bir süreçte çalıştırıp Telegram sahibine kısa P0–P5/Q1
tablosu yollar. Sonraki tekrarlar yine 30 gün aralıklıdır. Mesajı Claude'a aynen
iletmen yeterlidir. Rapor birikimli arşivi ölçer, canlı stratejileri değiştirmez;
test sürerken normal 5 dakikalık tarama devam eder. Geçici ağ/Telegram hatasında
24 saat sonra tekrar denenir.

Varsayılan ayarlar yeterlidir; `.env` eklemen gerekmez. İstersen kapatmak için:

```bash
FORWARD_OI_30D_REPORT_ENABLED=false
```

Süre ve önbellek ayarlarının tamamı `.env.example` içindedir. Durum ve 5dk
önbellek dosyaları GitHub'a gönderilmez; Telegram mesajı token veya `.env`
değeri içermez.

Yeniden başlatmanın hemen ardından yalnız `connected` satırı bulunabilir; fakat
uzun süre bağlantı kaydı varken sıfır olay `/arastirma` tarafından arıza olarak
işaretlenir. `--archive-status`, kaç olay ve durum kaydı bulunduğunu,
ilk/son olay zamanını gösterir. Web sunucusu kullanılıyorsa `/health` içindeki
`force_order_archive.connected` alanı canlı bağlantıyı doğrular.

Dosyalar `.gitignore` kapsamındadır; GitHub'a ve public panoya yüklenmez.
Bot bunları Termux'ta varsayılan olarak **her 24 saatte bir** Android ortak
depolamasındaki `~/storage/shared/trade1-backup` aktarım klasörüne aynalar.
Syncthing-Fork bu klasörü Windows bilgisayara taşır. İlk kopya
bot başladıktan hemen sonra alınır. Değişmeyen dosyalar atlanır; aktif JSONL
dosyası atomik kopyalandığı için hedefte yarım dosya bırakılmaz. `.env`, token
ve API anahtarları hiçbir zaman kopyalanmaz.

İlk kurulumda Android erişim iznini bir kez ver:

```bash
cd ~/trade1
termux-setup-storage
# Android izin penceresinde dosya/depolama erişimini onayla
python signal_bot.py --backup-now
python signal_bot.py --backup-status
```

Başarılı durumda `last_success_at`, dosya sayıları ve `last_error: null`
görürsün. Bot logunda da `gunluk arsiv yedegi:` satırı oluşur. Bir hata olursa
tarama çalışmaya devam eder, bir saat sonra yeniden denenir ve aynı hata
Telegram'a en fazla günde bir kez bildirilir. Elle yalnız listelemek veya başka
bir USB/PC hedefine kopyalamak istersen hâlâ şunları kullanabilirsin:

```bash
python archive_backup.py --dry-run ~/storage/shared/trade1-backup
python archive_backup.py --include-state /baska/ozel/hedef
```

Varsayılan yedek `signals.log` ile sır içermeyen bot durumlarını da kapsar.
Kapatmak için `.env` içine `ARCHIVE_BACKUP_ENABLED=false` yazabilirsin; süre
ve hedef için `.env.example` içindeki `ARCHIVE_BACKUP_*` ayarlarına bak.

Önemli: `~/storage/shared` tek başına yedek değildir; yalnız bilgisayara aktarım
kuyruğudur. Gerçek yedek, Syncthing'de Windows tarafı `Receive Only` ve tablet
tarafı `Send Only` ayarlanıp iki tarafta `Up to Date` görüldüğünde tamamlanır.
Ayrıntılı eşleştirme ve doğrulama: [`PC_BACKUP.md`](PC_BACKUP.md). Public
repo/Pages'e ham arşiv yükleme.

Arşiv toplamayı kapatmak
için `.env` içine `ARCHIVE_MARKET_DATA=false` veya `ARCHIVE_FORCE_ORDERS=false`
yaz. G1/DL1'i tamamen kapatmak için `SHADOW_EXPERIMENTS_ENABLED=false`; yalnız
Telegram'ı susturup veri toplamayı sürdürmek için `SHADOW_PUSH_ENABLED=false`.
Bu JSONL dosyalarını silme: anlamlı değerlendirme için en az 3–6 ay ve yeterli
bağımsız olay günü gerekecek.

G1 likidasyon-proxy araştırmasının veri hazırlığını elle kontrol etmek için
(13 Ekim denetim kodu tablete aktarıldıktan sonra):

```bash
python research/eval_g1_liquidation_proxy.py --dir . --no-download
```

Varsayılan çalışma yeni ağ isteği yapmaz. 90 gün / 30 likidasyon olay günü /
30 olgun G1 ve girdi bütünlüğü kapıları eksikse, önbellek olsa bile getiri
hesaplanmaz. "Süresi dolmuş" olay sayısı, "getirisi ölçülen" sayıdan ayrıdır.
Eski ticker ve yeni fresh-ask sürümleri aynı başarı tablosuna katılmaz.

Kapılar sağlandığında `--download` ile yalnız dondurulmuş 4 saatlik pencereler
için resmî Binance 5dk USD-M mumları indirilebilir; önbellek
`research/data/g1_liquidation_5m/` altındadır. `--output` yalnız istenirse,
kaynak arşiv klasörünün dışında **yeni** bir özel JSON raporu yazar. PC yedeği
inceleniyorsa manifest/hash uyuşmazlığı giderilmeden sonuç üretilmez; bu
araç manifesti onarmaz ve arşiv dosyalarını değiştirmez.

Bu, canlı G1 giriş fiyatının veya kişisel dolumun testi değildir: koşul
mumundan sonraki saat açılışı referans alınır. `forceOrder` kümeleri
gerçekleşmiş olay proxy'sidir, CoinGlass benzeri modellenmiş heatmap değildir.
[13 Ekim denetimi](research/G1_LIQUIDATION_REVIEW_2026-10-13.md) ve
[ayrı heatmap veri taslağı](research/G1_HEATMAP_CAPTURE_SPEC.md).

## Sınırlar

- Ev interneti/elektrik kesilirse bot da durur (dönünce elle başlat).
- Bu bir uyarı botudur; işlem açmaz. Yatırım tavsiyesi değildir.
# Kararlılık güncellemesini uygulama (10 Eylül 2026)

Önce mevcut botu güvenli durdurun; `.env` ve arşivleri silmeyin:

```bash
cd ~/trade1
touch .stop-signal-bot
pkill -f "python signal_bot.py" 2>/dev/null || true
pkill -f "uvicorn server:app" 2>/dev/null || true
git pull --ff-only origin main
```

`git pull` hatasız tamamlandıysa devam edin; hata varsa sonraki komutları
çalıştırmayın, çıktıyı paylaşın. Arşivleri veya `.env` dosyasını silmeyin.

```bash
pip install -r requirements.txt
python signal_bot.py --backup-now
python signal_bot.py --backup-status
rm -f .stop-signal-bot
nohup ./termux/boot-signal-bot.sh >/dev/null 2>&1 &
```

`git pull` yerel değişiklik nedeniyle durursa reset/checkout yapmayın; önce
değişikliği inceleyin. İlk yeni yedekte `backup_manifest.json` oluşur; Syncthing
üzerinden bilgisayara bunun da gelmesi gerekir. `--backup-status` yalnız
**tabletteki ara kopyayı** onaylar, bilgisayara teslimi onaylamaz.
Yeni özel bildirim kuyruğu da yedek listesine dahildir; dosya sayısı artık 17'de
sabit kalmaz. `.env` ve API anahtarları bu pakete dahil değildir.

Pages CSV yayını istenirse `.env` içine `PUBLISH_QC_ENABLED=true` ekleyip botu
yeniden başlatın. Diğer mevcut GitHub ayarları korunur. S2 top-position için
gereken `BINANCE_MARKET_DATA_API_KEY` değerini yalnız bu yerel dosyaya girin;
Telegram'a göndermeyin. Anahtar eksikliği mevcut S2 araştırma bildirimini kapatmaz.

Yeni pano eski kayıtları “Doğrulanmadı” gösterebilir: bu, sinyalin başarısız
olduğu değil, geçmiş Telegram teslim kanıtının bulunmadığı anlamına gelir.
Eski performans cache'i v3 hesaplamalarıyla kademeli olarak yeniden ölçülür.
QC dışa aktarımı aynı olayı farklı kimliklerle tekrar saymaz; retry sonradan
başarılı olduysa özel bildirim kuyruğundaki teslim durumu bellekte QC satırına
eklenir. `signals.log` değiştirilmez ve gizli alıcı bilgileri yayımlanmaz.

10 Eylül ekleri: eşitleyicinin aynı boyutlu değişikliği atlamaması için değişen
yedek dosyasına yeni tarih verilir. İçerik aynıysa tekrar kopyalanmaz. Telegram
kuyruğunda aynı alıcıya devam eden istek bitmeden ikinci gönderim başlatılmaz;
bozuk kuyruk sessizce silinmez. Strateji/eşik/evren/cooldown değişikliği yoktur.
Bilgisayardaki doğrulama ve geri yükleme provası [PC_BACKUP.md](PC_BACKUP.md)
içinde, tamamlanan/bekleyen adımlar [IMPROVEMENTS.md](IMPROVEMENTS.md) içindedir.

## Araştırma verisini tamamlama (10 Eylül 2026)

PC'de eksik olay verileri hazırlandı; tablette büyük tarihsel indirme veya
ikinci bot çalıştırma. Canlı arşivleme ve günlük PC yedeği devam etmeli.

**1. Termux'ta güncelle.** Kod bloklarını kopyala; başına `~/trade1 $` ekleme.

```bash
cd ~/trade1
git status --short
touch .stop-signal-bot
pkill -f "python signal_bot.py" 2>/dev/null || true
pkill -f "uvicorn server:app" 2>/dev/null || true
git pull --ff-only origin main
```

`git pull` hata verirse ilerleme; çıktıyı gönder. Yerel değişiklikleri silme,
`reset --hard` kullanma. Hatasız güncellenince:

```bash
pip install -r requirements.txt
git --no-pager log -1 --oneline
```

**2. S2 araştırmasının veri anahtarını kontrol et.** `nano .env` aç. Yalnız
`BINANCE_MARKET_DATA_API_KEY` satırını bul; yoksa ekle. Değer, kendi Binance
hesabındaki okuma/veri erişimi için kullanılan API anahtarıdır. Değeri sadece
tablette yaz; sohbete, Telegram'a, ekran görüntüsüne veya Git'e koyma. Bot bu
uç nokta için API secret istemez. İşlem ve para çekme yetkilerini **açma**.
Anahtar edinme/izin adımlarını kendin tamamlamalısın; buradaki tarihsel
indirmeler anahtar olmadan yapılmıştır. Anahtar erişim sağlamazsa bildirimdeki
yalnız hata türünü paylaş; daha geniş hesap yetkileri verme.

Nano'da kaydet: **Ctrl+O → Enter → Ctrl+X**. Satır zaten doğruysa ikinci kez
ekleme. Bu ayar yeni S2 olayındaki büyük yatırımcı pozisyon oranını toplamak
içindir; kâr garantisi veya canlı strateji filtresi değildir.

**3. Yedek al ve tek botu başlat.**

```bash
python signal_bot.py --backup-now
python signal_bot.py --backup-status
rm -f .stop-signal-bot
nohup ./termux/boot-signal-bot.sh >/dev/null 2>&1 &
```

**4. Çalıştığını kontrol et.**

```bash
pgrep -af "uvicorn server:app|python signal_bot.py"
python signal_bot.py --research-status
python signal_bot.py --archive-status
```

Beklenen: tek ana bot/servis; arşivde son kayıtlar güncel ve sayılar zamanla
artıyor. `DISCOVERY_COLLECTING` normaldir. S2 “OI tam” sayısı yeni uygun olay
gelmeden artmayabilir; geçmişte PC'de tamamlanan üç kayıt bu sayıya eklenmez.

**5. PC'ye ulaştığını doğrula.** İki cihazda Syncthing açıkken çalışan yedek
klasörünün **Güncel** olmasını bekle. Eski/duraklatılmış klasörü açma. Tabletin
`last_success_at` değeri yalnız tabletteki ara kopyayı gösterir. Windows'ta
proje klasöründen aşağıdaki kontrol `ok: true` dönmeli:

```powershell
.\.venv\Scripts\python.exe -B backup_verify.py 'C:\Users\serha\Documents\Trade1-Backup'
```

Son commit satırını, `--backup-status` ve `--research-status` çıktılarını
paylaşabilirsin; `.env` içeriğini paylaşma. Günlük aktarım PC kapalıyken
tamamlanamaz; iki cihaz yeniden çevrimiçi olunca eşitlenir.

## Haftalık / 30 günlük rapor ve pano teslim kontrolü

13 Ekim değişiklikleri tablete geldiğinde haftalık rapor ayrı worker'da
hazırlanır. Telegram API hata verirse 1 saat sonra, aylık analiz hata verirse
24 saat sonra yeniden denenir. Bozuk state dosyasını silmeyin: tekrar bildirim
veya takvim sıfırlaması oluşmaması için hata incelenmelidir. Pano kaynak ve
son gönderim/tekrar tarihini gösterir; eski yayında durum yoksa “arşiv boş” denmez.

**Önemli:** Aşağıdaki güncelleme ancak bu değişiklikler GitHub `main` dalına
aktarıldıktan sonra onları indirir. `Already up to date` yeni kodun yayımlandığını
kanıtlamaz; `--help` içinde `--research-report-status` görünmeli.

```bash
cd ~/trade1
touch .stop-signal-bot
pkill -f "python signal_bot.py" 2>/dev/null || true
pkill -f "uvicorn server:app" 2>/dev/null || true
git pull --ff-only origin main
python signal_bot.py --help
python signal_bot.py --research-report-status
python signal_bot.py --test-research-report weekly
rm -f .stop-signal-bot
nohup ./termux/boot-signal-bot.sh >/dev/null 2>&1 &
```

Güncelleme/test hata verirse çıktıyı kontrol etmeden ilerlemeyin. Yeni komut
sahibine **TEST** raporu gönderir, haftalık/aylık takvimi değiştirmez ve ikinci
komut dinleyici başlatmaz. Telegram'da `Kaynak: TABLET-ANA` (veya seçilen güvenli
etiket), sıfırdan büyük arşiv sayısı ve güncel son kayıt zamanı görülmeli.
İsteğe bağlı `python signal_bot.py --test-research-report monthly` tam 5dk
hedef/stop analizini yeniden çalıştırır; veri indirmesi ve uzun süre gerekebilir.

Durumda `archive_files_present=false` veya beklenmedik kaynak varsa `.env`
dosyasındaki **ARCHIVE_DIR** ve **RESEARCH_REPORT_SOURCE** ayarlarını yerelde
kontrol edin; sırları paylaşmayın. Doğru arşiv tablet proje dizinindeyse onu
kullanın. Ayar değişince yukarıdaki durdur/başlat adımını tekrar yapın.
Eski Render/GitHub Actions bot kopyasını da kapatın veya orada
`RESEARCH_WEEKLY_SUMMARY_ENABLED=false` ve `FORWARD_OI_30D_REPORT_ENABLED=false`
yapın; yeni sürümün güvenli varsayılanı eski çalışan süreci değiştirmez.

Son kontrol:

```bash
pgrep -af "uvicorn server:app|python signal_bot.py"
grep -E "haftalik arastirma|30 gunluk|tarama bitti|hata:|uyari:" bot.out.log | tail -15
python signal_bot.py --research-report-status
```

Tek ana bot çalışmalı. GitHub Pages'ın yeni yayınını bekleyin ve gerekirse
sayfayı yenileyin; “Araştırma raporları” ve “G1 giriş ve ölçüm ayrımı” görünmeli.
TEST mesajının telefonunuzda görülmesi ve ilk zamanlanmış verili gönderim,
tablet uçtan uca doğrulamasının son iki adımıdır. PC'deki çevrimdışı testler bu
iki adımın yerine geçmez. Arşiv yedeğinin PC'ye bütünlüklü ulaşması ayrı kontroldür.

## Yeni G1 fiyat/1dk ölçüm sürümü

Kod repoya aktarılıp tablet güncellendiğinde yeni G1 kartında "Teyit sonrası
alış kotasyonu (ask)" ve spread/yaş görünür. Eski sinyaller değiştirilmez;
G1'in saatlik tetik koşulları, 5dk bot taraması ve cooldown aynı kalır. Best ask
gerçek giriş emri/dolumu değildir. Taze kotasyon yoksa olay yine bildirilir,
ama yeni hedef başarı oranına katılmaz. Ek `.env` anahtarı gerekmez.

Yeni kayıtlarda kişisel hedefler ilk tam 1dk mumdan izlenir. İlk kısmi dakika
bilinmiyor; alarm, sonraki bot taraması sırasında gelebilir. Eski G1 5m
karnesi ayrı gösterilir. G2'nin planlanan giriş/erken bildirim davranışı bu
değişiklikle değiştirilmez.

Araştırma girişlerini görmek için (bot çalışırken salt okunur):

```bash
cd ~/trade1
python research/review_g1_entry_shadow.py
```

İlk yeni taze G1 tesliminden önce boş rapor normaldir. 5/15dk alternatifleri
TP3/SL2 ile yalnız ölçülür; Telegram sinyallerini filtrelemez ve emir açmaz.
90 ileri gün / 30 olgun olay / 28 ayrı olay günü minimum veri kapısıdır;
kapının dolması kendiliğinden canlı filtreyi açmaz.
5 yıllık büyük backtest PC'de yapılır; tablette pandas/Arrow kurulması gerekmez.

### G1 v3 sürümünü tablete alma

Önce [G1_RELEASE.md](G1_RELEASE.md) içindeki sıralı güncelleme komutlarını
uygulayın. `git pull --ff-only origin main` başarısız olursa botu yeniden
başlatmadan hatayı çözün; `.env`, log veya arşivleri silmeyin. Yeni `.env`
değeri/API anahtarı ve ağır araştırma bağımlılığı gerekmiyor.

`python -c "import g1_entry; print(g1_entry.CONFIG_VERSION); print(g1_entry.MEASUREMENT)"`
çıktısında `G1-prereg-2026-10-03-v3-fresh-ask` ve
`signal-reference-touch-1m-v2` görünmeli. Bu yalnız diskteki kodu doğrular;
tek botu yeniden başlatıp panonun güncel `status.g1_entry_config_version`
alanını kontrol etmek çalışan/yayımlayan süreci de doğrular. İlk yeni G1
gelene kadar eski olayların v2 görünmesi normaldir.

## S1/S3/G2 ileri gölge takibini başlatma

Bu paket GitHub main'e aktarıldıktan sonra, komutları sırayla uygulayın.
Güncelleme yalnız dosyayı değiştirir; çalışan botu yeniden başlatmak gerekir.

```bash
cd ~/trade1
touch .stop-signal-bot
pkill -f 'uvicorn server:app' 2>/dev/null || true
pkill -f 'python signal_bot.py' 2>/dev/null || true
pgrep -af 'boot-signal-bot.sh|uvicorn.*server:app|python.*signal_bot'
```

Son komutta bot/wrapper hâlâ görünüyorsa sonlanmasını bekleyin; ikinci kopya
başlatmayın. Ardından:

```bash
git pull --ff-only origin main
python -c "import execution_shadow; print(execution_shadow.VERSION)"
```

Pull başarılıysa ve `execution-shadow-v1` görünüyorsa:

```bash
rm -f .stop-signal-bot
nohup sh ./termux/boot-signal-bot.sh >/dev/null 2>&1 &
```

20–30 saniye sonra:

```bash
grep -E 'giris-cikis golge takibi|signal_bot basladi|tarama bitti' bot.out.log | tail -8
python research/review_execution_shadow.py --format text
```

Başlangıçta `giris-cikis golge takibi: execution-shadow-v1` beklenir. `.env`
içinde `EXECUTION_SHADOW_ENABLED=false` varsa bu özellik kapalıdır; toplamak
için `true` yapıp tek botu yeniden başlatın. Yeni anahtar veya paket gerekmez.

İlk uygun **S1/extended59, S3/core30 veya G2/fixed87** teslimine kadar olay
sayısı sıfır olabilir. S1+S4, S5/S6 ve G1 bu ayrı çalışmaya dahil değildir.
Eski mesajlardan geriye dönük veri üretilmez. Rapor "state bulunamadı" diyorsa
gölge takip henüz başlamamış veya farklı klasörde çalışıyor olabilir. Bozuk
state uyarısında dosyayı silmeyin; mevcut veri korunarak hata incelenmelidir.

Mumlar ayrı 5dk worker'ında ölçülür. Anlık fiyat takibi/borsa emri değildir;
kısmi ilk mum kullanılmaz. Funding hariç G2 ölçümü tam net kâr gibi okunmamalı.
State ve `execution_shadow_bars_YYYY-MM.jsonl` günlük yedekle PC'ye taşınabilir.
PC'de aynı rapora `--state` ile yedek dosyasını göstermek yeterlidir.

## G1 hizalama gölgesi ve koşul-kaybı uyarıları

15 Ekim toplulaştırması: aynı kontroldeki zayıflamalar tek mesajda, ortak
nedenler ve etkilenen sinyaller halinde gelir. Genel piyasa yönü ve takip sonu
da aynı özete katılır. Çok uzun özetler yalnız Telegram sınırı nedeniyle
numaralı parçalara ayrılır. Eski gönderilmemiş uyarılar da birleştirilir;
teslim edilmiş uyarılar tekrarlanmaz. Yeni env ayarı gerektirmez. Yerel kod
değişikliği tableti güncellemez: ilgili sürüm GitHub'a yayımlandıktan sonra
aşağıdaki durdur/güncelle/**yeniden başlat** adımlarını uygulamalısın.

Bu bölüm ancak ilgili kod **GitHub main'e yayımlandıktan sonra** geçerlidir;
yerel PC değişikliği otomatik olarak tablete geçmez. Önce çalışan tek botu
kontrollü durdur, sonra fast-forward güncellemeyi al:

```bash
cd ~/trade1
touch .stop-signal-bot
pkill -f "python signal_bot.py" 2>/dev/null || true
git pull --ff-only origin main
python -c "import g1_alignment_shadow as s; print(s.VERSION)"
```

`g1-alignment-forward-v1` görünmüyorsa yeniden başlatıp özellik varmış gibi
devam etme; sürüm yayımlanmamış olabilir. Var olan `.env` dosyasını silme veya
örnek dosyayla ezme. İlgili satırlar şunlar (secret değerlerini paylaşma):

```dotenv
G1_ALIGNMENT_SHADOW_ENABLED=true
SIGNAL_WATCH_ENABLED=true
```

Doğrulandıktan sonra **başlatma adımını atlama**:

```bash
rm -f .stop-signal-bot
nohup sh ./termux/boot-signal-bot.sh >/dev/null 2>&1 &
```

20–30 saniye sonra:

```bash
pgrep -af "python signal_bot.py"
grep -E 'G1 hizalama golgesi|signal_bot basladi|tarama bitti' bot.out.log | tail -8
python research/review_g1_alignment.py
```

Araştırma ilk aktivasyondan sonraki tam saat +1dk'yı bekler; yeni olay yoksa
rapor başlangıçta sıfır olabilir. H+10dk'ya kadar yayınlanmayan metrik UNKNOWN
kalır. Özgün G1 bildirimi/eşikleri aynı, bu kolda ekstra sinyal/emir yoktur.
Eski ve hizalı kolun 5/15dk giriş sonuçları yalnız ayrı raporda görünür.
State/JSONL dosyaları günlük yedeğe dahildir; özel pozisyon dosyası dahil
değildir. Bozuk state'i silerek yeniden başlatmak araştırma başlangıcını
değiştirir; önce hata incelenmelidir.

28 Ekim 2026 güncellemesiyle eski rutin rejim/koşul/takip-sonu mesajları
susturulmuştur. Otomatik başlık artık **“Kritik risk — toplu uyarı”**:
BTC+ETH 1h ve 15m ters yön teyidi **ve** coinin kendi piyasasında iki kapalı
15m mumla ATR tamponunu aşan referans kırılması birlikte gerekir. `/status`
çıktısında `critical-reversal-v1` görünmelidir. Yeni paket/env anahtarı gerekmez;
kod GitHub'a aktarıldıktan sonra güncelleme ve yeniden başlatma gerekir.
**Bu gerçek pozisyon kapatma emri değildir.** G1'in 4h ufku bittikten
sonra açık tuttuğun işlem takip edilmiyor; borsadaki stop-loss yerine bu
mesajları beklememelisin. 15dk teyit ve Telegram teslimi gecikebilir.
Uyarı gelmemesi güvenlik veya bekleme onayı değildir. Sinyal girişleri,
hedef alarmları ve araştırma kuralları bu bildirim filtresiyle değişmez.

Sadece elle girilmiş pozisyon aritmetiği için `.manual_positions.json` dosyasını
kendin oluşturup `python position_risk.py --file .manual_positions.json`
çalıştırabilirsin. [Alanlar ve sentetik örnek README'de](README.md#özel-pozisyon-için-yerel-risk-hesabı).
Bu yerel hesap canlı fiyat çekmez, kâr olasılığı veya kapat/bekle kararı üretmez;
dosyayı GitHub/Pages'e yükleme. Borsa ve gerçek dolum bilgileri doğrulanmadan
kişisel açık işlem takibi veya otomatik emir başlatılmış değildir.
