# Grup davranışı çıktı formatı (v4: son tasarım, motif öncelikli)

Bu belge, grup çıkarımının (`groups.py` ve sonraki sürümleri) simülasyon tarafına hangi biçimde veri vereceğini ve bu çıktıyı üretecek algoritmanın aşamalarını tanımlar. Hat bu belgeye göre uygulandı (`segments.py`, `motifs.py`, `group_statistics.py`, `validate.py`); uygulanan kesin şema bölüm 5.1'de. Bölüm 10'daki sorular netleşince ilgili alanlar kesinleşecek. Genel bakış ve görseller: [GROUP_BEHAVIOR_README.md](GROUP_BEHAVIOR_README.md).

## 1. Amaç ve kapsam

- Amacımız gözlenen olayları **yeniden oynatmak değil**. Bu olayların arkasında tekrar eden **grup davranış yapılarını** çıkarmak istiyoruz. Bu yapılar yeni bir ortamda Doruk'un binder'ı tarafından bağlanacak.
- Çıkardığımız şey bir sosyal arkadaşlık ağı değil. **Zaman içinde gerçekleşen grup davranışlarını** çıkarıyoruz.
- İddiamız yalnızca **eş-bulunma (co-presence) istatistiklerini** kapsıyor. AP düzeyinde birlikte görünmek; sohbeti, arkadaşlığı ya da niyeti doğrulamaz.
- **Kapsam kararı:**
  - Makalenin teknik katkısı behavior retargeting ve constrained binding. Yeni bir crowd behavior generation modeli geliştirmek bu katkının dışında kalıyor.
  - Bu yüzden ilk aşamada en sade, veriden öğrenilen ve taşınabilir temsili, yani **grup motiflerini** üretiyoruz.
  - Ayrıştırılmış generative model (`group-model.json`) **ertelendi**. Yalnızca bölüm 8'deki ölçüt sağlanırsa eklenecek.

## 2. Neden motif öncelikli?

Araştırma planı bireysel tarafta motif kullanıyor. Binder da şablonlarla çalışıyor:

- **WI-3:** Bireysel motifler, "slot deseni + mekân tipi" ile anahtarlanan 2–4 duraklı diziler. Her motif için 128'e kadar birlikte örnek saklanıyor ve örnekler bütün vektör olarak yeniden örnekleniyor.
- **WI-5:** Binder şablonlar üzerinde beam search yapıyor. Ardından HiGHS ile bir tamsayılı program çözüyor; bu program "kaynak şablon karışımı" terimini içeriyor. Planda ayrıca "ortak grup olayının üyelerini birlikte ata" maddesi var.

Binder bir dağılımdan sıralı örnekleme yapmıyor. Ampirik şablonlar arasından seçim yapıp onları yeni mekânlara bağlıyor. Grup motifi bu yapıya doğrudan uyuyor: **k rolü olan bir şablon** gibi davranıyor.

| | Motif tabanlı (seçilen) | Generative | Hybrid |
|---|---|---|---|
| Plana uyum | WI-3'ün grup karşılığı: aynı anahtar, aynı ortak örnek mantığı, aynı WI-1 destek eşiği | Planda yok; yeni bir model ve doğrulama yükü getiriyor | Motif kısmı plana uyuyor, model kısmı ek iş |
| Binder'a uyum | Doğrudan: çok rollü şablon | Binder'ın önüne bir örnekleme aşaması gerekiyor; şablon karışımı terimi anlamını kaybediyor | Motif kısmı doğrudan uyuyor |
| Neyi korur? | Mekân sırası, üyelik yapısı ve sürelerin birbiriyle ilişkisi | Tek tek koşullu dağılımlar; diziler arası bağımlılık kayboluyor | İkisini de |
| Neyi yapamaz? | Gözlenmemiş kombinasyon üretemez. Seyrek uzun diziler destek eşiğini geçemez. | – | – |
| Ek iş | Motif madenciliği, oran hesabı, binder'da çok rollü bağlama | Altı bileşen, backoff, örnekleyici, binder'da yeni aşama | İkisinin toplamı |

## 3. Çıktılar

