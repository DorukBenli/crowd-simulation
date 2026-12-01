# Wi-Fi destekli sosyalleşme davranışı kütüphanesi

## Konu ve kapsam

2 Kasım 2026. `implement-task` içinden `research` skill'i uygulanarak hazırlanmıştır. Amaç, mevcut Wi-Fi grup grafiğini; kullanım koşulları, grup boyutu, zaman penceresi, mekân gereksinimi ve üyelik geçişleri açık bir **sosyalleşme davranışı kütüphanesine** bağlamaktır. Kullanıcının son yönlendirmesiyle animasyon/motor entegrasyonu kapsam dışıdır. Wi-Fi gözlemi sosyal niyet, konuşma veya insan sayısının doğrudan ölçümü değildir.

## Tarama özeti

Aralık: 2 Kasım 2021–2 Kasım 2026. Beş arama ekseni: (1) WiFi logs / campus collocation / social groups; (2) temporal group formation / splitting / merging; (3) social group bottleneck / geometry; (4) language-guided crowd scenarios / behavior library; (5) event-driven multi-character behavior. Genel web, arXiv, Semantic Scholar alan araması ve ACL Anthology tarandı. arXiv ve Semantic Scholar API erişimleri denendi fakat araç erişim hatası verdi; güncel atıf sayıları elde edilemedi. Bu nedenle atıf sayısına göre güvenilir sıralama yapılmadı; doğrudan konu uygunluğu ve birincil kaynak erişimi önceliklendirildi.

On üç aday başlık değerlendirildi, aşağıdaki sekizi tutuldu. Elenenler: Trace and Pace (bu aşamada hareket/animasyon odaklı), PersonaEvolve (kriz davranışı), CitySim/CityReal (şehir ölçeğinde bireysel rutin), Crowd Simulation Mapping Study (ikincil kaynak). Eski Wi-Fi sniffing çalışmaları tarih filtresi nedeniyle dışarıda kaldı. Başlık ve özet sonrasında erişilebilen yöntem/sonuç bölümleri okundu. Üç kaynağın tam metin erişim sınırı aşağıda açıkça belirtilmiştir. Önceki depo raporları bağlam olarak okundu; güncel sayısal iddialar erişilen birincil kaynaklarla sınırlandı.

## Makaleler

### 1. Leveraging WiFi network logs to infer student collocation and its relationship with academic performance

