# FaceFlow Studio — Fotoğraf ve video ayıklama

## Hız ve medya seçimi

- **Aranacak dosya türü:** Fotoğraf + Video, Yalnızca Fotoğraf veya Yalnızca Video. Yerel ve Drive kaynaklarında filtre analiz/indirme öncesinde uygulanır.
- **Dengeli:** buffalo_l, 640 piksel algılama, varsayılan 3 FPS. **Hızlı:** buffalo_sc, 320 piksel, 1 FPS. **Hassas:** buffalo_l, 640 piksel, 5 FPS. FPS ayrıca değiştirilebilir. Hızlı modda küçük/uzak yüzlerde doğruluk düşebilir; her modelde örneklerinize göre benzerlik eşiğini değerlendirin.
- **Akıllı video taraması:** Eşleşme yokken en fazla saniyede bir kare inceler; eşleşme görülünce seçili FPS'e döner ve son eşleşmeden sonra en az iki saniye bu yoğunlukta kalır. Seyrek kareler arasındaki uzun boşluk görünme süresine eklenmez. Kısa görünümler kaçabilir; kapsamlı inceleme için kapatın. Bu özellik video çözümleme maliyetini kaldırmaz, yüz analizi çağrılarını azaltır.
- **Tarama geçmişi:** Yerel dosyalardaki başarılı analizler kullanıcı dizinindeki `%LOCALAPPDATA%/FaceFlowStudio/analysis.sqlite3` dosyasında tutulur. Dosya yolu/boyutu/değişiklik zamanı, referansın SHA256 değeri ve analiz ayarları değişirse yeniden analiz yapılır. Video içeriğinin tamamı hash edilmez; zaman bilgileri korunarak değiştirilmiş dosyalarda geçmiş seçeneğini kapatıp yeniden tarayın. Görsel veya yüz vektörü saklanmaz. En fazla 20.000 sonuç tutulur. Drive kaynaklarında geçmiş kullanılmaz.
- Geçmiş kullanıldığında analiz atlanır, eşleşen dosya seçili hedefe yeniden kaydedilir. Böylece yeni çıktı klasörü de doldurulur. Kaydetme/yükleme hatası sonraki çalıştırmada yeniden denenir; yarım kalan veya hatalı analiz önbelleğe alınmaz.
- Performans paneli incelenen kare/fotoğraf sayısını, ortalama yüz analizi süresini, geçmişten gelen sonuç sayısını ve tamamlanan aşamaların indirme/analiz/yükleme/kopyalama sürelerini gösterir. Analiz süresi ilk model hazırlığını da içerir. Donanım rozeti sağlayıcıyı gösterir, kullanım yüzdesi değildir.
- NVIDIA kurulumunda CPU paketini kaldırıp `requirements-cuda.txt` kurun. CUDA bağımlılıkları Python paketleriyle yüklenir ve uygulama DLL'leri önceden yükler. CPU/GPU/DirectML paketlerini aynı ortamda tutmayın.

Gerçek Drive hesabıyla uçtan uca aktarım doğrulaması yapılmamıştır. GPU kurulumu indirilemediği için gerçek GPU analizi doğrulanmamıştır. CPU üzerinde Dengeli ve Hızlı profil gerçek referans fotoğrafla kontrol edilmiştir.

Referans fotoğraftaki en büyük yüzü kullanarak yerel veya Google Drive klasöründeki medyayı tarar. Kaynak dosyaları değiştirmez. Aynı isimli yerel çıktılara numara ekler.

## Mimari

- `domain.py`: doğrulanan, değişmez iş ayarları ve ortak iptal sözleşmesi.
- `hardware.py`: InsightFace motoru, sağlayıcı seçimi, CUDA bellek ön kontrolü ve CPU geri dönüşü.
- `video.py`: OpenCV ile akış halinde kare örnekleme, toplam/kesintisiz süre hesabı.
- `drive.py`: OAuth bağlantısı, klasör yetki kontrolü, sayfalama, parçalı indirme/yükleme.
- `worker.py`: analiz ve kayıt iş akışı; kendi modelini ve HTTP istemcisini yöneten işçi.
- `ui.py`: CustomTkinter kontrol paneli; sınırlı olay kuyruğunu ana iş parçacığında işler.
- `file_safety.py`: özel oluşturma moduyla mevcut dosyaların üzerine yazmadan, iptal edilebilir kayıt.
- `cache.py`: yerel analiz geçmişi ve ayarlara göre geçersizleştirme.
- `performance.py`: aşama süreleri.
- `main.py`: uygulama başlangıç noktası.

## Kurulum ve çalıştırma

