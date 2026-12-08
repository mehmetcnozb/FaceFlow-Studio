# FaceFlow Studio

Referans yüz fotoğrafıyla yerel veya Google Drive klasörlerindeki fotoğraf ve videoları ayıklayan, karanlık temalı Python masaüstü uygulaması.

## Özellikler

- Yalnızca fotoğraf, yalnızca video veya her iki türde arama.
- Hızlı, Dengeli ve Hassas profilleri; ayarlanabilir kare örnekleme.
- Videoda toplam veya kesintisiz minimum görünme süresi.
- Olası eşleşmelerde daha sık analiz yapan akıllı video taraması.
- Değişmeyen yerel dosyalarda önceki analiz sonuçlarının kullanılması.
- Otomatik CUDA/DirectML/CPU seçimi ve otomatik modda CPU'ya dönüş.
- Yerel, Google Drive veya her iki hedefe kayıt; parçalı aktarım.
- Arka plan işçisi, güvenli durdurma, ilerleme ve performans paneli.
- Aynı adlı çıktıları numaralandırma ve mevcut dosyaları koruma.

## Windows'ta çalıştırma

1. Python 3.12 (64 bit) kurun ve projeyi indirin.
2. `KUR.bat` dosyasını çalıştırın. NVIDIA algılanırsa GPU bağımlılıkları indirilir; bu indirme büyük olabilir.
3. `BASLAT.bat` dosyasını açın.

Yalnızca CPU kurmak için proje kökünde:

```powershell
powershell -ExecutionPolicy Bypass -File .\kurulum.ps1 -Hardware CPU
```

Manuel kurulum ve kullanım ayrıntıları: [uygulama belgesi](photo_sorter_app/README.md).

Google Drive için kendi masaüstü OAuth istemcinizin `credentials.json` dosyasını `photo_sorter_app` klasörüne ekleyin ve uygulamadan yetkilendirin. Kimlik bilgileri, tokenlar ve kişisel medya bu depoya dahil değildir.

## Doğrulama ve sınırlar

22 otomatik test geçti; arayüz açılışı, yeni seçimler ve gerçek referans fotoğrafla CPU üzerinde Dengeli/Hızlı profilleri kontrol edildi. GPU kurulum indirmesi tamamlanamadığı için gerçek CUDA analizi doğrulanmadı. Gerçek Drive hesabıyla uçtan uca aktarım da doğrulanmadı.

Akıllı tarama kısa görünümleri, Hızlı profil küçük/uzaktaki yüzleri kaçırabilir. Video görünme süresi örneklemeye dayalı tahmindir. Ayrıntılı kontrol için akıllı taramayı kapatıp daha yüksek FPS kullanın.

```powershell
.venv\Scripts\python.exe -m unittest discover -s photo_sorter_app -p "test_file_safety.py"
.venv\Scripts\python.exe -m unittest discover -s photo_sorter_app -p "test_pipeline.py"
.venv\Scripts\python.exe -m unittest discover -s photo_sorter_app -p "test_speed.py"
```

Kaynak kodun lisansı [LICENSE](LICENSE) dosyasındadır. Kullanılan yüz modellerinin kullanım koşulları ayrıca geçerlidir.