| Dosya | Rolü | Kimlik içerir mi? | Commit | Aşama |
|---|---|---|---|---|
| `group-motifs.json` | **Simülasyon girdisi.** Tekrar eden soyut grup dizileri, üyelik yapısı, oran ve birlikte zamanlama örnekleri | Hayır | Evet | 1 |
| `group-statistics.json` | **Değerlendirme referansı ve birinci derece ablation girdisi.** Group size, lifetime, katılım payı, dizi sıklıkları, motif kapsamı, grup-OD tablosu (`group_od`) | Hayır | Evet | 1 |
| `group-instances.jsonl.gz` | **Yalnızca yerel analiz ve değerlendirme.** Gerçek veriden çıkarılan ayrıntılı olaylar. Simülasyon girdisi değil. | Anonim numara, ama gerçek kişilere ait | Hayır | 1 |
| `group-model.json` | Formation, size, dwell, transition, membership ve after-group dağılımları | Hayır | Evet | **Ertelendi** (bölüm 8) |

## 4. Mevcut arayüzler

| Arayüz | Nerede | Birim | İlişki |
|---|---|---|---|
| Bireysel motif `empirical_movement_pattern` | `social-behavior-library/social_behaviors/pattern_assets.py` | dakika | Grup motifi aynı sözleşmeyi izler: slotlar, ortak örnekler, saat ve gün histogramları, destek bilgisi, kaynak bilgisi, sınırlamalar. |
| Sahne programı `stays` (`agent_id, region_id, planned_start_s, stay_s`) | `crowd_simulation/retarget/README.md` | saniye, Pazartesi 00:00 = 0 | Binder'ın bağladığı grup motifleri bu satırlara açılır. |
| Eski sosyal kütüphane `fit_graph` | `social_behaviors/evidence.py` | 2 saatlik dilim | Grup motifi bunun yerine geçer. `groups.as_found` geriye uyumluluk için eski şemayı üretmeye devam eder. |
| Grup binder'ı (G2) | `crowd_simulation/retarget/group_binding.py` | dakika, 30 dk pencere | Eski dedektörlerin olaylarını (`events-<hafta>.jsonl`: roster, pencere, `anchor_place`) alıp kaynak günün kadrosunu kopyalıyor; üyeleri ortak bölgeye bağlıyor. Grup motifi okumuyor. WI-5'in çok rollü bağlaması için girdi biçimi netleştirilmeli. |

## 5. `group-motifs.json`

Mekânlar yer tablosundaki **işlev tipiyle** verilir: `classroom`, `library`, `cafe`, `office`, `residence`, `circulation`, `unknown`. Motiflerde AP adı, oda kodu, cihaz kimliği ya da bireysel motif kimliği yer almaz.

**Motif anahtarı** dört bileşenden oluşur:
- slot deseni (`L0 → L1 → L0` gibi tekrar eden mekânlar korunur);
- her slotun mekân tipi;
- segment başına **tam** grup boyutu dizisi;
- üyelik olayları dizisi.

Uzunluk 1–4 segment arasındadır. Tek segmentli motifler de vardır, çünkü birlikte gelip kafede oturup birlikte gitmek de bir grup davranışıdır.