Python 3.10 veya üzeri kullanın. Yeni bir sanal ortamda aşağıdaki üç kurulumdan yalnızca birini seçin:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
# CPU (varsayılan):
pip install -r requirements.txt
# NVIDIA için bunun yerine: pip install -r requirements-cuda.txt
# Windows DirectML için bunun yerine: pip install -r requirements-directml.txt
python main.py
```

ONNX Runtime CPU, GPU ve DirectML paketlerini aynı ortama birlikte kurmayın. CUDA sürümü ile CUDA/cuDNN bağımlılıklarının uyumlu olması gerekir. Bu sürüm resmi InsightFace 2.1 dağıtımını kullanır; doğrulanan Windows Python 3.12 kurulumunda C++ derlemesi gerekmemiştir. İlk model yüklemesi internet erişimi ve model indirmesi gerektirir.

Bu bağımlılık dosyaları uyumluluk aralıklarıdır; doğrulanmış platform kilit dosyası değildir. Paketleme/dağıtım öncesi hedef makinede kurulumu doğrulayın ve sürümleri kilitleyin.

## Kullanım

1. Tek kişinin net yüzünün bulunduğu referans fotoğrafı seçin.
2. Yerel kaynak klasörü veya Drive klasör bağlantısını girin. Yalnızca doğrudan klasör içeriği taranır; alt klasörlere inilmez.
3. Donanımı, benzerlik eşiğini, analiz FPS'ini ve minimum video görünme süresini ayarlayın.
4. Toplam veya kesintisiz süre modunu seçin.
5. Yerel, Drive veya her iki hedefi seçin; gerekli hedef alanlarını doldurun.
6. Drive kullanılıyorsa bağlantı düğmesiyle yetkilendirin; ardından ayıklamayı başlatın.

Desteklenen videolar: MP4, MOV, AVI, MKV, M4V, WMV, WEBM, MPEG, MPG. Gerçek okunabilirlik OpenCV kurulumu ve codec desteğine bağlıdır. Kareler RAM'de biriktirilmez. Drive kaynaklı dosyalar sırayla geçici diske indirilir; bulut hedefli kullanımda da en büyük kaynak dosya için geçici disk alanı gerekir.

## Süre hesabının anlamı

Varsayılan tarama hızı 3 FPS, minimum görünme süresi 3 saniyedir. Süre, eşleşen ardışık örnek karelerin zaman aralıklarının toplamıdır. Tek bir eşleşen kare sıfır saniye sayılır. Negatif örnek kesintisiz süreyi sıfırlar. Toplam modunda farklı görünme bölümleri toplanır; kesintisiz modunda en uzun bölüm kullanılır. Eşik karşılandığında analiz erken sonlanır.

Örnekleme gerçek karelerin tümünü incelemez: iki örnek arasındaki kısa kaybolmalar gözden kaçabilir, kısa görünümler hiç örneklenmeyebilir. Bu nedenle gösterilen değer kesin ekran süresi değil, örnekleme temelli tahmindir. Daha yüksek FPS doğruluğu artırırken işlem yükünü artırır. Zaman damgaları varsa kullanılır; geçersiz/ilerlemeyen zaman damgalarında FPS tabanlı süreye dönülür. Hatalı FPS bilgili videolar hata olarak raporlanır.

## Donanım

Otomatik mod CUDA sağlayıcısını ve `nvidia-smi` ile GPU 0'ın boş belleğini kontrol eder. 1536 MB altındaki boş bellekte CUDA seçilmez. Bu değer bir ön kontrol eşiğidir, çalışma garantisi değildir. Bellek bilgisi alınamıyorsa GPU denenir. Uygun CUDA yoksa mevcut DirectML, ardından CPU seçilir. Başlatma veya çalışma hatasında otomatik mod CPU'ya geçer ve aynı kareyi yeniden dener.

Sadece GPU (CUDA) modu CUDA yoksa veya başlatılamıyorsa açık hata verir; CPU'ya uygulama düzeyinde geri dönmez. ONNX Runtime bazı desteklenmeyen işlemleri CPU'da çalıştırabilir; GPU seçimi her işlem düğümünün GPU'da yürütüleceği anlamına gelmez. Rozet oturumların etkin sağlayıcısını gösterir, GPU kullanım yüzdesini ölçmez.

## Google Drive

Google Cloud projesinde Drive API'yi etkinleştirin; masaüstü OAuth istemcisinin `credentials.json` dosyasını bu klasöre koyun. Uygulama OAuth2 kullanıcı hesabı akışını kullanır. Service Account kurulumu bu sürüme dahil değildir.

Arbitrary Folder ID ile mevcut klasörlere erişim ve dosya yükleme için `https://www.googleapis.com/auth/drive` izni istenir. Önceki salt okunur token yeniden kullanılmaz; kullanıcı yeniden yetkilendirir. `token.json` ve kimlik bilgilerini paylaşmayın. `.gitignore` bunları ve geçici token dosyasını hariç tutar.

