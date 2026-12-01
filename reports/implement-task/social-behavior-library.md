# Implementation Report: Sosyalleşme Davranışı Kütüphanesi

## Summary

2 Kasım 2026. Mevcut Wi-Fi crowd projesine **sekiz yeniden kullanılabilir sosyalleşme davranışından oluşan çalışan bir kütüphane** eklendi. Her davranışın kullanım durumu, önkoşulu, üyelik etkisi, süre/geometri gereksinimi ve gözlemsel destek sınırı açık. Boyut/saat koşullu ampirik tablolar mevcut grafikten çıkarılıyor; config ile seçilen nüfus, schedule ve mekân koşullarına uyan alternatif davranış planları üretilebiliyor.

Kullanıcının “şu an sadece behavior kısmına odaklanalım” yönlendirmesi uygulanmıştır. Motor/animasyon ve LLM entegrasyonu bu aşamaya alınmadı. Güncel davranış kapsamı tamamlandı; öğrenilmiş semantik insan rolleri veya gerçek sosyalleşme doğruluğu iddia edilmiyor.

Başlangıç: [kütüphane rehberi](../../wifi/implementation/social-behavior-library/README.md), [davranış kartları](../../wifi/implementation/social-behavior-library/catalog.json), [örnek config](../../wifi/implementation/social-behavior-library/examples/campus.json).

## Task Status

| Task | Status | Result / Evidence |
| --- | --- | --- |
| “Bu durumda bunu kullan” davranış kütüphanesi | Done | `meet`, `socialize`, `join`, `leave`, `split`, `merge`, `walk_together`, `disperse`; kart koşulları ve yürütülebilir üyelik etkileri |
| Küçük/orta/büyük grupları sınıflandırma | Done | Ayarlanabilir 2–3 / 4–6 / 7+ eşikleri, sınır testleri; boyuta dayalı sınıflandırma |
| Wi-Fi verisini kütüphaneye bağlama | Done | 8.289 node, 7.205 edge; boyut × saat tabloları, cutoff ve kanıt etiketleri |
| Buluşma/ayrılma uzayını istatistiksel daraltma | Done | Tüm alt kümeler/çiftler yerine sınırlı adaylar; yazılmış ve ampirik proxy tercihlerinin karışımı |
| Aralıkta hangi olaylar ve kaç kişi? | Done | Her interval için katılımcı, boyut sınıfı, olay sayısı ve alan; kişi çakışması engelleniyor |
| Ayarlanabilir 12/24 saat schedule | Done | Serbest ufuk, gece yarısı, schedule boşluğu ve kısmi aralık testleri |
| Geometriye göre davranış/crowd önerisi | Done | Mevcut nüfus için kapasite, sosyal alan, genişlik, affordance filtreleri ve uygunluk üst sınırları; fiziksel rota simülasyonu yok |
| Content creator başlangıcını tanımlama | Done | İki çalışır config, alan sözlüğü, CLI ve başlangıç adımları |
| Parametrelerle davranış varyantları | Done | Davranış/boyut ağırlıkları, süre, veri etkisi, seed; `compare` komutu |
| Öğrenilmiş roller | Partial | Ampirik ortak bulunma/geçiş profilleri var; öğrenci/personel/arkadaş gibi semantik roller için etiket/model yok. Kartlardaki roller yazılmış olay rolleri |
| Wi-Fi'dan farklı olası senaryolar | Done | Anonim sentetik nüfusta proxy destekli davranış planları. Kayıttaki olayları/insanları yeniden kurduğu iddia edilmiyor |
| Endüstriyel girdi/çıktı ve problem tanımı | Done | Rehberde girdi/çıktı sözleşmesi, dört RQ ve ölçülebilir değerlendirme protokolü |
| LLM çıktısını animasyon scriptine dönüştürme | Partial | Kullanıcının son talimatıyla ertelendi; LLM veya motor çağrılmadı |
| Gerçek bina etkisi ve sosyal doğruluk | Partial | Sentetik alan karşılaştırması çalıştı; gerçek geometri/bağımsız sosyal etiket ve nedensel deney sağlanmadı |