```json
{
  "schema_version": 1,
  "kind": "empirical_group_motif",
  "id": "gmotif-3f9a0c1d2e4b5a69",
  "key": {
    "slots": ["L0", "L1", "L2"],
    "place_types": ["classroom", "cafe", "library"],
    "sizes": [3, 3, 2],
    "events": ["form:arrive_together", "move_together", "leave", "move_together", "end"]
  },
  "roles": ["m0", "m1", "m2"],
  "segments": [
    {"slot": "L0", "place_type": "classroom", "label": "scheduled", "present": ["m0", "m1", "m2"]},
    {"slot": "L1", "place_type": "cafe", "label": "coordinated", "present": ["m0", "m1", "m2"]},
    {"slot": "L2", "place_type": "library", "label": "coordinated", "present": ["m0", "m1"]}
  ],
  "membership": [
    {"type": "leave", "after_segment": 1, "roles": ["m2"]}
  ],
  "member_context": {
    "before": {"m0": "same_as_group", "m1": "same_as_group", "m2": "same_as_group"},
    "after_type_histogram": {"m2": {"residence": 4, "unknown": 6, "classroom": 2}}
  },
  "context": {
    "starts_after": "scheduled_event_end",
    "start_hour_histogram": {"12": 14, "13": 9, "15": 6},
    "weekday_histogram": {"0": 7, "1": 8, "2": 5, "3": 6, "4": 3}
  },
  "rate": {
    "per_100_device_hours": 0.0,
    "exposure": {"place_type": "classroom", "hour_band": "12-15", "day_type": "weekday",
                 "device_hours": 0},
    "observed_formations": 0
  },
  "samples": [
    {"start_minute_of_week": 2160, "segment_minutes": [70, 35, 60],
     "leave_minute": [null, 30, null], "gap_minutes": [5, 10],
     "censor": {"start": false, "segments": [false, false, true]}}
  ],
  "support": {"occurrences": 29, "distinct_rosters": 23, "distinct_devices": 61, "distinct_dates": 9},
  "timing": {"units": "minutes", "resolution_minutes": 10,
             "meaning": "observed_AP_co_association_proxy",
             "sampling": "whole vectors; at most 128 per motif; one per roster-day"},
  "provenance": {"detector": "groups.py", "variant": "v4", "train_weeks": ["2016-10-24", "2016-10-31"],
                 "place_map_sha256": "…", "code_sha256": "…"},
  "limitations": [
    "Co-presence at AP level; social interaction is not verified.",
    "Logging was polled about every 10 minutes; sub-10-minute timing is not signal.",
    "Censored segments are lower bounds; unobserved ends are not dissolutions.",
    "Location binding and travel times in a new environment are authored by the binder."
  ]
}
```

| Alan | Anlamı |
|---|---|
| `roles` | Olay içi anonim üye rolleri. Kişi kimliği değildir. |
| `segments[].present` | O segmentte hangi rollerin bulunduğu. Grup boyutu buradan okunur. |
| `segments[].label` | `scheduled` ya da `coordinated` (bölüm 7.5). |
| `membership` | `join`, `leave`, `split`, `merge`. Zamanlamaları örneklerde (`leave_minute`) tutulur. |
| `member_context` | Üyelerin gruptan önce nereden geldiği ve gruptan ayrılınca hangi mekân tipine gittiği. Bireysel motif kimliği değil, yalnızca mekân tipi bağlamıdır (bölüm 9). |
| `rate` | Hedef ortamda kaç örnek bağlanacağının dayanağı (bölüm 7.1). |
| `samples` | Bütün vektör olarak saklanan birlikte zamanlama örnekleri: başlangıç zamanı, segment süreleri, ayrılma anı, segmentler arası boşluk ve sansür bayrakları. Binder bir örneği bir bütün olarak seçer. Böylece süreler, boyut ve başlangıç zamanı arasındaki ilişki korunur. |
| `support` | Destek eşiği WI-1 ile aynıdır: en az 20 roster-gün, 5 farklı cihaz ve 3 farklı gün. Bu eşiği geçmeyen motifler dışa aktarılmaz. |

### 5.1 Uygulanan şema (motif şeması 2)

`motifs.py`'nin ürettiği motif, yukarıdaki örnekten şu noktalarda ayrılıyor (kesin hâli budur):

- **Roller ve bulunma (`segments[].present`).** Her pencerede roller bulunma desenine göre kanonik sıralanır (önce erken bulunanlar). Aynı desene sahip roller birbirinin yerine geçebilir; böylece bir motifin bütün örneklerinde "ayrılan" hep aynı rol olur (ör. `r2`).
- **Üyelik olayları (`membership`).** `{"type": "leave" | "join" | "move_together", "between_segments": [k-1, k], "roles": [...]}`. Bulunma listelerinden türetilir; boyut, roller ve olaylar tanım gereği tutarlıdır. Segment ortasında olup bulunmayı değiştirmeyen ham ayrılma/katılma olayları kullanılmaz, yalnız sayılır.
- **İki anahtar modu.** `detailed`: slotlar, mekân tipleri, bulunma, boyutlar ve olay dizisi (başlangıç ve bitiş işaretleri dahil). `structural`: yalnız slotlar, mekân tipleri ve bulunma; başlangıç (`form:meet`, `form:arrive_together`, `form:unobserved`, `continuing`) ve bitiş işaretleri motifte histogram olarak (`start_markers`, `end_markers`) tutulur.
- **İki oran (`rates`).** Aynı payda (ilk mekân tipinde, aynı saat bandı ve gün tipinde tüm cihazların cihaz-saati), iki pay:
  - `formation`: bu motifle **başlayan** ve oluşumu gözlenmiş grup sayısı. Motif hiç bir grubun başlangıcı değilse `null`.
  - `occurrence`: başlangıcı gözlenmiş bütün görülmeler, uzun grupların içindekiler dahil.
  Binder "kaç grup oluşturayım" için `formation`, "bu yapı ne sıklıkla görülüyor" için `occurrence` kullanır.
