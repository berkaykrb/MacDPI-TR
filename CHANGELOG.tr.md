# Değişiklikler

[English](CHANGELOG.md) · [Türkçe](CHANGELOG.tr.md)

## 1.4.0

- İngilizce/Türkçe, tercihi kaydedilen otomatik yeniden bağlanma checkbox'ı eklendi; varsayılan kapalıdır.
- Motor kapanması, ağ değişimi ve art arda DNS erişim hatalarında arka planda yeni yetkilendirme istemeden yeniden bağlanma eklendi.
- Artan bekleme süreleri, deneme/geri sayım durumu ve bağlantı açıkken ayarı değiştirme desteği eklendi.
- Manuel Durdur, beklerken ayarı kapatma ve geri yükleme/yapılandırma hataları istenmeyen yeniden bağlantı oluşturmaz.

## 1.3.0

- İngilizce varsayılan arayüz dili oldu; tercihi kaydedilen Türkçe dil seçeneği eklendi.
- Durumlar, düğmeler, yetkilendirme/onarım mesajları ve erişim testi iki dile uyarlandı.
- README, sürüm notları, doğrulama notları ve uyumluluk issue formları İngilizce ve Türkçe sunuluyor.

## 1.2.0

- Yeni macOS uygulama ikonu eklendi; Finder ve Dock için standart ICNS boyutları derleme sırasında üretiliyor.
- Sağlayıcıya özel profil adları kaldırıldı; arayüz Türkiye geneline uygun adlandırıldı.
- README'ye doğrulanmış ve henüz denenmemiş sağlayıcıları ayıran uyumluluk tablosu eklendi.
- Başarılı durum mesajları uyarı rengi yerine nötr renkte gösteriliyor.

## 1.1.0

- Root izin maskesinin durum klasörünü `0700` oluşturup arayüzden gizlemesi düzeltildi; önceki klasör için geçiş eklendi.
- Terminal penceresi yerine macOS yönetici izin penceresi ve ayrılmış arka plan süreci kullanılıyor.
- Başlatma/durdurma sırasındaki düğme durumları, iptal, hata ve kalp atışı kontrolü eklendi.
- Durdurma ve günlük okuma için kullanıcı UID'si doğrulanan yerel soket eklendi.
- Erişim testi ve günlükler uygulama penceresinde gösteriliyor.
- Kaynak, sabitlenmiş motor bilgisi, derleme betikleri, lisanslar ve testler depo düzenine taşındı.
