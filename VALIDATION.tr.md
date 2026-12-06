# 1.1.0 doğrulaması

[English](VALIDATION.md) · [Türkçe](VALIDATION.tr.md)

1.3.0 ayrıca İngilizce/Türkçe dil geçişleri ve paylaşılan çeviri tablosu için otomatik kontroller içerir.

5 Aralık 2026, Apple Silicon / macOS üzerinde:

- 13 Python testi geçti; gerçek ağ ayarlarına dokunmayan bir alt süreçte arka plan oturumu ve IPC durdurma da doğrulandı.
- Swift durum makinesi testleri geçti: izin bekleme, çift başlatmayı engelleme, bağlanma, durdurma, iptal/hata, eski oturum, kopan kalp atışı.
- Yerel uygulama imzası ve Info.plist doğrulandı.
- 1.0 sürümündeki `0700` durum klasörü macOS izin penceresiyle `0755` olarak düzeltildi. DNS yedeği/günlük izinleri özel kaldı.
- Eski aktif oturum yeni arayüzde **Bağlantı açık** göründü; Başlat pasif ve Durdur aktifti.
- Eski oturum uygulamadan kapatıldı; arayüz **Bağlantı kapalı** durumuna geçti.
- Yeni oturum Terminal penceresi açmadan arka planda TUN modunda başlatıldı.
- Yeni oturum Durdur ile ikinci yönetici parolası istemeden kapatıldı; önceki ağ ayarlarının geri yüklendiği bildirildi.
- Erişim testi uygulama içinde sonuç penceresi açtı.

| Adres | HTTP yanıtı |
| --- | --- |
| example.com | 200 |
| discord.com | 200 |
| gateway.discord.gg | 404 |
| cdn.discordapp.com | 403 |
| www.roblox.com | 200 |
| auth.roblox.com | 404 |
| assetdelivery.roblox.com | 404 |

403/404 yanıtları TLS/HTTP sunucusuna erişildiğini gösterir; oturum açma, Discord sesli sohbeti ve Roblox oyununa katılımın çalıştığını kanıtlamaz.