Aktarımlar 8 MiB parçalarla yapılır. Yükleme `resumable=True` kullanır; geçici ağ/API hatalarında sınırlı yeniden deneme vardır. Aynı işlem içinde aktarım sürdürülebilir, uygulama yeniden başlatıldıktan sonra devam etme desteklenmez. Drive'daki mevcut dosyalar güncellenmez; her eşleşme yeni dosya oluşturur. Tekrarlanan işler Drive'da aynı adlı kopyalar oluşturabilir.

Yerel + Drive modunda yerel kayıt başarıyla tamamlandıktan sonra bulut yüklenir. Bulut başarısız olursa yerel dosya korunur ve hata günlüğünde belirtilir. Kaydedilen sayısı, seçilen bütün hedefleri başarıyla tamamlayan dosyaları sayar. Bu işlem sürekli klasör izleme veya silme eşitlemesi değildir.

## İlerleme ve iptal

Dosya ilerlemesi analiz veya aktarım parçasını, ana çubuk tamamlanan dosyaları gösterir. Tahmini süre tamamlanan dosyaların ortalamasından hesaplanır; farklı boyutlu videolarda yaklaşık değerdir. Durdur komutu kareler, kopyalama blokları ve ağ parçaları arasında işlenir. Devam eden model indirmesi, tek çıkarım veya ağ isteği anında kesilemez. Pencere kapatılırken işçinin güvenli biçimde sonlanması beklenir.

## Doğrulama

```powershell
python -m unittest test_file_safety test_pipeline test_speed -v
python -m compileall -q .
```

Testler süre mantığını, kare atlamayı, CPU geri dönüşünü, kayıt korumasını, iptali ve bulut hatasında yerel çıktının korunmasını kapsar. GPU, yüz modeli, gerçek Drive ve masaüstü görünümü hedef bilgisayarda ayrıca kabul testinden geçirilmelidir. Gerçek hesap/donanım testleri yapılmadan üretim sertifikasyonu iddiası yoktur.

## Resmî teknik kaynaklar

- ONNX Runtime sağlayıcıları: https://onnxruntime.ai/docs/execution-providers/
- CUDA yapılandırması: https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html
- Drive parçalı yükleme: https://developers.google.com/workspace/drive/api/guides/manage-uploads

## Windows'ta kolay başlatma

Bu klasörün bir üstündeki `KUR.bat` dosyasını ilk kurulumda çalıştırın; ardından `BASLAT.bat` dosyasını açın. Başlatıcı, proje ana klasöründeki Python 3.12 sanal ortamını kullanır. Güncel kaynaklar deponun `photo_sorter_app` klasöründedir.

Eksik veya bozuk paketler açılışta açıklanır. Hata kayıtları `%LOCALAPPDATA%/FaceFlowStudio/logs/application.log` dosyasına yazılır. Yalnızca bağımlılık kontrolü için proje kökünde `.venv/Scripts/python.exe photo_sorter_app/main.py --check` çalıştırılabilir.

KUR.bat NVIDIA algıladığında CUDA bağımlılıklarını kurmayı dener. CPU kurulumu için kökte `powershell -ExecutionPolicy Bypass -File .\kurulum.ps1 -Hardware CPU` komutunu kullanın. InsightFace 0.7.3 yerine C++ derlemesi gerektirmeyen resmi 2.1 dağıtımı kullanılır. NumPy ve OpenCV sürümleri Python 3.12 ortamında birlikte doğrulanmak üzere sabitlendi. OpenCV dağıtımlarını aynı ortamda birlikte kurmayın.

## Sonuç mesajları ve HEIC desteği

HEIC/HEIF fotoğrafları `pillow-heif==1.1.1` ile okunur. Güncellemeden sonra `KUR.bat` ile bağımlılıkları kurun; mevcut CPU ortamını korumak için `powershell -ExecutionPolicy Bypass -File .\kurulum.ps1 -Hardware CPU` kullanılabilir.

Yüz bulunmayan, benzerlik eşiğini geçmeyen veya minimum video görünme süresine ulaşmayan dosyalar **Bulunamadı** sayılır. Dosya okuma, analiz ve aktarım başarısızlıkları **Hata** sayılır; son sonuç alanında dosya adı ve neden gösterilir. Hata sayısı sıfırsa sayaçta Hata yazısı görünmez. Başarısız kaydetme işlemi Bulunamadı sayılmaz. Güncel test komutu: `python -m unittest test_file_safety test_pipeline test_speed test_results`. 29 test ve arayüz sonuç mesajları kontrolü geçti; HEIC okuma yapay olarak oluşturulmuş gerçek HEIC dosyasıyla sınandı. Gerçek Drive hesabıyla uçtan uca doğrulama yapılmamıştır.