## Research Findings

`implement-task` ve onun zorunlu `research` skill'i okunup uygulandı; koddan önce [araştırma raporu](../../wifi/research/social-behavior-library-2026-11-02.md) yazıldı ve tamamı değerlendirildi. Sekiz makale tutuldu; üçünde tam metin erişim sınırları açıklandı. Semantic Scholar/arXiv API erişimleri başarısız olduğundan güncel atıf sayıları uydurulmadı.

- **Temel bulgu:** ortak AP, sosyal niyet etiketi değildir; eksik gözlem dağılma değildir. [Swain ve diğerleri](https://link.springer.com/article/10.1140/epjds/s13688-023-00398-2).
- **Temsil:** sınırlı olay sözlüğü ve yapılandırılmış plan, tüm olasılıkları serbest metne dönüştürmekten daha denetlenebilir bir başlangıç sunuyor. Bu uygulama seçimi, [Gen-C](https://arxiv.org/html/2504.01924v4), [Event-Driven Storytelling](https://arxiv.org/html/2507.19232v1) ve [GROVE](https://arxiv.org/html/2606.25504v1) yöntemlerinin incelenmesinden çıkarılmış mühendislik tercihidir; bu sistemlerin replikasyonu değildir.
- **Yerel sınır:** recurrence verisi 2–6 cihazlık gruplar içeriyor. Büyük gruplar için öğrenilmiş destek yok. Kaynak `merging`, iki sosyal grubun birleşmesinin doğrulanmış etiketi değil, roster büyümesi proxy'si.
- **Bağımlılık:** depo Python standard library kullanıyor; bu sürüme paket, servis veya API anahtarı gereksinimi eklenmedi.

## Selected Approach

**Method:** yazılmış davranış kartları + boyut/saat koşullu ampirik proxy tabloları + durum önkoşullarıyla filtrelenen örnekleme + bağımsız plan replay doğrulaması.

**Rationale:** mevcut grafiği değiştirmeden kullanıyor, belirsizliği görünür tutuyor ve içerik üreticisine somut kontrol sağlıyor. Uygunluk, geometri ve zaman bütçeleri seçimden önce uygulanıyor. Sıfır destek durumunda açıkça yazılmış tercihlere dönülüyor; büyük gruplara küçük grup desteği taşınmıyor.

**Alternatives:** bütün roster kombinasyonlarını LLM'e verme (arama uzayı ve tutarlılık maliyeti); VGAE/diffusion eğitimi (bu aşamada gerekli etiket/benchmark ve ek altyapı yok); yalnız serbest metin davranış listesi (uygunluk ve kişi korunumu denetlenemiyor). Seçilen yöntem global optimum veya kalibre edilmiş sosyal olasılık modeli değildir.

## Implementation Details

| File / Module | Change | Reason |
| --- | --- | --- |
| `wifi/implementation/social-behavior-library/catalog.json` | Sekiz davranış kartı | Yeniden kullanım ve açık koşul/etki sözleşmesi |
| `.../evidence.py` | Grafiği doğrula, kesim tarihine göre say, boyut/saat profili ve support/backoff üret | Gözlemle varsayımı ayırma |
| `.../library.py` | Config sözleşmesi, boyut/alan/zaman uygunluğu, kart sorgusu | Content creator girişini somutlaştırma |
| `.../planner.py` | Sınırlı adaylar, üyelik işlemleri, interval planı, replay validator | Kişi korunumu ve eşzamanlı bütçeler |
| `.../behavior_cli.py` | `fit`, `catalog`, `generate`, `validate`, `compare` | Baştan sona tekrarlanabilir kullanım |
| `.../examples/campus.json`, `.../examples/compact.json` | Eş nüfus/schedule, farklı sosyal alan/genişlik | Kontrollü model duyarlılığı örneği |
| `.../test_social_behaviors.py` | 26 davranış testi | Bozuk veri/plan ve sınır durumlarının denetlenmesi |
| `.../README.md` | Kart rehberi, config sözlüğü, yöntem, RQ ve sınırlamalar | Araştırmacı ve içerik üreticisi için kullanılabilir giriş |
| `wifi/README.md`, `wifi/implementation/wifi-group-graph/README.md` | Yeni modüle bağlantı | Mevcut projede bulunabilirlik |

`.../`, bu tabloda `wifi/implementation/social-behavior-library/` anlamındadır. Kaynak CSV, detector kodu, mevcut graph çıktıları ve viewer değiştirilmedi. Çıktı yazımı mevcut dosyaları ezmeyi reddediyor; `output/` mevcut Git ignore kuralında kalıyor.

## Validation

Aşağıdaki komutlar depo kökünden gerçekten çalıştırıldı. İlk yeni test turunda `members` alt dizisinin `membership_change` içinde bulunmasını yanlış hata sayan bir assertion düzeltildi; final tur yeşildir. Üretim kodunda ayrıca ampirik pay/paydanın aynı backoff hücresinden alınması ve geometriye sığan buluşma boyutunun önceden filtrelenmesi test edildi.

| Check | Result | Notes |
| --- | --- | --- |
| `python -m unittest discover -s wifi/implementation/social-behavior-library -p test_social_behaviors.py -v` | Pass | 26 test; sekiz etki, kişi korunumu, geometri, 12/24 saat, gece yarısı, boş pencereler, cutoff, destek dışı boyut, parametre etkisi, tahrifat ve ezmeme |
| `python -m unittest discover -s wifi/implementation/wifi-group-graph -p test_local_graph.py -v` | Pass | Mevcut 5 test; graph detection/export/persistence regresyonu |
| `git diff --check` | Pass | Takipli README değişikliklerinde whitespace hatası yok; yalnız LF/CRLF bilgilendirmesi |
| Tam recurrence grafiği `fit` | Pass | 8.289 node / 7.205 edge; 794 unclassified ve 119 membership_change korunuyor |
| 1 Aralık öncesi `fit` | Pass | 5.360 node / 4.702 edge, 2.929 node dışarıda; boundary filtresi |
| `catalog`, öğlen, 4 katılımcı | Pass | İki bölge × sekiz kart = 16 açıklamalı sonuç; lounge için walking affordance engeli |
| `generate` + ayrı `validate` | Pass | Seed 7; 24 kişi, 24 interval, 124 olay; bütün ana invariantlar geçerli |
| `compare`, iki config × üç seed | Pass | 6 plan üretildi ve her biri replay ile doğrulandı |
| LLM / animasyon / gerçek sosyal doğruluk | Not run | Güncel davranış kapsamı dışında veya gerekli gerçek etiket/geometri sağlanmadı |

Gerçek veri komutları:

```powershell
python wifi/implementation/social-behavior-library/behavior_cli.py fit --output wifi/implementation/social-behavior-library/output/evidence.json
python wifi/implementation/social-behavior-library/behavior_cli.py fit --before 2016-12-01T00:00:00 --output wifi/implementation/social-behavior-library/output/evidence-before-december.json
python wifi/implementation/social-behavior-library/behavior_cli.py catalog --model wifi/implementation/social-behavior-library/output/evidence.json --minute 240 --size 4 --output wifi/implementation/social-behavior-library/output/lunch-context.json
python wifi/implementation/social-behavior-library/behavior_cli.py generate --model wifi/implementation/social-behavior-library/output/evidence.json --seed 7 --output wifi/implementation/social-behavior-library/output/scenario-7.json
python wifi/implementation/social-behavior-library/behavior_cli.py validate --model wifi/implementation/social-behavior-library/output/evidence.json --plan wifi/implementation/social-behavior-library/output/scenario-7.json
python wifi/implementation/social-behavior-library/behavior_cli.py compare --model wifi/implementation/social-behavior-library/output/evidence.json --seeds 7 19 41 --output wifi/implementation/social-behavior-library/output/geometry-comparison-v1.json
```

Bu dosyalar artık mevcut; yeniden üretimde yeni çıktı adı kullanılmalıdır. Final örnek: [scenario-7.json](../../wifi/implementation/social-behavior-library/output/scenario-7.json); karşılaştırma: [geometry-comparison-v1.json](../../wifi/implementation/social-behavior-library/output/geometry-comparison-v1.json).

### Somut örnek sonuç

Seed 7 campus planında **12:00–12:30** aralığında 22 kişi etkinliklere katılıyor: 2 buluşma, 3 birlikte sosyalleşme, 1 katılma, 1 ayrılma olayı; 13 kişi küçük, 9 kişi orta boyutlu olaylarda. Bu, sentetik nüfusta üretilmiş bir planın sonucudur, o saatte gerçekten kampüste olanların tahmini değildir.

| Geometri | Seed | Olay | En yüksek aralık katılımcısı | Katılımcı-dakika |
| --- | ---: | ---: | ---: | ---: |
| Açık sosyal alan | 7 | 124 | 24 | 5515.66 |
| Dar sosyal alan | 7 | 112 | 15 | 4133.91 |
| Açık sosyal alan | 19 | 112 | 24 | 5882.74 |
| Dar sosyal alan | 19 | 114 | 14 | 4452.80 |
| Açık sosyal alan | 41 | 124 | 23 | 6029.45 |
| Dar sosyal alan | 41 | 98 | 13 | 4062.57 |

Dar örnekte `walk_together` ve `merge` genişlik koşulları nedeniyle uygulanamıyor. Olay sayısı tek başına sosyalleşme yoğunluğunu ölçmez: kısa/küçük olaylar arttığında olay sayısı artarken kişi-dakika azalabilir. Tablo üç eş seed'li **mekanik duyarlılık örneğidir**; güven aralığı veya gerçek bina etkisi sonucu değildir.

## Limitations and Follow-ups

- Kütüphane semantiği, süreler, geometri eşikleri ve sosyal role slotları yazılmıştır. Öğrenilenler gözlenmiş boyut/saat/üyelik proxy frekanslarıdır. Semantik rol eğitimi yapılmadı.
- Wi-Fi cihazı kişi değildir. Gerçek nüfus kalibrasyonu ve AP–geometri eşlemesi yok; örnek config tamamen sentetiktir.
- Grup kesitleri bağımlıdır; zaman tabloları gün/hafta değişimini modellemez. `fit --before`, upstream retrospective inference sızıntısını çözmez. Bilimsel tahmin testi için ayrı veri protokolü gerekir.
- Büyük grupların mevcut recurrence verisinde desteği yok. Az örnekli orta sınıfta da yüksek güven iddiası yok.
- Planlayıcı kısıtlı aday örnekler; tüm geçerli planları veya maksimum sosyalleşme kapasitesini bulmaz. Kısa olayın katılımcıları/alanı bütün interval boyunca ayrılır.
- Bölgeler arası hareket, rota, fiziksel formasyon, çarpışma, konuşma içeriği ve animasyon çözülmez. `walk_together` aynı bölge içinde davranış atamasıdır.
- Endüstriyel authoring süresi, insan değerlendirmesi ve gerçek sosyal doğruluk henüz ölçülmedi. Rehberdeki RQ/deney protokolü sonraki bu çalışmayı tanımlar.

Mevcut davranış kütüphanesini kullanmayı engelleyen teknik blok yoktur. Sonraki bilimsel iddialar, gerçek geometri ve bağımsız sosyal/rol etiketleri gerektirir.
