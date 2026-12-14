<p align="center"><img src="assets/AppIcon.png" width="128" alt="MacDPI TR uygulama ikonu"></p>

# MacDPI TR

[English](README.md) · [Türkçe](README.tr.md)

**[Son sürümü indir](https://github.com/berkaykrb/MacDPI-TR/releases/latest)** · Apple Silicon · macOS 13+

Arayüz varsayılan olarak İngilizce açılır. Sağ üstteki dil menüsünden **Türkçe** seçebilirsin; tercihin kaydedilir. Start = Başlat, Stop = Durdur, Sync status = Durumu eşitle, Restore network settings = Ağ ayarlarını onar.

macOS için Türkçe, yerel bir SpoofDPI arayüzü. Türkiye'de Discord ve Roblox gibi hizmetlere DPI tabanlı erişim engellerini aşmayı denemek için üç profil içerir. Windows GoodbyeDPI'nin bir portu değildir.

## Otomatik yeniden bağlanma

**Bağlantı koptuğunda otomatik yeniden bağlan** kutusunu işaretlediğinde kurulmuş bir bağlantı; motorun kapanması, fiziksel ağ/IP değişimi veya art arda üç DNS erişim kontrolünün başarısız olması sonrasında yeniden denenir. Ayar varsayılan olarak kapalıdır ve tercihin kaydedilir. Güncel bir bağlantıda değiştirdiğinde yeni yönetici izni istemeden hemen uygulanır; eski sürümle açılmış oturumda bir sonraki Başlat işleminde devreye girer.

Arka plan süreci her denemeden önce önceki ayarları geri yükler ve aynı profille tekrar bağlanır. Beklemeler 2, 4, 8, 16 ve en fazla 30 saniye olur. Arayüz **Yeniden bağlanıyor…**, deneme sayısı ve geri sayımı gösterir; **Durdur** kullanılabilir. Bağlantı en az bir dakika sağlıklı kaldığında bekleme süresi sıfırlanır.

**Durdur her zaman yeniden denemeyi iptal eder.** Bekleme sırasında kutunun işaretini kaldırmak da denemeyi iptal eder. Başarısız ilk kurulum, yapılandırma hatası veya tamamlanmamış geri yükleme otomatik tekrarlanmaz. İlk Başlat işleminde normal macOS izni gerekir. Pencereyi kapatırken **Arka planda sürdür** seçersen özellik çalışmaya devam eder; yeniden başlatma veya arka plan sürecinin zorla sonlandırılması sonrasında elle Başlat gerekir.

Özellik açıkken `example.com` sorguları yerel şifreli DNS yolu üzerinden kontrol edilir. Tek bir başarısız kontrol veya bir sitenin engelli olması tek başına yeniden bağlanmayı tetiklemez.

## Sağlayıcı uyumluluğu

Uygulama sağlayıcı adı kontrol etmez; TLS parçalama, UDP/QUIC teknikleri ve şifreli DNS kullanır. Aynı yöntemlerle engelleme yapan farklı ağlarda da çalışabilir. Sonuç, sağlayıcının bölgesel altyapısına ve engelleme yöntemine bağlıdır.

| Ağ | Doğrulama durumu |
| --- | --- |
| Turkcell Superonline | Önerilen profille canlı TUN başlat/durdur ve Discord/Roblox HTTPS erişimi doğrulandı |
| Türk Telekom / TTNET | Henüz test edilmedi |
| TurkNet | Henüz test edilmedi |
| Vodafone Net | Henüz test edilmedi |
| Türksat Kablonet | Henüz test edilmedi |
| Diğer sabit veya mobil ağlar | Henüz test edilmedi |

Bu tablo tüm abonelerde çalışacağı anlamına gelmez. Farklı ağlarda deneyenler sağlayıcı, bağlantı türü, macOS sürümü ve denenen profili içeren bir issue açabilir. IP adresi, parola veya ham günlük paylaşmak gerekmez. Sesli sohbet ve oyun oturumları HTTPS testinden ayrı değerlendirilmelidir.

## Kullanım

1. `MacDPI TR.app` uygulamasını aç.
2. Varsayılan **Önerilen** profille **Başlat** düğmesine bas ve macOS'un yönetici izin penceresini tamamla.
3. **Bağlantı açık** durumunu bekle; Discord/Roblox'u yeniden aç.
4. Bitirince **Durdur** düğmesini kullan. Önceki DNS ayarların ve motorun ağ değişiklikleri geri yüklenir.

Terminal penceresi açılmaz. Bağlantı uygulamadan bağımsız bir arka plan sürecinde çalışır. Uygulamayı kapatırken bağlantıyı durdurabilir veya arka planda sürdürmeyi seçebilirsin. Yeniden açıldığında mevcut oturum algılanır.

1.0 sürümünden geçerken **Durumu eşitle** düğmesi görünürse bir kez kullan. Bu işlem durum klasörünün okuma iznini düzeltir; mevcut bağlantıyı kapatmaz. Önceki sürümün Terminal oturumu durdurulana kadar Terminal açık kalmalıdır. Sonraki başlatmalar Terminal kullanmaz.

## Profiller

| Profil | TLS parçalama | Birincil DoH | Yedek DoH |
| --- | --- | --- | --- |
| Önerilen | 1 bayt | Google | Cloudflare |
| Dengeli | 8 bayt | Cloudflare | Google |
| Alternatif SNI | SNI | Google | Cloudflare |

TUN modunda UDP ve QUIC için dört sahte ön paket kullanılır. Bu ayarların tüm sağlayıcılarda veya tüm sunucularda çalışacağı garanti edilmez. 1.1.0 canlı testinde uygulamadan arka planda TUN bağlantısı başlatıldı, durduruldu ve DNS ayarları geri yüklendi. Önerilen profille Discord, Gateway, CDN, Roblox web, Auth ve Asset Delivery adreslerinden TLS/HTTP yanıtları alındı. Sesli sohbet ve oyun oturumları ayrıca denenmelidir.

## Gereksinimler ve kapsam

- Apple Silicon, macOS 13+, `/usr/bin/python3`, yönetici hesabı.
- SpoofDPI **1.7.0** resmî Apple Silicon motoru; sürüm ve SHA-256 değerleri `vendor/engine.json` içinde sabitlenmiştir.
- VPN değildir; IP adresini gizlemez. TUN modu SpoofDPI'de deneyseldir.
- DNS köprüsü yalnızca `127.0.0.1:53` üzerinde UDP/TCP dinler; sorguları Google/Cloudflare'a HTTPS ile iletir.
- TLS sertifikası yüklemez, TLS içeriğini çözmez; DHCP, statik IP ve güvenlik duvarı ayarlarını değiştirmez.
- Başka bir VPN/TUN açıkken başlatma. Wi-Fi/Ethernet değiştirirken önce durdur.

## Derleme

Xcode Command Line Tools ve Python 3 gerektirir. Homebrew/pip paketi gerekmez.

```sh
python3 scripts/fetch_engine.py
python3 scripts/test.py
python3 scripts/build.py
```

Çıktı: `dist/MacDPI TR.app`. İndirme yalnızca resmî GitHub sürümünden yapılır; hem arşiv hem motor dosyası SHA-256 ile doğrulanır. Derleme yerel ad hoc imza kullanır. Developer ID ile imzalama ve Apple notarization bu depoda yapılandırılmamıştır.

## Bağlantı durumu ve yetki modeli

Arayüz `status.json` dosyasını doğrudan okur. Başlatma izni beklenirken ve bağlantı kurulurken Başlat devre dışıdır. Bağlıyken Durdur açıktır; durdurma tamamlanmadan yeni oturum açılamaz. Kalp atışı kesilirse arayüz bağlı göstermeyi bırakıp onarım ister.

Başlatma macOS yönetici yetkisiyle kısa bir başlatıcı çalıştırır. Başlatıcı, standart giriş ve çıkışı Terminal'den ayrılmış bir oturum süreci açar ve döner. Oturum kilidi alt sürece aktarılır; aynı anda iki bağlantı kurulamaz. Durdurma ve bağlıyken günlük okuma, root tarafından oluşturulan Unix soketinden yapılır. Sunucu istemcinin UID'sini çekirdekten `getpeereid` ile doğrular; yalnızca oturumu açan kullanıcı veya root kabul edilir. Ağ bağlantı noktası üzerinden yönetim sunucusu açılmaz; keyfi komut çalıştırma arayüzü yoktur. Yönetici parolası tutulmaz.

`/var/db/macdpi-tr` klasörü root'a aittir ve `0755` izinlidir. Genel durum dosyası `0644`, DNS yedeği ve günlükler `0600` izinlidir. Böylece arayüz durumu okuyabilir, özel yedek/günlükler diğer kullanıcılara açılmaz. Oturum açılışında otomatik çalışan LaunchDaemon/LaunchAgent kurulmaz.

Bu ilk açık kaynak sürümü root altında çalışan Python denetleyicisini uygulama paketinden başlatır. Dağıtım paketine güvenmek gerekir; imzalı/noterlenmiş dağıtım ve ayrıca imzalanan bir privileged helper gelecekteki dağıtım iyileştirmeleridir.

## Onarım ve günlükler

Zorla kapatma, elektrik kesintisi veya eski oturumdan kalan ayarlar için **Ağ ayarlarını onar** düğmesini kullan. DNS yedeği yeniden başlatmada da korunur. Başka bir uygulamanın sonradan değiştirdiği DNS ayarları üzerine yazılmaz. **Günlükler** ve **Erişimi test et** sonuçları uygulamanın içinde açılır. Günlükler ziyaret edilen alan adlarını içerebilir; paylaşmadan önce gözden geçir.

## Testler

Testler gerçek DNS/rota ayarlarını değiştirmez ve yönetici parolası istemez. DNS UDP/TCP aktarımı, DoH yedeği, DNS geri yükleme, izin maskesi altında durum dosyası erişimi, eski oturum geçişi, kalp atışı, UID denetimi ve başlatıcı kapandıktan sonra arka plan oturumunun sürmesi/durdurulması doğrulanır. Swift testleri izin bekleme, bağlantı, hata ve durdurma sırasında düğme durumlarını kontrol eder.

## Lisans ve kaynak

Arayüz/denetleyici MIT; [SpoofDPI](https://github.com/xvzc/spoofdpi) Apache-2.0 lisanslıdır. Motor lisansı `vendor/SPOOFDPI-LICENSE.txt` dosyasındadır. İkili motor ve derleme çıktıları Git'e eklenmez.
