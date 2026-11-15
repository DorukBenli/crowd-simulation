> **New end-to-end workflow:** See [LIBRARY.md](LIBRARY.md) for movement features, gpt-6-luna semantics, reusable motion assets, execution and evaluation. The original membership-planner documentation below describes the earlier local-only module.

# Sosyalleşme davranışı kütüphanesi

Bu modül şu soruya somut cevap üretir: **“Bu nüfus, mekân ve zaman aralığı için hangi sosyal grup davranışlarını, kaç katılımcıyla kullanabilirim?”** Sekiz yeniden kullanılabilir davranış kartı, mevcut Wi-Fi grafiğinden öğrenilen ampirik proxy tabloları, açıklanabilir uygunluk sorgusu ve kısıtları doğrulanan davranış planı içerir. Python standard library yeterlidir.

Kullanıcının son kapsam talebi doğrultusunda burada animasyon, motor adaptörü, LLM çağrısı veya serbest metin script üretimi yoktur. Çıktı davranış katmanındaki olay/üyelik planıdır.

## Önce neye bakmalı?

- [Davranış kartları](catalog.json): asıl kütüphane; “bu durumda bunu kullan” açıklamaları ve kurallar.
- [Content creator başlangıç config'i](examples/campus.json): 24 sentetik kişi, iki bölge, 08:00–20:00.
- [Dar sosyal alan config'i](examples/compact.json): aynı nüfus/schedule; yalnız alan ve genişlik değişir.
- [Araştırma](../../research/social-behavior-library-2026-11-02.md): sekiz kaynak, erişim sınırları, yöntem seçimi.
- [Uygulama raporu](../../../reports/implement-task/social-behavior-library.md): tamamlanan işler ve gerçek test sonuçları.

## Kütüphane: hangi durumda hangi davranış?

| Kimlik | Kullanım durumu | Katılımcı / üyelik etkisi | Veri desteğinin sınırı |
| --- | --- | --- | --- |
| `meet` | Aynı yerdeki serbest kişiler buluşacak | 2+ kişi → yeni grup | İlk gözlem buluşma başlangıcı sayılmaz; yazılmış işlem |
| `socialize` | Mevcut grup birlikte vakit geçirecek | Roster korunur | Sabit ortak AP, sohbeti doğrulamaz |
| `join` | Bir kişi mevcut gruba katılacak | Bir serbest kişi eklenir; sonuç 3+ | Kaynak `merging` roster büyümesi proxy'sidir |
| `leave` | Bir kişi ayrılacak, grup sürecek | 3+ gruptan bir kişi çıkar; 2+ kalır | Kaynak `dispersing` roster küçülmesi proxy'sidir |
| `split` | Bir grup iki sosyal alt gruba ayrılacak | 4+ kişi → her biri 2+ iki grup | İki alt-gruba bölünme kaynakta etiketli değil |
| `merge` | Aynı yerdeki iki grup birleşecek | İki ayrık roster → birleşimleri | Kaynaktaki `merging`, bu işlemin eğitim etiketi değil |
| `walk_together` | Grup aynı yürünebilir bölgede birlikte yürüyecek | Roster/bölge korunur | AP geçişi fiziksel yürümenin doğrulaması değil |
| `disperse` | Ortak etkinlik sona erecek | Bütün üyeler serbest kalır | Kayıtta görünmeme, gerçek dağılma sayılmaz |

Her kart: `use_when`, `precondition`, `effect`, `roles`, `min_people`, `duration_minutes`, `required_affordances`, `min_width_m`, `area_per_person_m2`, `proxy`, `evidence_note`, `next` alanlarına sahiptir. `roles`, “katılan kişi / kalan üye” gibi **olay içi yazılmış rollerdir**; öğrenci, personel, arkadaş veya öğrenilmiş insan kimliği değildir. Yeni davranış eklemek kart, işlem semantiği ve invariant testi gerektirir; sırf JSON'a isim eklemek yürütücü oluşturmaz.

Varsayılan boyutlar: **küçük 2–3, orta 4–6, büyük 7+**; üst sınır `max_group_size`. Bunlar araştırmacının değiştirebileceği operasyonel eşiklerdir, literatürden doğrulanmış evrensel sınıflar değildir. Mevcut recurrence verisinde küçük 8.212, orta 77, büyük 0 **kesit** vardır. Aynı grup birçok kesite katkı verir; bunlar bağımsız grup/kişi sayıları değildir.

## Girdi ve çıktı sözleşmesi

```mermaid
flowchart LR
  G[Mevcut Wi-Fi grup grafiği] --> E[Ampirik proxy tabloları]
  C[Nüfus + geometri + schedule + parametreler] --> Q[Uygun davranışları seç]
  L[Davranış kartları] --> Q
  E --> Q
  Q --> P[Sınırlı adaylardan plan oluştur]
  P --> V[Üyelik + zaman + alan doğrulaması]
  V --> O[Aralık başına kişi ve davranış planı]
```

| Kullanıcı ne verir? | Sistem ne döndürür? |
| --- | --- |
| İstenen sentetik kişi sayısı ve bölgelere dağılımı | Nüfus korunarak oluşturulan sentetik ajanlar |
| Sosyal kullanım alanı, kapasite, genişlik, affordance | Uygun/uygunsuz davranışlar ve açık gerekçeler |
| Başlangıç saati, ufuk ve izin verilen pencereler | Her aralık için katılımcı sayısı ve eylem sayıları |
| Davranış/boyut ağırlıkları, seed, süre katsayısı | Yeniden üretilebilir alternatif senaryolar |
| İsteğe bağlı Wi-Fi ampirik modeli | Her olayın proxy desteği, sayacı, paydası ve backoff bilgisi |

Çıktı `events` kayıtlarında katılımcılar, kaynak gruplar, sonuç roster'ları, önceki/sonraki grup durumu, süre ve kanıt yer alır. `intervals` içinde `participating_people`, `inactive_people`, `participants_by_size_class`, `event_counts` ve ayrılan sosyal alan bulunur. Bütün olaylar `authored_social_hypothesis` olarak işaretlidir. `summary.participant_minutes`, katılımcı sayısı × olay süresi toplamıdır; sosyal etkileşim gerçekliği ölçüsü değildir.

## Content creator nasıl başlar?

1. `examples/campus.json` dosyasını kendi config'ine kopyala.
2. İstenen sahne nüfusunu ve her bölgenin nüfusunu yaz. Bölge nüfusları toplamı `population` olmalı.
3. Geometriyi sahne tasarımından doldur: kapasite, kullanılabilir **sosyal** alan, dar kullanılabilir genişlik, `social`/`walkable` olanakları. AP isimlerinden metrekare çıkarılmaz.
4. Başlangıç saatini ve toplam süreyi belirle. Schedule dakikaları **başlangıca göre offset**; saat numarası değil.
5. İzin verilen davranışları, eşzamanlı katılımcı üst sınırını ve ağırlıkları seç.
6. Önce `catalog` ile uygunluğu incele, sonra farklı seed'lerle `generate` çalıştır.

| Config alanı | Anlamı |
| --- | --- |
| `clock.start_minute` | Gün içi dakika: 480 = 08:00, 1200 = 20:00 |
| `clock.horizon_minutes` | 720 = 12 saat; 1440 = 24 saat; gece yarısı desteklenir |
| `clock.step_minutes` | Planlama aralığı; varsayılan 30. Wi-Fi çözünürlüğü arttırılmış olmaz |
| `schedule[].start_minute/end_minute` | Başlangıca göre, yarı açık `[başlangıç, bitiş)` pencere; sıralı ve çakışmasız |
| `schedule[].max_social_people` | Aralıkta etkinliklere katılabilecek toplam kişi üst sınırı; zorunlu hedef değil |
| `schedule[].zone_ids/allowed_behaviors` | Pencerede kullanılabilecek bölge ve davranışlar |
| `initial_groups` | İsteğe bağlı, sentetik başlangıç roster boyutları; gerçek cihazlar kopyalanmaz |
| `behavior_weights` | Sekiz işlemin yazılmış göreli ağırlığı; 0 işlemi kapatır |
| `size_weights` | Küçük/orta/büyük olay katılımcı boyutu tercihi; 0 sınıfı kapatır |
| `evidence_strength` | 0 = yazılmış tercihler; 1 = destekli aday varsa tamamen proxy tercih bileşeni |
| `duration_scale` | Kart sürelerinin katsayısı; minimum süre pencereye sığmıyorsa olay reddedilir |
| `min_support` | Yerel tablo için asgari toplam gözlem/link sayısı; güven aralığı değildir |
| `candidates_per_behavior` | Seçim havuzunda işlem başına en fazla aday |
| `max_events_per_interval` | Aralık başına en fazla olay |

24 saatlik sahne için `horizon_minutes=1440` yaz ve schedule bitişlerini buna göre açıkça düzenle; örneğin tek pencere `[0,1440)`. Program 12 saatlik schedule'ı kendiliğinden geceye genişletmez. Schedule boşluklarında olay yoktur; kişiler ve roster'lar korunur.

## Komutlar

Depo kökünden çalıştır. Komutlar var olan çıktı dosyasını **ezmez**; tekrar çalıştırırken yeni dosya adı seç. Model olmadan da örnek plan üretilebilir; bu durumda tüm seçimler yazılmış tercihlere dayanır.

```powershell
python wifi/implementation/social-behavior-library/behavior_cli.py fit --output wifi/implementation/social-behavior-library/output/my-model.json
python wifi/implementation/social-behavior-library/behavior_cli.py catalog --model wifi/implementation/social-behavior-library/output/my-model.json --minute 240 --size 4
python wifi/implementation/social-behavior-library/behavior_cli.py generate --model wifi/implementation/social-behavior-library/output/my-model.json --seed 7 --output wifi/implementation/social-behavior-library/output/my-plan.json
python wifi/implementation/social-behavior-library/behavior_cli.py validate --model wifi/implementation/social-behavior-library/output/my-model.json --plan wifi/implementation/social-behavior-library/output/my-plan.json
python wifi/implementation/social-behavior-library/behavior_cli.py compare --model wifi/implementation/social-behavior-library/output/my-model.json --seeds 7 19 41 --output wifi/implementation/social-behavior-library/output/my-comparison.json
```

`compare`, varsayılan olarak `campus.json` ve `compact.json` üzerinde aynı seed'leri çalıştırır. Kendi varyantların için `--config config1.json config2.json` ver. Nüfus ve clock eşit olmalı; diğer farkları kontrollü tutmak deney tasarımının sorumluluğudur. Farklı koşullar farklı sayıda rastgele çekiliş tüketebilir; aynı seed birebir aynı olay dizisi garantisi değildir.

`fit --before 2016-12-01T00:00:00` yalnız o sınırda/before biten pencereleri özetler. Bu seçenek upstream retrospective detector'u yeniden eğitmez; tek başına leakage-free tahmin deneyi değildir. `--bin-minutes` varsayılan 120'dir. Boyut eşiklerini değiştirince model aynı config ile yeniden fit edilmelidir.

## İstatistiksel yöntem ve arama uzayı

`fit`, tek detector'un node/edge kategorilerini, boyut histogramını ve boyut × saat dilimi tablolarını sayar. `unclassified` ve `membership_change` korunur. Geçişler yalnız kayıtlı komşu pencereler üzerinden hesaplanır; eksik kenardan `disperse` üretilmez. Zaman tabloları kaynak saatiyle çalışır; haftanın günü veya dönem değişimi modellenmez.

Sıra: **zaman+boyut → yalnız boyut → yazılmış tercih**. Büyük sınıfta örnek yoksa küçük sınıftan veri desteği aktarılmaz. Yerel `min_support` testinin paydası sınıftaki tüm gözlemler/linklerdir; ilgili davranış sayısı ayrıca gösterilir ve düşük olabilir.

İşlem seçiminde ampirik bileşen için `continuation → socialize/walk_together` (hedef proxy kategorisine göre), `merging → join`, `dispersing → leave` eşleştirmeleri kullanılır. Bunlar **tasarım varsayımlarıdır**. `membership_change` ve sınıflandırılamayan devamlar herhangi bir sosyal işleme etiketlenmez. Her aday için kaynak boyut/saat hücresindeki işlem-proxy sayısı / toplam kayıtlı kenar sayısı alınır; aynı işlem/boyut sınıfındaki aday sayısına bölünür. Yazılmış bileşen davranış ağırlığı × boyut ağırlığıdır; aynı aday sayısı düzeltmesini kullanır. İki bileşen uygun adaylar üzerinde ayrı normalize edilir:

`selection_weight = (1 - evidence_strength) * authored_share + evidence_strength * proxy_share`

Proxy bileşeni tamamen sıfırsa yazılmış bileşene dönülür. Bu dağılım kısıtlı **örnekleme politikasıdır**, gerçek sosyal eylemin kalibre edilmiş olasılığı değildir. `meet` içindeki tam boyut, seçilen sınıf içinde uniform tercih ve gözlenmiş boyut frekanslarının aynı katsayılı karışımından çekilir. Sınıflar arası nüfus tercihi `size_weights` ile kullanıcıya aittir.

Serbest kişilerin bütün alt kümeleri hesaplanmaz: her boyut sınıfında bir buluşma adayı örneklenir. `merge` için karıştırılmış grup listesindeki komşu çiftler değerlendirilir; bütün çiftler sayılmaz. Her grubun sınırlı sayıdaki geçerli işlemleri denenir; işlem başına aday sınırı uygulanır. Bu, kapsamlı optimizasyon değildir; bazı geçerli senaryolar bir seed'de kaçırılabilir. İleride bir LLM'e yalnız bu adaylar ve kart sözleşmeleri verilebilir; mevcut kod LLM kullanmaz.

## Geometri ve zaman semantiği

Bir olayın alan ihtiyacı `katılımcı × area_per_person_m2`; toplam eşzamanlı alan bütçesi bölgenin `social_area_m2` değerini aşamaz. Genişlik ve affordance ayrıca kontrol edilir. Kart eşikleri **yazılmış başlangıç varsayımlarıdır**, ölçülmüş sosyal mesafe/ergonomi standardı değildir. Bölgenin toplam nüfusu fiziksel `capacity` içinde kalır; sosyal alan, bu nüfusun etkinlik için ayrılan alt alanıdır.

Üyelik değişimi olay başında uygulanır. Bir kişi ve onun olay alanı bütün planlama aralığı boyunca rezerve edilir; kısa olay bitse de aynı aralıkta yeniden kullanılamaz. Bu bilinçli muhafazakâr yaklaşım çakışmaları önler, kapasitenin teorik maksimumunu bulmaz. Bölünme tüm üyeleri korur; ayrılan/dağılan kişiler bölgedeki serbest havuza döner. Bölge değiştirme, ulaşım, fiziksel formasyon ve çarpışma çözülmez. Grup üyeliğinin sürdüğü ama aktif olay olmayan aralıklar sosyal etkinlik olarak sayılmaz.

## Araştırma soruları ve endüstriyel değerlendirme

**RQ1 — Grup boyutu:** Küçük/orta/büyük sınıfların ortak bulunma, ortak geçiş ve üyelik değişimi profilleri farklı mı? Eşik duyarlılığı, dönemlere göre dağılım ve gözlem kapsaması raporlanmalı. Büyük sınıfta sıfır destek varken sınıflandırma başarısı iddia edilmez. Buradaki sınıflandırma boyuta dayalıdır; öğrenilmiş semantik sınıflandırıcı değildir.

**RQ2 — Kütüphane seçimi:** Yazılmış tercih (`evidence_strength=0`) ile proxy destekli seçim, ayrı test dönemlerinde gözlenebilir boyut/geçiş dağılımlarına nasıl uyuyor? Önce upstream inference ve gözlem modeli sızıntısız kurulmalı. Jensen–Shannon ayrışması, destek dışı olay oranı ve gün/hafta block-bootstrap belirsizliği kullanılabilir. Bu bilimsel değerlendirme henüz yapılmadı.

**RQ3 — Ayarların etkisi:** Aynı nüfus/geometri altında meet/join/leave ağırlıkları ve süre katsayısı değişince kişi-dakika, grup boyutu ve işlem sıklıkları nasıl değişiyor? `compare` mekanik deney altyapısını sağlar; sosyal doğruluk için bağımsız anotasyon gerekir.

**RQ4 — Fiziksel tasarım kısıtı:** Aynı nüfus ve schedule'da sosyal alan/genişlik azaltılınca hangi kartlar eleniyor, kaç kişi aynı aralıkta etkinliğe katılabiliyor? Bu, modelin koşullu duyarlılık analizidir; bina tasarımının gerçek sosyalleşme üzerindeki nedensel etkisi değildir.

Pratik ürün değeri: içerik üreticisi tekrar tekrar serbest metin yazmak yerine doğrulanabilir config ve kartlar kullanır; hangi davranışın neden uygulanamadığını görür; alternatif mekânlar için yeniden kullanılabilir davranış planları alır. Tasarım ekibi için kabul ölçüleri: geçerli plan oranı, elle düzeltme/authoring süresi, davranış çeşitliliği ve bağımsız insan değerlendirmesi. Authoring süresi/kullanıcı çalışması burada ölçülmedi.

## Doğrulama ve sınırlar

```powershell
python -m unittest discover -s wifi/implementation/social-behavior-library -p test_social_behaviors.py -v
```

Testler sekiz üyelik işlemi, gerçekçi olmayan geçişlerin reddi, süre/alan/katılımcı bütçeleri, 12/24 saat, gece yarısı, boş pencereler, seed tekrarı, parametre duyarlılığı, model backoff, kanıt/özet tahrifatı ve çıktı ezmeme davranışını kapsar. `validate` planı baştan oynatır; olay semantiğini ve raporlanmış ana toplamları denetler. Ret gerekçesi sayaçları örneklenmiş aday denemelerinin tanısal sayılarıdır; farklı koşullar arasında bir başarı/ret olasılığı olarak okunmaz.

Gerçek mekân ölçüleri, kişi-cihaz kalibrasyonu, bağımsız sosyal etiketler ve öğrenci/personel gibi roller verilmedi. Bu nedenle hazır config geometrisi sentetiktir; kestirilen profiller AP/üyelik proxy'leridir. Kütüphane davranışlarını otomatik keşfetme, semantik rol öğrenme, gerçek sosyal doğruluk, animasyon ve LLM entegrasyonu bu sürümün iddiası değildir. Üretilen `output/` dosyaları mevcut depo kuralıyla Git dışında kalır; kaynak/config/testler takip edilebilir.