Vedant Das Swain ve diğerleri, **EPJ Data Science, 2023**. [Tam metin](https://link.springer.com/article/10.1140/epjds/s13688-023-00398-2).

Problem: ağ kayıtlarından birlikte bulunma çıkarımı. Yöntem: hareket/durma aralıkları ve ortak durma kesitleri; kısa boşlukları birleştirme. Veri içinde hareket eşiği 233 saniye, kopukluk eşiği 76 dakika, birleştirme eşiği 11 dakika 7 saniyedir. Bunlar başka kampüse taşınacak sabitler değildir. Değerlendirme: 46 öğrenci, iki sınıf şubesi, 34 ders; sınıfta bulunma precision değeri 0.89. Kayıtta görünmeyen örneklerin %93'ünde öğrencinin derste olduğu kaydedilmiştir. Sınır: devam kontrolü, sosyalleşme etiketlerinin doğruluğunu ölçmez. Kullanım: eksik gözlemi ayrılma saymamak, sosyal anlamı ayrı tutmak. Yöntem ve §3.4 sonuçları okundu.

### 2. CrowdTelescope: Wi-Fi-positioning-based multi-grained spatiotemporal crowd flow prediction for smart campus

Shiyu Zhang, Bangchao Deng, Dingqi Yang, **CCF Transactions on Pervasive Computing and Interaction, 2023**. [Makale](https://link.springer.com/article/10.1007/s42486-022-00121-6), [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC9742642/).

Problem: gürültülü bağlantılardan çok çözünürlüklü kampüs akışı. Yöntem: iz temizleme ve bina/kat/oda hiyerarşisinde uzamsal-zamansal GNN. University of Macau verisinde özette iz çıkarımı için %3.3, akış tahmini için %1.5–24.1 iyileşme bildiriliyor; bu taramada tam metin sonuç tabloları yeniden alınamadığı için metrik ayrıntısı doğrulanmadı. PMC CAPTCHA, Europe PMC XML erişim hatası verdi. **Okuma sınırı: özet ve indekslenmiş yöntem parçaları.** Sosyal grup başarısı hakkında sonuç çıkarılmadı. Kullanım: AP'yi insan kimliği veya gerçek geometrik konum saymamak; veri katmanını senaryo katmanından ayırmak.

### 3. Text-Guided Synthesis of Crowd Animation (TextCrowd)

Xuebo Ji, Zherong Pan, Xifeng Gao, Jia Pan, **SIGGRAPH 2024 Conference Papers**. [Yazar projesi](https://mlzg.github.io/Publications/Sig24_TextCrowd/), [makale](https://mlzg.github.io/Publications/Sig24_TextCrowd/paper.pdf).

Problem: metin ve çevre haritasından grup hareketi üretmek. Yöntem: LLM ile grup başına yapılandırılmış talimat; iki koşullu diffusion modeliyle başlangıç/hedef dağılımları ve hız alanı; RVO ile yerel hareket. Eğitim verisi rastgele çevre ve grup yollarından yapay üretiliyor. Proje görülmemiş çevre/talimat örneklerini gösteriyor. **Okuma sınırı:** proje yöntem açıklaması ve indekslenmiş PDF; 18.3 MB PDF araç boyut sınırını aştı. Sayısal başarı oranı aktarılmadı. Sınır: ortak hız alanı konuşma veya grup üyeliği değişiminin doğrulanması değildir. Kullanım: içerik üreticisine kontrollü, yapılandırılmış giriş sunmak.

### 4. Gen-C: Populating Virtual Worlds with Generative Crowds

Andreas Panayiotou, Panayiotis Charalambous, Ioannis Karamouzas, **2026 makalesinin arXiv v4 metni**. [Tam metin](https://arxiv.org/html/2504.01924v4).

Problem: uzun süreli, üst düzey kalabalık etkileşimleri. Yöntem: LLM'den başlangıç senaryoları, zamanla genişletilmiş olay grafiği, yapı/özellik için iki VGAE. Campus ve Train Station temalarının her birinde 5.000 metin girdisi. Campus degree KLD: Gen-C 0.0560, rastgele temel 0.5953; action-transition KLD: 0.250, perturbation temeli 0.584. Bu referans dağılımlar ağırlıkla sentetik senaryolardır; gerçek Wi-Fi sosyalleşme doğruluğu değildir. Yöntem ve §7 tabloları okundu. Kullanım: tüm kombinasyonları LLM'e vermek yerine olay sözlüğü ve dağılım kullanmak. Mevcut depoda ilk aşamada VGAE eğitimini gerektirecek bağımsız sosyal etiket bulunmuyor.

### 5. CrowdMoGen: Event-Driven Collective Human Motion Generation

Yukang Cao, Xinying Guo, Mingyuan Zhang, Haozhe Xie, Chenyang Gu, Ziwei Liu, **2025 arXiv v2**. [Tam metin](https://arxiv.org/html/2407.06188v2).

Problem: farklı grupların olaylara farklı yanıt vermesi. Yöntem: LLM sahne planlayıcısı, grup boyutu/yoğunluk/etkileşim parametreleri, altı olay yanıt ailesi, eklem kontrollü diffusion. HumanML3D pelvis kontrolünde FID 0.132, ortalama konum hatası 0.0196 m (Tablo 1). Bu ölçüler sosyal anlamı veya Wi-Fi çıkarımını değerlendirmez. Yöntem ve Tablo 1 okundu. Sınır: kullanılan hareket veri kümelerinden daha geniş sosyal niyetlerin doğrulandığı çıkarılamaz. Kullanım: geniş ve belirsiz “group behavior” yerine kapsamı belirli davranış kartları ve açık ayar parametreleri. Animasyon bileşeni bu uygulamaya alınmayacak.

### 6. Event-Driven Storytelling with Multiple Lifelike Humans in a 3D Scene

Donggeun Lim, Jinseok Bae, Inwoo Hwang, Seungmin Lee, Hwanhee Lee, Young Min Kim, **ICCV 2025**. [Tam metin](https://arxiv.org/html/2507.19232v1).

Problem: insan-insan ve insan-çevre bağlamını tutarlı olaylara dönüştürmek. Yöntem: sahne tanımlayıcı, anlatıcı, olay ayrıştırıcı; hareket katmanından ayrı olay yaşam döngüsü. Kendi benchmark'ında 40 temel test; GPT-4o ile tabloda toplam başarı 0.90, yürütme oranı 0.98; olay bileşeni kaldırıldığında 0.82/0.92. Yöntem ve §4 sonuçları okundu. Sınır: test senaryoları ve LLM seçimine bağlı; kampüs sosyal davranış dağılımı testi değil. Kullanım: nesne/ajan referansları, eylem uygunluğu ve zaman tutarlılığını anlatıdan bağımsız doğrulamak.

### 7. Intragroup dynamics and splitting characteristics of social group movement through a funnel-shaped bottleneck

Yifan Zhuang, Xiaolei Zou, Andreas Schadschneider, Zhigang Liu, Jiajun Huang, Xiaomin Song, **Physica A 658, 130254, 2025**. [Yayıncı](https://www.sciencedirect.com/science/article/abs/pii/S0378437124007635).

Problem: büyükçe sosyal grupların dar geçitlerde deformasyonu ve bölünmesi. Deneyler 5, 6 ve 7 kişilik grupları ve iki geçit genişliğini inceliyor. Yayıncı özeti genişlik artışının hız/deformasyonla ilişkisini bildiriyor; sayısal etki büyüklükleri erişilmedi. **Okuma sınırı: yayıncı özeti/önizleme; tam metin 403/erişim kısıtı.** Kontrol edilen laboratuvar geometrisinden kampüs sosyalleşme olasılığı türetilemez. Kullanım: geometriyi yalnız görselleştirme girdisi saymamak; genişlik, kapasite ve alanla davranış uygunluğu denetlemek. Uygulama eşikleri bu makaleden kalibre edilmiş eşikler olarak sunulmayacak.

### 8. GROVE: Grounded Pedestrian Simulation via Natural Language for Interactive Social Robot Navigation

Duc Tai Nguyen, Volodymyr Shcherbyna, Anh Do Duc, Zhengcheng Shen, Teham Buiyan, Linh Kästner, **arXiv:2606.25504v1, 2026 ön baskı**. [Tam metin](https://arxiv.org/html/2606.25504v1).

Problem: sahneye uygun davranış tanımlarını yeniden kullanılabilir biçimde üretmek. Yöntem: anlamlı bölgeler, davranış düğümü retrieval, behavior tree, ayrı global/yerel planlayıcı. Normal preset için token ortalaması 14.329'dan 7.323'e, %49 düşüyor (10 cold-cache koşu). GPT-5 görsel değerlendirmesinde normal preset ortalaması 6.57/10; üç senaryo/preset, toplam 64 ekran görüntüsü. Yöntem ve §IV tabloları okundu. Sınır: VLM puanı gerçek insan davranışı doğruluğu değildir; statik harita ve hesaplama maliyeti sınırları var. Kullanım: yalnız uygun kütüphane kartlarını seçip dar bir sözleşmeyle sunmak; bunun için ilk aşamada vektör veritabanı gerekmiyor.

## Sentez ve depoya uygun yöntem

Literatür üç farklı iddia düzeyini ayırmayı gerektiriyor: gözlenmiş ortak AP davranışı; yazılmış sosyal eylem; bu eylemin fiziksel icrası. Çalışmaların yüksek başarıları aynı hedefi ölçmüyor: devam doğruluğu, sentetik grafik benzerliği, LLM plan testleri ve motion FID birbirinin yerine kullanılamaz. Bu görev bir novelty değerlendirmesi değildir.

Depo standard-library Python kullanıyor. `implementation/crowd-simulation-group-graph/output/behavior-graph.json`, tek detector'un doğrulanmış çıktısına adaptör için yeterli. Mevcut grafikte 8.289 recurrence düğümü ve 7.205 kenar var: 7.068 continuation, 119 membership_change, 10 dispersing, 8 merging. Boyutlar 2–6; büyük grup genellemesi veriyle gösterilmemiş. `unclassified` ve idari üyelik değişimleri sosyal niyete çevrilmemeli. Mevcut merging büyüyen tek roster için kanıttır; iki grubun sosyal olarak birleştiğinin etiketi değildir.

**Seçenekler:** (A) tüm roster olasılıklarını LLM'e verme: büyüyen arama uzayı ve zor doğrulama; (B) VGAE/diffusion: veri/etiket ve ek bağımlılık gerektirir; (C) sonlu davranış kartları + ampirik koşullu tablolar + kısıtlı örnekleme: mevcut yapıya en küçük uyumlu ek. Öneri C'dir. Kartlar yazılmıştır; boyut/zaman/geçiş özetleri veriden kestirilir. Sosyal rol isimleri öğrenilmiş diye sunulmaz. Geometri bilgisi kullanıcıdan gelir; AP adlarından alan/metre uydurulmaz.

**Doğrulama önerisi:** küçük/orta/büyük sınırları; bilinmeyen ve eksik gözlem; kesim tarihi; sıfır destek; kapasite/alan/genişlik; zaman penceresi; aynı anda iki olayda bulunmama; split/merge kişi korunumu; tekrarlanabilir seed; aynı nüfus ve seed ile farklı geometri/parametre karşılaştırması. Gerçek veride smoke test yalnız mekanik ve dağılımsal doğrulamadır. Sosyal doğruluk için bağımsız grup/aktivite etiketleri, dönem bazlı ayrılmış test ve kişi-cihaz kalibrasyonu gerekir.

## Uygulama planı ve çıkarılmış kabul ölçütleri

| İstek | Uygulama | Kabul / doğrulama |
| --- | --- | --- |
| Yeniden kullanılabilir sosyalleşme kütüphanesi | Sekiz davranış kartı, koşul/etki/parametre/kanıt | Her işlem için uygun ve uygunsuz durum testleri |
| Küçük/orta/büyük | Ayarlanabilir 2–3 / 4–6 / 7+ varsayılanları | Sınırlar ve destek dışı büyük grup testi |
| Veriden öğrenme | Zaman ve boyut koşullu ampirik proxy dağılımları | Kaynak sayıları, tarih kesimi, bilinmeyenlerin korunması |
| Zaman ve kişi sayısı | Config nüfusu, 12/24 saat ufuk, aralık özeti | Ufuk/pencere sınırları, eşzamanlı katılımcı sınırı |
| Buluşma–ayrılma uzayını daraltma | Duruma uygun sınırlı adaylar, istatistiksel seçim | Tüm alt kümeleri üretmeme, roster/kişi korunumu |
| Geometriye göre uygunluk | Alan, kapasite, genişlik, affordance filtreleri | Uygunluk gerekçesi, aynı seed ile senaryo farkı |
| Content creator başlangıcı | Açıklamalı örnek config ve CLI | Baştan sona çalıştırılabilir örnek |
| Endüstriyel kullanım / RQ | Girdi-çıktı sözleşmesi ve ölçülebilir deney protokolü | Açık ölçüler; gerçekçi olma iddiası eklenmemesi |
| Öğrenilmiş semantik roller | Veri desteği yok; ampirik profillerden ayrı | Sınırlama olarak işaretle; rol adı uydurma |
| LLM ve animasyon scriptleri | Son kullanıcı talimatıyla bu aşama dışında | Motor/API bağımlılığı eklememe |

Bu ölçütler kullanıcının araştırma notlarından çıkarılmış mühendislik ölçütleridir; bilimsel başarı eşiği olarak belirlenmemiştir.