- **Varsayılan anahtar `structural`.** Ayrıntılı anahtar aynı yapıyı başlangıç/bitiş türlerine bölüp uzun motifleri destek eşiğinin altına itiyor (held-out çok segment kapsaması 0,70'e karşı 0,93).
- **Destek** `observed_formations` alanını da içerir.

## 6. `group-statistics.json`

Değerlendirme referansıdır. Gerçek ve simüle edilen tarafta **aynı detector** ile aynı biçimde hesaplanır. Simüle edilen tarafın zinciri: `stays` → sentetik Wi-Fi oturumları (10 dk loglama dahil) → `groups.py`.

| İstatistik | Tanım |
|---|---|
| `size_at_formation` | Oluşumu gözlenmiş grupların ilk boyut dağılımı (tam sayı, 6+ ayrı) |
| `lifetime` | Kaplan–Meier ile sansürlü ömür çeyreklikleri |
| `formation_rate` | Mekân tipi × saat bandı × gün tipi başına, 100 cihaz-saat başına oluşum |
| `participation` | Mekân tipi × saat bandı başına, bulunan cihaz-saatin grup içinde geçen payı |
| `transitions` | Gruplar ayrılınca birlikte gidilen mekân tipi, dağılma ve gözlenmemiş son dağılımı |
| `membership_change` | Riskteki üye-saat başına ayrılma ve katılma (bölüm 7.2) |
| `sequence_frequencies` | Motif anahtarlarının sıklık dağılımı. Gerçek ve simüle edilen taraf arasında JSD ile karşılaştırılır. |
| `motif_coverage` | Kapsama, ayrı ayrı: herhangi bir pencere, tek segmentli, çok segmentli (≥ 2 segmentli olaylarda) ve olayın tamamı (`full_sequence`). Tek segmentli motifler neredeyse her şeyi kapsadığı için karar ölçütü çok segmentli ve tam dizi kapsamasıdır. |
| `class_shares` | Episode'ların pasif / programlı / koordineli payları (denetim için) |
| `group_od` | Grup düzeyinde köken-hedef tablosu (6.1) |

Her metrik hafta-hafta değişkenliğine bölünerek okunur (E1'deki normalleştirme).

### 6.1 `group_od`: grup düzeyinde köken-hedef tablosu

CrowdMirage tipi akış matrisleri "sınıftan kafeye 40 kişi gitti" der, ama bu kişilerin kaç grup hâlinde gittiğini söylemez. `group_od` bu boşluğu doldurur. Kaynağı grup olaylarının **ardışık iki segmentidir**, yani motiflerin birinci dereceden özetidir. Ayrı bir model değildir.

```json
{
  "origin_type": "classroom",
  "destination_type": "cafe",
  "context": {"hour_band": "12-15", "day_type": "weekday", "after_scheduled_event": true},
  "group_size": {"2": 0.0, "3": 0.0, "4": 0.0, "5": 0.0, "6+": 0.0},
  "shared_dwell_minutes": {"p25": 0, "median": 0, "p75": 0, "censored_share": 0.0},
  "continuation": {"moves_on_together": 0.0, "dissolves": 0.0, "unobserved_end": 0.0},
  "rate_per_100_device_hours": 0.0,
  "support": {"transitions": 0, "distinct_rosters": 0, "distinct_dates": 0}
}
```

İki kullanımı vardır:
1. **Değerlendirme:** Gerçek ve simüle edilen taraf arasında grup boyutuna ayrılmış akışlar karşılaştırılır.
2. **Birinci derece ablation:** Bu tablodan zincir örneklenerek, motifsiz ve grup-farkındalıklı bir sahne üretilir (bölüm 12).

Alanlar:
- `group_size` köken segmentinden çıkan grubun **tam** boyutudur.
- `continuation` hedef segmentten sonra ne olduğunu verir. Gözlenmeyen son, dağılma sayılmaz.
- Destek eşiği motiflerle aynıdır.

## 7. Tanımlar

### 7.1 Oluşma maruziyeti (formation exposure)

- **Pay:** Motifin, belirli bir bağlamda (mekân tipi × saat bandı × gün tipi, ilk segmentin mekânı ve başlangıç zamanı) **oluşumu gözlenmiş** örneklerinin sayısı.
- **Payda:** Aynı bağlamda **tüm** cihazların bulunma süresi (cihaz-saat). Gruplanmamış cihazlar da dahildir. Kaynak, `episodes.py`'nin yazdığı doluluk tablosudur.
- **Paydadan düşülenler:** Oluşumun gözlenemeyeceği zamanlar; yani hafta kenarı ve cihazın görünmediği aralıklar.
- **Hedef ortama aktarım:** Beklenen örnek sayısı = oran × hedef sahnedeki aynı bağlamın ajan-saati.
- **Uygulama:** `groups.py --exposure` haftalık maruziyeti mekân tipi × gün tipi × saat olarak yazar; `motifs.py --exposure` bunları saat bantlarına (a-priori 00–06, 06–09, 09–12, 12–15, 15–18, 18–24) toplayıp her motifin `rate` alanını üretir.
- **Cihaz ile kişi farkı:** Cihaz-saat kişi-saat değildir. Tutarlılık, simüle edilen tarafın da sentetik log üzerinden ölçülmesiyle sağlanır.

### 7.2 Üyelik riski (hazard) paydası

- **Payda:** Riskteki üye-saat. Grubun var ve gözlenebilir olduğu sürede her üyenin grupta geçirdiği zaman. Sansürden sonraki süre ve üyenin görünmediği aralıklar çıkarılır.
- **Motiflerde:** Ayrı bir risk parametresi **yoktur**. Kimin ayrıldığı motifin yapısında, ne zaman ayrıldığı örneklerde durur.
- **Nerede kullanılır:** Risk yalnızca `group-statistics.json`'da (`membership_change`) değerlendirme için ve ileride model eklenirse kullanılır.

### 7.3 Sansür

| Tür | Ne zaman | Nasıl ele alınır |
|---|---|---|
| Sol | Oluşum gözlenmemiş: grup hafta başında ya da bir görünmezlik aralığından sonra ilk kez görülüyor | Oluşma oranına sayılmaz. Örnek, `censor.start = true` ile motif örneklerinde kalabilir. |
| Sağ | Son gözlenmemiş: hafta kenarı ya da üyelerin görünmez olması | "Dağılma" sayılmaz. Segment süresi alt sınırdır. İstatistiklerde Kaplan–Meier ile ele alınır. |
| Aralık | 10 dakikalık loglama | 10 dakikanın altındaki zamanlama sinyal sayılmaz. Örnekler 10 dakika çözünürlüğünde tutulur. |

Her örnek, her segment için kendi sansür bayrağını taşır (WI-3 ile aynı).

### 7.4 Tam grup boyutu

- **Anahtarda:** Boyut, motif anahtarında **tam sayı dizisi** olarak yer alır (örneğin 3, 3, 2). Bant kullanılmaz. 6 ve üstü tek anahtarda toplanır; tam boyut örneklerde saklanır.
- **Örneklemede:** Boyut ayrıca örneklenmez. Motif ve örnek birlikte seçilir. Böylece boyut ile süre ve zaman ilişkisi korunur.

### 7.5 Programlı ve koordineli ayrımı

Etiket episode düzeyinde değil, **grup segmenti** düzeyinde verilir:

| Etiket | Kural |
|---|---|
| `scheduled` | Segment bir cohort etkinliğinin yeri ve zamanı içinde; bütün üyeler o etkinliğin katılımcısı; etkinlik dışında koordinasyon kanıtı yok. |
| `coordinated` | Etkinlik dışında koordinasyon kanıtı var. Kanıt olarak sayılanlar: aynı yerden birlikte gelme, aynı yere birlikte gitme, kalabalığa göre anlamlı birlikte hareket ya da farklı yer veya zamanlarda tekrar eden birliktelik. |
| Karışık | Aynı dersteki arkadaşlar birlikte kafeye gidiyor: ders segmenti `scheduled`, kafe segmenti `coordinated`. Motifin bağlamı `starts_after: scheduled_event_end` olur. |
| Grup olarak sayılmayanlar | Kalabalık akışı içindeki tek bir ortak geçiş tek başına koordinasyon sayılmaz. Koordinasyon kanıtı olmayan uzun birlikte kalış (`passive`) grup motifi üretmez; yalnızca `class_shares`'te sayılır. |

**Kapsam kuralı:** En az bir `coordinated` segmenti olmayan motif dışa aktarılmaz. Yalnızca programlı toplu hareket, timetable (B4) ile zaten üretilebiliyor.

Bu kuralın açıkça yazılması şart. v0-A sonucu, mevcut cohort indiriminin ölçülebilir bir iş yapmadığını gösterdi.

## 8. Generative modeli ekleme ölçütü

Model, aşağıdaki durumlardan biri **ölçülürse** eklenir:

1. **Kapsama düşük:** Held-out haftada **çok segmentli** ya da **tam dizi** kapsaması %70'in altında kalıyor. (Herhangi-pencere kapsaması ölçüt değildir: tek segmentli motifler onu ~%99'a taşıyor.)
2. **Dağılım farkı büyük:** Yalnızca motiflerle yapılan simülasyonda group-size ya da lifetime W1, hafta-hafta gürültü tabanının üstünde kalıyor.

Model eklenirse bile motiflerin yerine geçmez. Motiflerle temsil edilemeyen kısmı tamamlar (hybrid). O zamana kadar birinci dereceden temsilin karşılaştırması, `group_od` zinciriyle yapılır (bölüm 12). Bu yüzden tam model yazmadan da "motif mi, transition mı?" sorusu deneysel olarak cevaplanabilir. Eşik değerleri (%70, gürültü tabanı) a-priori önerilerdir ve deneyden önce sabitlenmelidir.

## 9. Araştırma planıyla açık bir çelişki

Planın WI-3 bölümü (`behaviour-retargeting-todo.md`, satır 73) her grup olayına "roster, zaman penceresi, anchor mekânı ve **üyelerin motif referansları**" eklenmesini istiyor. Bizim tercihimiz belirli bireysel motif kimliklerine bağlanmamak.

Önerilen ara çözüm:
- Grup motifi yalnızca üyelerin gruptan önceki ve sonraki **mekân tipi bağlamını** tutar (`member_context`).
- Hangi bireysel motifin seçileceğine binder karar verir. Binder, grup segmentiyle örtüşen bir slotu olan motiflerden seçer.

Bu ayrım netleştirilmeli.

## 10. Doruk ile netleştirilecekler

1. **Çok rollü bağlama:** G2 bir kadroyu ortak bölgeye bağlayabiliyor. Bir grup motifinin k rolünü (kaynak kadro yerine) seçilen ajanlara ve slotlarını bölgelere bağlayacak biçimde genişletilebilir mi?
2. **Mekân düzeyi:** Binder tip mi, bölge mi alıyor? Plan 42 bölge diyor; bizim tablo oda düzeyinde 603 mekân.
3. **Bireysel motif bağı:** Bölüm 9'daki ara çözüm binder'a uyuyor mu? Grup motifi, üyelerin o zaman dilimindeki bireysel programını devralıyor mu?
4. **Oran ve şablon karışımı:** Tamsayılı programdaki "kaynak şablon karışımı" terimi grup motiflerinin oranlarını da kapsayabilir mi?
5. **Birimler ve saat bantları:** Motiflerde dakika, `stays`'te saniye kullanılıyor. Saat bantları bireysel motiflerle aynı olmalı.
6. **Sentetik log:** `stays` → Wi-Fi oturum dönüşümü (10 dk loglama dahil) kimde? İki tarafta aynı detector'ın çalışması buna bağlı.

## 11. Bilinen riskler

- **Model, detector kadar iyi.** v0 gerçek veride fazla cömert (cihaz başına yaklaşık 37 companion). Gerçek haftada güçlü koordinasyon kanıtı olan episode'lar yalnızca yaklaşık %12. Sınıflandırma (v4) yapılmadan çıkarılan motifler şişkin olur.
- **Seyreklik.** Uzun motifler destek eşiğini geçemeyebilir. Bu durum çok segmentli ve tam dizi kapsamasıyla izlenir; ayrıntılı anahtar seyrekse yapısal anahtar kullanılır.
- **10 dakikalık loglama.** Oluşma biçimi ve eşzamanlılık kaba ölçülüyor.
- **Mekân tipi tablosu.** Taşınabilirlik tiplerin doğruluğuna bağlı. Sabancı'da 164 AP `unknown`.

## 12. Algoritma aşamaları

Var olan aşamalar korunur. v0 değişmez; yeni sınıflandırma ayrı bir varyanttır (v4).

| Aşama | Ne yapar | Çıktı | Durum |
|---|---|---|---|
| **A. Episode'lar** | `episodes.py`: çift birliktelikleri, geliş ve gidiş bağlamı, doluluk tablosu | episode'lar, doluluk | Var |
| **B. Sınıflandırma (v4)** | Her episode'u `passive`, `scheduled` ya da `coordinated` olarak etiketler. Koordinasyon kanıtı kalabalığa göre ölçülür: kalabalık bir akıştaki tek ortak geçiş yetmez. Tekrar bonusu yalnızca farklı yer veya zamanlardaki birlikteliklere verilir. | etiketli episode'lar | **Yeni, ilk iş** |
| **C. Grup kurma ve izleme** | `groups.py`'deki yoğunluk kuralı ve Jaccard izleme. Girdi, yalnızca koordinasyon kanıtı olan çiftler. | grup izleri | Var, girdisi değişiyor |
| **D. Segmentleme** | Her izi mekân segmentlerine böler: roller, tam boyut, üyelik olayları, sansür bayrakları. Segment etiketi bölüm 7.5'e göre verilir. | segmentli olaylar → `group-instances` | Yeni |
| **E. Motif madenciliği** | 1–4 segmentlik pencereler alınır ve motif anahtarı çıkarılır. Kurallar: en az bir `coordinated` segment, WI-1 destek eşiği, roster-gün başına bir örnek, motif başına en fazla 128 örnek. | `group-motifs.json` | Yeni |
| **F. Oran** | Oluşumu gözlenmiş örnekler / aynı bağlamdaki tüm cihaz-saat (bölüm 7.1) | motiflerde `rate` | Yeni |
| **G. İstatistikler** | Bölüm 6'daki istatistikler, `group_od` ve motif kapsaması | `group-statistics.json` | Yeni |
| **H. Doğrulama** | Aşağıdaki üç kontrol | rapor | Kısmen var |

H aşamasındaki kontroller:
1. **Planted benchmark:** v4, v0 ile karşılaştırılır. Esnek arkadaşlar bulunmalı; kafe yabancıları ve ders yabancıları gruplanmamalı. Kabul hacmi raporlanır.
2. **Gerçek hafta sağlık kontrolü:** Sınıf payları, kabul hacmi ve cihaz başına companion sayısı (yalnızca tanı amaçlı, çıktı değil).
3. **Held-out hafta:** Motif kapsaması ve dizi sıklıklarının kararlılığı. Bu, E2'deki motif kararlılık eğrisinin grup karşılığıdır.

**Sıra:** B → H.1 ve H.2 → C–G → H.3. B tutmazsa sonraki her aşama şişkin veri üzerinde çalışır.

## 13. Sonraki deney: grup ablation'ı (E1 kapsamında, şimdi değil)

Aynı sahne, aynı bireysel motifler ve aynı binder ile üç koşul üretilir:

| Koşul | Grup bilgisi |
|---|---|
| Grupsuz | Yok. Yalnızca bireysel motifler. |
| Grup-OD zinciri | Birinci dereceden temsil: `group_od`'den köken → hedef → devam zinciri örneklenir. |
| Grup motifleri | Önerilen temsil: `group-motifs.json`. |

Karşılaştırma metrikleri: sequence JSD, group-size W1, lifetime W1, grup boyutuna ayrılmış OD farkı ve bireysel metrikler (motif-shape, dwell, occupancy). Hepsi hafta-hafta gürültü tabanına bölünerek okunur.

Beklenen okuma:
- Grupsuz ile grup koşulları arasındaki fark, grup bilgisinin simülasyona katkısını gösterir.
- Grup-OD zinciri ile motifler arasındaki fark, uzun grup dizilerini korumanın değerini gösterir. Fark gürültü tabanının altındaysa birinci dereceden temsil yeterlidir.
