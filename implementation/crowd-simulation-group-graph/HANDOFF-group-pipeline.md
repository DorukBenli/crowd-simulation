# Grup davranışı çıkarımı: aktarım notu

Hazırlanış: 9 Aralık 2026 (son güncelleme aynı gün: v4 ailesi, A–H aşamalarının hepsi, geçici motif kütüphanesi). Kod `group-behavior-motifs` branch'inde. Üretilen dosyalar (`output/`) yerel kalıyor ve git'e girmiyor.

## 1. Ne yapıyoruz, neden?

Eski iki grup dedektörü (`build_graph.py` = hareket, `recurrence_graph.py` = tekrarlanan birliktelik) **değiştirilmedi**. Baseline olarak duruyorlar. Planted benchmark iki sorun gösterdi:

- **Tekrarlanan birliktelik dedektörü** bütün güne bakan bir benzerlik ölçüyor. Yerel ve tekrarlanan grupları reddediyor: yapay grupların en yüksek skoru 0,178, eşik 0,5. Buna karşın aynı dersi alan yabancı çiftlerin yaklaşık %2'sini kabul ediyor.
- **Hareket dedektörü** birlikte yürüyen grupları buluyor. Ama gürültü altında çöküyor ve tek başına duran grupları kaçırıyor.

Yeni pipeline bütün günün benzerliğini ölçmüyor. Grupların günün belirli bölümlerinde nasıl oluştuğunu, birlikte hareket ettiğini ve dağıldığını çıkarıyor. Çıktısı kişi kişi bir tekrar oynatma değil, simülasyon için grup olayları ve dağılımlar. Etiketler sadece Wi-Fi'nin destekleyebildiği şeylerle sınırlı: `co_dwelling` (birlikte bulunma) ve `co_movement` (birlikte yer değiştirme). Sosyal ilişki ya da niyet iddiası yok. Bu, makale taslağındaki 4.5'teki "sadece co-presence istatistiklerini üretiyoruz" ifadesiyle uyumlu.

Bütün eşikler elle ve önceden belirlendi. Öğrenen bir model yok. Ayarlama sadece eğitim haftalarında yapıldı. 14 ve 21 Kasım test haftalarına dokunulmadı.

Aşamalar:

```
A  episodes.py   çift birliktelik bölümleri (episode), censoring, geliş/ayrılış, önceki/sonraki yer
   cohorts.py    kalış → ortak etkinlik → haftalık anchor → cohort
B  groups.py     (v4) her episode'a etiket: coordinated / scheduled / passive
C  groups.py     5 dakikalık grup kurma → izleme (v4'te yalnız coordinated episode'lardan)
D  segments.py   grup izi → mekân segmentleri, roller, üyelik olayları, sansür  → group-instances (yerel)
E  motifs.py     segmentlerden tekrar eden grup motifleri                        → group-motifs.json
F  groups.py --exposure + motifs.py --exposure: motif oranı (gözlenen başlangıç / cihaz-saat)
G  group_statistics.py  değerlendirme istatistikleri ve group_od                → group-statistics.json
H  validate.py   planted özeti, gerçek hafta sağlık kontrolü, birini-dışarıda-bırak held-out
   place_map.py  AP → mekân tablosu (mekâna özgü tek girdi)
```

Çıktının biçimi ve tasarım gerekçeleri ayrı bir belgede: [GROUP_OUTPUT_FORMAT.md](GROUP_OUTPUT_FORMAT.md) (v4, son tasarım). Kısaca: amaç gözlenen olayları yeniden oynatmak değil, arkalarındaki tekrar eden grup davranış yapılarını çıkarmak. Simülasyon girdisi `group-motifs.json`; `group-statistics.json` değerlendirme referansı; `group-instances` yalnızca yerel. Tam generative model (`group-model.json`) ertelendi; yalnızca motif kapsaması %70'in altında kalırsa ya da W1 gürültü tabanını aşarsa eklenecek. Kapsam gerekçesi: makalenin katkısı retargeting ve constrained binding, yeni bir davranış üretim modeli değil.

## 2. Önce bilinmesi gerekenler (veri)

1. **Saat düzeltmesi** (commit `517e8a7`, `profile_sessions.py`). İngilizce AM/PM satırları (19 Ekim 2016'dan itibaren) **ABD Pasifik saati** ile kaydedilmiş. Bunlar Europe/Istanbul saatine çevriliyor: yaz saatinde 10, kışın 11 saat fark var; `zoneinfo` bunu otomatik hallediyor. Türkçe ÖÖ/ÖS satırları zaten kampüs saatinde. **Bu düzeltme olmadan gerçek veriyle yapılan her E1 sonucu (özellikle occupancy W1 ve B4) saatler kaymış veriyle çalışır.** Veri seti raporundaki saatlik grafikler de bu kaymayı gösteriyor: binalar gece 1–2'de en dolu görünüyor.
2. **CSV sadece mobil cihazları içeriyor.** Ham verinin `os` alanında Windows, Linux gibi değerler var. Bizim 6 sütunlu dosya iOS ve Android'e filtrelenmiş. iPad de iOS olduğu için tabletler veride var, laptop'lar yok. Plan ve taslaktaki "telefon + laptop" varsayımı (WI-2) bu veri için geçerli değil; olası kopyalar telefon + tablet. Orijinal pipeline ve plandaki sayılar (9.036.763 satır, 68.114 cihaz, 613 AP) da bu filtrelenmiş dosyadan.
3. **`device_id` = anonimleştirilmiş MAC** (Orman vd. 2021, J. Stat. Mech.). Yaklaşık %8 kimlik dönem içinde iOS ile Android arasında değişiyor ve iki OS'lu oturumlar zamanda hiç çakışmıyor. Yani `os` gürültülü bir parmak izi etiketi, donanım bilgisi olarak kullanılmamalı.
4. **Loglama 10 dakikada bir.** Oturum sürelerinin büyük kısmı 10 dakikanın katı (+0/1 dk). 10 dakikadan kısa oturum neredeyse yok. Kod eski `BIN = 5`'i devraldı (`build_graph.py`). 10 dakikanın altındaki farklar (geliş/ayrılış farkı, aynı bin'de handoff) sensörün çözünürlüğünün altında.
5. **Karaköy AP'leri kapsam dışı.** Şehir merkezindeki bina. Eşleme tablosunda `excluded` olarak işaretli ve okunurken atılıyor.

## 3. Yeni dosyalar

### `place_map.py`: AP → mekân tablosu

**Ne işe yarar:** Mekâna özgü bilgiyi koddan ayırıyor. Algoritmalar AP adlarının nasıl yazıldığına bağlı olmasın diye bu bilgi bir CSV tablosunda duruyor. Yeni bir mekân (UPC, IIIT, başka kampüs) kendi tablosunu verir.

- Tablo sütunları: `ap_name, place_id, place_type, label, rule, source_type`
  - Aynı `place_id`'yi taşıyan AP'ler tek mekân sayılır (iki AP'li bir amfi gibi).
  - `place_type` planın sınıflarını kullanır: `classroom, library, cafe, office, residence, circulation, unknown`, ayrıca `excluded`.
  - Tabloda olmayan AP kendi mekânı sayılır ve tipi `unknown` olur.
- `propose(ap_names)`: Sabancı için ilk tabloyu router adlarından önerir. Ayrıştırma `social_behaviors.campus_places.parse_ap_name` ile yapılıyor. Sadece oda kodundan sonra yalnızca numara ya da MAC farkı olan AP'ler birleşir (`FASS_G062_1`, `FASS_G062_2` → `fass-g062`). Oda kodu olmayanlar ayrı kalır (`SGM_27:ec` ve `SGM_28:9e` birleşmez). Karaköy `excluded` olur.
- `read(path)`, `write(path, rows)`, `own_place(name)`, `drop_excluded(by_week, table)`
- Sabancı sonucu: 613 AP → 603 mekân. Sadece 9 mekânda birden fazla AP var. 13 Karaköy AP'si hariç. 164 AP'nin tipi `unknown`; bunların 99'u ofis mi derslik mi olduğu adından anlaşılmayan "room" tipinde ve plan WI-4'e göre elle doğrulanmalı.
- Kullanım:
  `python3 implementation/crowd-simulation-group-graph/place_map.py --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --output output/group-trial/place-map-sabanci.csv`
- İlgili dosya: `router_names_detaylı.csv` 525 AP'yi 17 bölgeye eşliyor. Bu bölgeler AP adlarının `@` sonrasındaki takma adla aynı; tabloya `building` sütunu olarak girdi.

**Güncelleme (bina, bölge, tip önerileri):** Tabloya üç sütun eklendi: `type_source`, `zone`, `building`. Eski tablolar yüklenmeye devam ediyor (bölge ve bina = `place_id`). Eski tablo `output/group-trial/place-map-sabanci-v1.csv` olarak saklandı.

| Ne | Kural (Sabancı önerisi; tabloda, kodda değil) |
|---|---|
| `building` | AP adındaki `@` sonrası takma ad; `-` ise aynı önekli AP'lerin en sık takma adı. 19 bina. |
| `zone` | İçinde yer değiştirmenin "başka mekâna gitmek" sayılmadığı alan: yurtta blok × kat (`Yurt-B3-1-residence`), kütüphanede kat, binanın koridor/açık alanları tek bölge, ofis ve tipi bilinmeyen odalar bina × kat; derslik ve kafe kendi mekânı. 603 mekân → 206 bölge. |
| İsimden tip (`name_token`) | `parse_ap_name`'in bıraktığı 26 AP: IT/hizmet/depo/banka/öğrenci birliği → `office`; `IC_7/24`, `Kut_20..` → `library`; `Simacafe` → `cafe`; balkon, yeşil alan, çardak → `circulation`. |
| Kullanımdan tip önerisi (`usage`) | Oda kodlu ve hâlâ `unknown` AP'ler için, eğitim haftası verisinden: en az 2 tekrar eden programlı etkinlik (anchor) → `classroom`; hafta içi 09–18 ortanca doluluk ≤ 4 ve en az 4 gün kullanım → `office`. 35 AP (34 ofis, 1 derslik). **Elle doğrulanmalı.** |
| Sonuç | `unknown` 154 → 93. Kalanlar büyük ölçüde LC (dil merkezi), SNM, SGM, FENS G/L odaları: ne düzenli etkinlik ne küçük sabit doluluk var. Derslik/ofis ayrımı için oda listesi (ders programı odaları) gerekiyor; `DersSaatleri.txt` yalnız saatleri içeriyor. |

Kullanım: `place_map.py --input <csv> --output output/group-trial/place-map-sabanci.csv --anchors output/group-trial/anchors-2016-11-07.json.gz --occupancy output/group-trial/occupancy-2016-11-07.json.gz`

Segmentleme artık `groups.py --segment-level place|zone|building` ile seçilebiliyor; cohort ve episode aşamaları oda düzeyinde kalıyor (bölge düzeyinde aynı kattaki farklı dersler tek etkinlik görünürdü).

### `cohorts.py`: ortak etkinlikler, anchor'lar, cohort'lar (2. aşama)

**Ne işe yarar:** Birlikteliğin ortak bir programdan (ders gibi) mi yoksa arkadaşlıktan mı geldiğini ayırt etmek için tekrarlanan programlı etkinlikleri ve katılımcılarını (cohort) buluyor. Varsayılan olarak hedef hafta ve önceki 2 hafta okunuyor.

Kurallar (sabit):

| Adım | Kural |
|---|---|
| Kalış | Bir cihaz aynı mekânda en az 30 dk (`MIN_STAY_BINS = 6`). En fazla 2 bin'lik bilinmeyen boşluk köprüleniyor. |
| Etkinlik (tek hafta) | Aynı mekân ve gün, en az 8 kalış (`MIN_EVENT_SIZE`), başlangıçları ve bitişleri ±15 dk içinde (`SYNC_BINS = 3`). Bu çekirdeğin ortanca başlangıç/bitişi etkinlik aralığını belirliyor. Aralığın en az yarısında orada olan herkes, geç gelenler dahil, katılımcı sayılıyor (`ATTEND_SHARE`). Yani eşzamanlılık sadece etkinliği tanımlamak için kullanılıyor, katılımcı olmak için şart değil. |
| Anchor | Farklı haftalarda aynı mekân ve haftanın günü, başlangıcı ±15 dk içinde (`MATCH_START_BINS`), katılımcıların örtüşme katsayısı en az 0,3 (`MIN_MEMBER_OVERLAP`) ve en az 2 haftada görülmüş. |
| Birleştirme | Aynı mekân ve gündeki iki anchor'da kısa olanın en az %80'i uzunun içindeyse (`NEST_SHARE`) ve cohort'ların örtüşmesi en az 0,5 ise (`MERGE_OVERLAP`) tek anchor sayılıyor. Örnek: 2 saatlik bir ders bazı haftalarda sadece ikinci saatiyle yakalanmışsa. Art arda gelen iki ders ayrı kalıyor. |
| Etiket | Anchor → `scheduled_event`, tekrarlanmayan → `non_recurring`. Ders saati ızgarası bilerek kullanılmıyor: plana göre çizelge (T) ortamın girdisi, çıkarmanın parçası değil. "Ders mi toplantı mı" Wi-Fi'den bilinemez. |
| Cohort | Bir anchor'a en az 2 hafta katılan cihazlar. |

Çıktılar:
- `--output`: özet JSON, cihaz kimliği içermez.
- `--anchors-out`: anchor'lar ve üyeleri (sadece yerel).

Sabancı, 24 Ekim – 7 Kasım: haftada 1.500–1.900 etkinlik ve 720 anchor (birleştirmeden sonra). Ortanca cohort 20 kişi, cohort'a giren yaklaşık 4.100 cihaz. Anchor'ların neredeyse hepsi hafta içinde ve 08–18 arasında. Anchor'lar resmî ders saatinden 5–10 dk sonra başlıyor ve :30–:40'ta bitiyor. Kafelerde 937 etkinlik var ama sadece 6'sı anchor; öğle kalabalığı her hafta aynı kişilerden oluşmuyor.

Kullanım:
`python3 implementation/crowd-simulation-group-graph/cohorts.py --input <csv> --week 2016-11-07 --place-map output/group-trial/place-map-sabanci.csv --output output/group-trial/cohorts-2016-11-07.json --anchors-out output/group-trial/anchors-2016-11-07.json.gz`

Bilinen eksik: Dil binasındaki (LC) anchor'lar :10/:50'de başlıyor; farklı bir program olabilir, doğrulanmadı. Planted ders cohort'larıyla anchor recall'u henüz ölçülmedi.

### `groups.py`: companion kanıtı, grup kurma, grup olayları (3–4. aşama, v0)

**Ne işe yarar:** Episode'lardan ve cohort'lardan grup olaylarını çıkarıyor: üye listesi, zaman penceresi, yer, katılma/ayrılma, bölünme/birleşme, oluşma ve dağılmanın gözlenip gözlenmediği. Ayrıca grup büyüklüğü ve ömrü dağılımlarını veriyor. E1'deki Group W1 metriği ve binding'deki üye listesi (roster) için girdi bu.

Kurallar (sabit):

| Adım | Kural |
|---|---|
| Kanıt (episode başına) | Kalabalık ağırlıklı dakika: her 5 dk, o AP'de n cihaz varsa 1/(n−1) ağırlık alıyor. Episode bir anchor etkinliğinin en az yarısının içindeyse ve iki cihaz da o cohort'taysa bu ×0,25 (`COHORT_DISCOUNT`); kanıt silinmiyor, azaltılıyor. Her ortak AP değişimi +10 (`MOVE_BONUS`). Aynı yerden gelme +5 ve aynı yere gitme +5 (`CONTEXT_BONUS`). |
| Companion | Kanıt en az 10 (`EVIDENCE_MIN`): kalabalık olmayan bir ortamda yaklaşık 10 dk baş başa. Geliş/ayrılış eşzamanlılığı eşik değil. |
| Grup kurma | Her 5 dk, o anda aktif companion bağlantılarının bileşenleri. Yoğunluk kuralı: her üye grubun en az yarısına bağlı olmalı (`DENSITY`). Zincirlenmeyi engelliyor. |
| İzleme | Üye listesi Jaccard ≥ 0,5 ise grup devam ediyor (`TRACK_JACCARD`). En fazla 2 bin boşluk tolere ediliyor. Gelen üyeler join, giden üyeler leave sayılıyor. Yaşayan bir gruptan en az 2 üye taşıyan yeni bir grup split, en az 2 üyesi başka bir grupta devam eden biten grup merge. 3 bin'den kısa gruplar atılıyor (`MIN_GROUP_BINS`). |
| Censoring | Kurucu çift episode'u `apart` ile başlıyorsa oluşma gözlenmiş sayılıyor; son çift episode'u `apart` ile bitiyorsa dağılma gözlenmiş. Ömür Kaplan–Meier ile hesaplanıyor; dağılması gözlenmemiş gruplar censored. |

Fonksiyonlar:
- `detect(by_week, start, table)`: tüm aşamaları çalıştırır, companion'ları ve izlenen grupları döner.
- `as_found(result, ranks)`: sonucu benchmark'ın beklediği biçime çevirir (kabul edilen çiftler ve 30 dakikalık grup anlık görüntüleri).
- `summarize(result)`: dağılımları üretir.

Kullanım:
`python3 implementation/crowd-simulation-group-graph/groups.py --input <csv> --week 2016-11-07 --place-map output/group-trial/place-map-sabanci.csv --output output/group-trial/groups-2016-11-07.json`

Not: Hedef hafta için episode çıkarımı yaklaşık 3–4 dk sürüyor ve yaklaşık 4 GB bellek kullanıyor.

#### v4: episode sınıflandırması (B aşaması)

`VARIANTS['v4']`. v0 ve diğer varyantlar değişmedi. v4'te kanıt toplamı yerine her episode'a üç etiketten biri veriliyor; grup kurma yalnızca `coordinated` episode'lardan yapılıyor.

| Kural | Değer |
|---|---|
| Koordinasyon sinyalleri | Ortak AP geçişi 10 (`MOVE_BONUS`); aynı yerden gelme / aynı yere gitme 5'er (`CONTEXT_BONUS`); bir loglama periyodu (10 dk) içinde birlikte geliş / gidiş 5'er (`SYNC_BONUS`) |
| Kalabalık ağırlığı | Her sinyal `min(1, 5 / (orada bulunan diğer cihaz))` ile çarpılıyor (`CROWD_REF = 5`). 53 cihazlık akıştaki ortak geçiş yaklaşık 1 puan, iki kişi yalnızken 10 puan. |
| Esnek tekrar | Önceki haftalarda başka bir mekânda ya da aynı mekânda bu episode'un günün saatinden ±1 saat dışında (`RECUR_MARGIN_BINS = 12`) en az 3 ortak bin varsa hafta başına +5 (`RECUR_BONUS`). Aynı yer ve aynı saati tekrarlayan oda/ofis arkadaşları almıyor. |
| Etiket | Toplam ≥ 10 (`COORD_MIN`) → `coordinated`; değilse cohort etkinliği içindeyse `scheduled`; değilse `passive`. |

**v4 ailesi** (yalnızca önceki haftaların nasıl sayıldığı değişiyor; doğrudan sinyaller ve etiket kuralı aynı):

| Varyant | Önceki haftalar |
|---|---|
| `v4` | Başka yerde ya da ±1 saat dışında en az 3 ortak bin olan her hafta +5 |
| `v4-direct` | Hiç sayılmıyor; yalnızca doğrudan sinyaller |
| `v4.1` | v4 gibi, ama o haftanın doluluğuyla kalabalık ağırlıklı ortak dakika en az 5 (`RECUR_CROWD_MIN`) olmalı. Kalabalık kafede 13 kişi arasında 90 dk = 7,5 geçer; 40 kişilik derste 110 dk ≈ 2,8 geçmez. |
| `v4.2` | Yalnız episode'un kendi mekânında: ±1 saat dışındaki ortak ziyaret günleri × bu günlerin iki cihazın o mekâna toplam ziyaret günleri içindeki payı (`co² / union`). Hep birlikte gelen çift ortak gün sayısı kadar puan alır; sık tek başına gelen müdavimler çok az alır. |

Benchmark rapor ayrıca sınıf dağılımını ve "yalnız tekrar sayesinde kabul edilen" episode'ları (mekân tipine ve cohort etkinliğine göre) `classification` altında veriyor; scheduled ve passive kaynaklı yanlış pozitifler buradan izleniyor.

Neden: Gerçek 7 Kasım haftasında v0'ın kabul ettiği 325 bin episode'un %39'u hiç koordinasyon sinyali olmayan uzun birlikte kalış (%86'sı yurtta), %40'ı da ortanca 53 cihazlık bir kalabalıkta tek bir ortak AP geçişiyle kabul edilmişti (`MOVE_BONUS` eşiğe eşit olduğu için tek geçiş yetiyordu). Güçlü koordinasyon kanıtı olan kısım yaklaşık %12'ydi.

Bilinen risk: Aynı yabancılar her hafta farklı saatlerde uzun süre aynı kafede bulunursa esnek tekrar bonusu alabilir. Planted benchmark'taki `cafe_regulars` negatifi bunu ölçüyor. Ayrıca haftanın ilk gözlemi bir grubun başlangıcıysa geliş "gözlenmemiş" sayıldığından eşzamanlı geliş kanıtı kayboluyor.

Kullanım: `groups.py ... --variant v4 --instances output/group-trial/instances-<hafta>.jsonl.gz` (`--instances` D aşamasını da çalıştırır).

Bilinen eksikler (v0):
- Eşikler henüz sadece planted benchmark ile kontrol edildi.
- Split/merge tespiti basit.
- Grup olaylarını 8 planner işlemine (meet, join, leave…) eşleme henüz yapılmadı.
- Kimlik çözümleme uygulanmadı (şimdilik ertelendi), ama telefon + tablet kopyaları küçük grupları şişirebilir.

### `segments.py`: grup izlerini segmentlere bölme (D aşaması)

**Ne işe yarar:** Her grup izini mekân segmentlerine böler. Çıktı `group-instances` katmanıdır: yerel analiz ve değerlendirme içindir, simülasyon girdisi değildir, commit edilmez.

| Kural | Değer |
|---|---|
| Segment | Aynı `place_id`'de kesintisiz parça. Aynı mekânın iki parçası arasındaki 2 bin'den kısa başka-AP görünmesi yutulur (radyo geçişi). |
| Roller | Üyeler ilk görülme sırasına göre `m0, m1…` |
| Bulunma ve boyut | Segment bin'lerinin en az yarısında olan rol "var". Boyut tam sayıdır, bant kullanılmaz. |
| Olaylar | `join`, `leave`, `move_together` (en az 2 ortak rol), split, merge |
| Etiket | Segmentin yarısı bir cohort etkinliğinin içindeyse ve var olan bütün roller o cohort'taysa `scheduled`, değilse `coordinated` |
| Sansür | Başlangıç / bitiş ayrı; son segment, dağılma gözlenmediyse sansürlü; segmentler arası boşluk kaydedilir |
| Bağlam | Etkinlik bitişinden en fazla 15 dk sonra oluşma; aynı yerden birlikte gelme; her rolün geldiği ve gittiği mekân tipi |

**Gizlilik:** Kayıtlarda cihaz kimliği yok. Motif desteği farklı cihazları sayabilsin diye, yerel dosyada üyeler `output/group-trial/.member-salt` anahtarıyla üretilen takma kimliklerle (HMAC) tutuluyor. Aynı anahtarla haftadan haftaya tutarlı, anahtar olmadan cihaza bağlanamıyor. `output/` git'te yok sayılıyor.

Gözlem: Sınıf arkadaşlarının ders ve kafe birlikteliği tek bir episode olduğundan grup dersin içinde başlıyor; ilk segment `scheduled` olarak işaretleniyor. Bu yüzden "etkinlik bitişinden sonra oluştu" bağlamı nadiren tetikleniyor; motiflerde "ilk segment programlı mı" payı da ayrıca raporlanıyor.

### `motifs.py`: grup motifi madenciliği (E aşaması)

**Ne işe yarar:** Eğitim haftalarının olay dosyalarından `group-motifs.json`'ı üretir.

| Kural | Değer |
|---|---|
| Pencereler | Her olayın 1–4 ardışık segmenti; en az bir `coordinated` segment şart (tek başına ders segmenti timetable davranışıdır) |
| Anahtar | Slot deseni (aynı yere dönüş aynı slot), mekân tipleri, segment başına tam boyut (6+ tek), olay dizisi: başlangıç (`form:arrive_together / form:meet / form:unobserved` ya da `continuing`), her geçiş (`move_together` / `apart`, artı `leave` / `join`), bitiş (`dissolve / unobserved_end` ya da `continues`) |
| Destek | WI-1 eşiği: en az 20 roster-gün, 5 farklı cihaz, 3 farklı gün |
| Örnekler | Roster-gün başına bir örnek, motif başına en fazla 128 (seed 7). Bütün vektör: başlangıç, segment süreleri, boşluklar, boyutlar, ayrılma anları, sansür bayrakları |
| Dışa aktarımda yok | Cihaz kimliği, takma kimlik, AP adı, `place_id` (test kontrol ediyor) |
| Özet | Aday / dışa aktarılan motif sayısı ve **motif kapsaması** (koordineli segmentlerin dışa aktarılan motiflerle kapsanan payı) |

**Oran (F aşaması):**
- **Payda:** `groups.py --exposure` her hafta için, tüm cihazların bulunma süresini (cihaz-saat) mekân tipi × gün tipi (hafta içi / hafta sonu) × saat olarak yazar. Kaynak doluluk tablosu; yalnızca gözlenen cihazları içerdiği için görünmez süre zaten yok. Haftanın ilk 3 bin'i atılıyor, çünkü orada oluşum gözlenemez. Dosyada kimlik yok.
- **Pay:** Motifin başlangıcı gözlenmiş örnekleri. Olayın başındaki pencere yalnızca oluşum gözlendiyse sayılır; `form:unobserved` motiflerin oranı yok.
- **Bağlam:** İlk segmentin mekân tipi × saat bandı × gün tipi. Saat bantları a-priori: 00–06, 06–09, 09–12, 12–15, 15–18, 18–24. Maruziyet saat saat saklandığı için bantlar sonradan yeniden hesaplanabilir.
- **Çıktı:** Her motifte `rate`: bağlam başına örnek sayısı, cihaz-saat ve 100 cihaz-saat başına oran, ayrıca genel oran. Hedef ortamda beklenen örnek sayısı = oran × aynı bağlamdaki ajan-saat.
- `motifs.py`, maruziyet haftalarının olay dosyası haftalarıyla aynı olmasını şart koşuyor.

Kullanım (eğitim haftaları tek tek `groups.py --variant v4 --instances ... --exposure ...` ile çalıştırıldıktan sonra):
`python3 implementation/crowd-simulation-group-graph/motifs.py --instances output/group-trial/instances-2016-10-24.jsonl.gz ... --exposure output/group-trial/exposure-2016-10-24.json ... --output output/group-trial/group-motifs.json`

Henüz gerçek veride çalıştırılmadı. Tek hafta destek eşiği için yetersiz kalabilir.

### `group_statistics.py`: değerlendirme istatistikleri (G aşaması)

**Ne işe yarar:** Olay ve maruziyet dosyalarından `group-statistics.json`'ı üretir. Aynı kod gerçek haftalarda ve simülasyonun sentetik loglarında çalışacak; gerçek ve simüle edilen gruplar aynı gözlem koşullarında karşılaştırılacak. (Adı, Python'un `statistics` modülünü gölgelemesin diye `group_`.)

| İstatistik | Tanım |
|---|---|
| `size_at_formation` | Oluşumu gözlenmiş grupların başlangıç boyutu (2–5, 6+) |
| `lifetime_minutes` | Kaplan–Meier çeyreklikleri; gözlenmeyen sonlar sansürlü |
| `formation_rate` | Mekân tipi × saat bandı × gün tipi başına, 100 cihaz-saat başına gözlenen oluşum |
| `participation` | Bulunan cihaz-saatin grup içinde geçen payı, aynı kırılımla |
| `transitions` | Grup bir mekândan ayrılınca: birlikte gittiği mekân tipi, `apart`, `dissolve`, `unobserved_end` |
| `group_od` | Köken tipi × hedef tipi × bağlam (saat bandı, gün tipi, köken programlı mı): hareket eden grubun tam boyut dağılımı, hedefte ortak kalış çeyreklikleri ve sansürlü payı, sonrasında ne olduğu |
| `membership_change` | Mekân tipi başına, riskteki üye-saat başına ayrılma ve katılma |
| `sequence_frequencies` | Olayların tamamının (en fazla 4 segment) motif anahtarı sıklıkları |
| `motif_coverage`, `class_shares` | Motif kapsaması; episode sınıf payları (`--groups-reports` verilirse) |

Bağlama göre kırılan tablolarda 20'den az gözlemli hücreler çıkarılıyor ve `suppressed_cells` altında sayılıyor (WI-1 destek tabanı mantığı).

Kullanım: `python3 implementation/crowd-simulation-group-graph/group_statistics.py --instances ... --exposure ... --groups-reports ... --output output/group-trial/provisional/group-statistics.json`

### `validate.py`: doğrulama (H aşaması)

| Kontrol | Ne ölçer |
|---|---|
| H.1 planted | `planted_groups.py` raporundan kısa tablo: enjekte gruplarda pair / window / tam roster recall; negatif senaryoların kabul ve gruplanma oranları; kabul hacmi; v4 ailesi için episode sınıfları ve yalnız tekrar sayesinde kabul edilenler |
| H.2 sağlık | Gerçek haftaların `groups.py` raporlarından: sınıf payları, companion episode / çift, grup sayısı, 6+ boyut payı, KM ömür ortancası, birlikte hareket payı |
| H.3 held-out | Eğitim haftaları içinde birini dışarıda bırak: kütüphane diğer haftalardan çıkarılır, dışarıdaki haftada **motif kapsaması**, dizi sıklıkları JSD (5'ten az görülen anahtarlar "other"), başlangıç boyutu W1, Kaplan–Meier eğrileri arasındaki alan (sansür farkındalıklı ömür W1, dakika), mekân tipine göre "sonra nereye" JSD'si ölçülür |

H.3'teki haftadan haftaya uzaklıklar aynı zamanda simülasyonun karşılaştırılacağı **gürültü tabanı**. 14 ve 21 Kasım test haftaları hiçbir yerde okunmuyor; araç yalnız verilen eğitim haftalarını kullanıyor.

Kullanım: `python3 implementation/crowd-simulation-group-graph/validate.py --instances ... --groups-reports ... --planted output/group-trial/planted-v4family-2016-11-07.json --output output/group-trial/provisional/validation.json`

### `test_cohorts.py`, `test_groups.py`, `test_segments.py`, `test_motifs.py`, `test_group_statistics.py`, `test_validate.py`

- `test_cohorts.py`: kalış köprüleme; eşzamanlı çekirdeğin etkinliği tanımlaması ve geç gelenlerin katılımcı sayılması; kafedeki dağınık ziyaretlerin etkinlik oluşturmaması; haftalık dersin anchor olması; aynı saatte farklı kişilerin anchor olmaması; iç içe anchor'ların birleşmesi; art arda derslerin ayrı kalması; tablo önerisi; iki AP'li amfinin tek mekân olması; Karaköy'ün atılması.
- `test_groups.py`: kafeden kütüphaneye birlikte yürüyen arkadaşların tek grup olması ve oluşma/dağılmanın gözlenmesi; haftalık dersteki 12 yabancının (66 çift) cohort indirimiyle grup sayılmaması; kafeden derse birlikte gelen iki sınıf arkadaşının grup kalması; zincir budama; katılma/ayrılma/bölünme sayımı; Kaplan–Meier'in censoring'i doğru işlemesi.
- `test_groups.py` (varyantlar): v0'ın sabit kalması; v0-A'nın ders yabancılarını gruplaması; kalabalık kafedeki arkadaşların v1/v3'te bulunması; v2'nin önceki haftalardaki buluşmaları kullanması. v4: birlikte yer değiştiren küçük grup `coordinated`; 40 kişilik akıştaki tek ortak geçiş grup değil (v0 grupluyor); kalabalık kafedeki uzun süreli yabancılar `passive`; ders yabancıları `scheduled`; farklı gün ve saatlerde buluşan arkadaşlar `coordinated`; her gece aynı AP'deki oda arkadaşları tekrar bonusu almıyor.
- `test_segments.py`: ders → kafe → kütüphane (tipler, boyutlar 3/3/2, etiketler, olaylar); dersten kafeye giden sınıf arkadaşları (karışık durum); kısa geçişin yutulması; "etkinlik sonrası" kuralı; kayıtlarda cihaz kimliği olmaması ve takma kimliklerin haftalar arası tutarlılığı.
- `test_motifs.py`: pencere kuralı; tam anahtar; iç pencerede `continuing/continues`; destek eşiği (20 geçer, 19 geçmez); aynı roster-günün tek sayılması; örnek sınırı ve dışa aktarımda kimlik olmaması. Oran: saat bandı ve gün tipi; haftaların toplanması; tam motifin bağlam başına ve genel oranı; gözlenmemiş oluşumun oranının olmaması.
- `test_groups.py` (maruziyet): mekân tipi × gün tipi × saat cihaz-saati ve hafta başı bin'lerinin atılması.
- `test_groups.py` (v4 ailesi): kalabalık kafede farklı gün ve saatlerde buluşan arkadaşları v4-direct kaçırıyor, v4 / v4.1 / v4.2 buluyor; kafeye her gün yalnız gelip haftada bir tesadüfen çakışan iki müdavimi yalnızca v4 grup yapıyor; tanı sayacı yalnızca tekrar sayesinde kabul edilen episode'ları sayıyor.
- `test_place_map.py`: kat çıkarımı; yurt katının tek bölge olması, dersliklerin ayrı kalması; isim ve kullanım önerilerinin işaretlenmesi; eski tabloların yüklenmesi.
- `test_segments.py` (bölge): yan yana iki yurt AP'si oda düzeyinde iki segment, bölge düzeyinde tek segment.
- `test_motifs.py` (düzeltmeler): kimin ayrıldığından bağımsız aynı rolün ayrılan olması; olayların ham olaylara değil bulunmaya göre türetilmesi ve tutarlılık denetimi; yapısal anahtarın başlangıç/bitiş işaretlerini birleştirmesi; oluşma ve görülme oranlarının ayrı olması; kapsamanın dörde ayrılması.
- `test_validate.py`: JSD, kesikli W1 ve Kaplan–Meier alanı (sansürün eğriyi değiştirmesi dahil); aynı haftalarda uzaklıkların 0 ve kapsamın 1 olması; değişmiş bir haftanın yakalanması; kapsamın yalnız koordineli segmentleri sayması.
- `test_group_statistics.py`: Kaplan–Meier çeyreklikleri; boyut, ömür, geçiş ve oluşma oranı; group_od (boyut, devam); üyelik değişimi ve katılım payı; küçük hücrelerin çıkarılması ve kimlik sızmaması; dizi sıklıkları.
- Tüm testler: `python3 -m unittest discover -s implementation/crowd-simulation-group-graph -p 'test_*.py'`. Şu an 105 test, hepsi geçiyor.

## 4. Değişen dosyalar

### `episodes.py` (1. aşama; ilk sürüm commit `a3efa0c`)

Ne yapar: İki cihazın aynı AP'de birlikte görüldüğü kesintisiz dönemleri (episode) çıkarır. Her episode için şunları kaydeder:
- birlikte geçen dakika ve bilinmeyen dakika (köprülenen boşluklar birlikte sayılmaz);
- kalabalık ağırlıklı dakika, ortanca ve en büyük kalabalık;
- ortak AP değişimleri, `co_dwelling` / `co_movement`;
- başlangıç ve bitişin nasıl olduğu (`apart` = gözlendi, `unobserved` = censored, `week_edge`);
- iki cihazın geliş ve ayrılış farkı, önceki ve sonraki AP, aynı çiftin bir sonraki episode'una kalan süre.

Bu commit'teki değişiklikler ve nedenleri:
- **Mekân tipi artık sadece tablodan geliyor** (`--place-map`). Daha önce özet, Sabancı'ya özgü ad ayrıştırıcıyı doğrudan çağırıyordu. Neden: yöntem mekânın adlandırma biçimine bağlı olmamalı; mekân tipine göre koşullanmış ve taşınabilir çıktı planın H1a hipotezinin şartı.
- **Hariç tutulan AP'ler okunurken atılıyor** (Karaköy).

Önceki commit'teki önemli kararlar:
- **Tam aday üretici.** Eski dedektörün ön filtresi bölümlerin yaklaşık %6'sını, ortak AP değiştiren bölümlerin ise yaklaşık %27'sini kaçırıyordu (101 bin yerine 139 bin). Yeni üretici, aynı AP ve 5 dakikada en az 3 kez birlikte görülen her çifti aday alıyor; kayıp yok. Eski filtre `--candidates prefilter` ile hâlâ kullanılabiliyor, `--audit-candidates N` farkı ölçüyor.
- **Doluluk tablosu bir kez yazılıyor** (`--occupancy-out`). Her episode'un 5 dakikalık kalabalık profili `crowd_profile()` ile yeniden kurulabiliyor. Exposure normalizasyonu için de gerekli.

### `planted_groups.py` ve `planted_scenarios.py` (benchmark)

- **Değişiklik:** Puanlama fonksiyonları (`score`, `score_scenarios`) artık sadece movement ve recurrence'ı değil, yeni çıkarıcının varyantlarını da (`groups_v0`, `groups_v4`…) puanlıyor. `planted_groups.py`'ye seçenekler eklendi: `--with-v0`, `--variants v0 v0-A v1 v2 v3 v4` (ortak hazırlık bir kez yapılıp her varyant aynı veride değerlendiriliyor), `--place-map`. Rapora `volume` eklendi: her yöntemin kabul ettiği çift (companion episode) ve snapshot sayısı; recall'un "herkesi grup sanmaktan" gelip gelmediğini görmek için.
- **Neden:** Eski ve yeni yöntemi aynı yapay gruplar ve aynı veri üzerinde karşılaştırmak için. Eski dedektörlerin puanlaması aynen kalıyor.
- Kullanım:
  `python3 implementation/crowd-simulation-group-graph/planted_groups.py --input <csv> --week 2016-11-07 --cohorts 20 --levels clean --with-v0 --place-map output/group-trial/place-map-sabanci.csv --output output/group-trial/planted-v0-2016-11-07.json`
- Bilinen sorun: Senaryolar (`planted_scenarios.py`) hâlâ Sabancı varsayımlarını kodluyor: :40 ders başlangıçları, 50 ve 110 dk süreler, %85 katılım, kafe ve kütüphane AP adlarından seçiliyor. Yöntemi kendi varsayımlarıyla test etme riski var. Parametreler rastgele yapılmalı.

## 5. Benchmark sonucu (7 Kasım haftası, gürültüsüz, seed 7, 6 dakika)

Aynı enjekte edilmiş veri: 200 yapay grup (lider + takipçiler aynı oturumları paylaşıyor), 200 negatif (180 dk gecikmeli kopya, hiç aynı anda değil), 20 ders cohort'u (40'ar kişi, içlerinde 3 arkadaş), 50 esnek arkadaş çifti, 5 kafe müdavimi grubu.

| Senaryo | Ölçü | movement | recurrence | **groups_v0** |
|---|---|---|---|---|
| Yapay gruplar (200) | pair recall | 0,354 | 0,000 | **0,980** |
| | window recall (Jaccard ≥ 0,5) | 0,279 | 0,000 | **0,619** |
| | tam roster | 0,139 | 0,000 | **0,314** |
| | walking/standing etiket uyumu | 0,939 | – | 0,865 |
| Negatifler (200) | ilişki kabul / aynı grupta | 0 / 0 | 0 / 0 | 0 / 0 |
| Cohort içindeki arkadaşlar (20) | pair / window / tam roster | 0,65 / 0,87 / 0,42 | 0 / 0 / 0 | **0,95 / 0,97 / 0,90** |
| Ders cohort'undaki yabancılar (15.540 çift) | ilişki kabul / aynı grupta | 0 / 0 | 0,014 / 0,009 | 0,004 / 0,002 |
| Kafe müdavimleri (çakışma yok / ≥15 dk) | ilişki kabul / aynı grupta | 0 / 0 | 0 / 0 | 0,016 ve 0,028 / 0 |
| **Esnek arkadaşlar** (50) | pair / window | 0 / 0 | 0,013 / 0,024 | **0,026 / 0,024** |

Okuma:
- Yeni çıkarıcı yapay grupların neredeyse hepsini ilişki olarak buluyor ve doğru zaman pencerelerinin %62'sinde grubu doğru üyelerle kuruyor. Bu, eski en iyi dedektörün (movement) yaklaşık 2 katı. Negatif örneklerin hiçbirini grup yapmıyor.
- Aynı dersteki 15.540 yabancı çiftin %0,2'si gruplanıyor. Recurrence dedektöründe bu oran %0,9. Aynı ders içindeki gerçek arkadaşlar ise %90 tam roster ile bulunuyor. **Ancak 5b'deki v0-A sonucu, bu ayrımı cohort indiriminin değil kalabalık cezasının yaptığını gösteriyor.**
- **Zayıf nokta: kalabalık bir kafede buluşan arkadaşlar.** Esnek arkadaş senaryosunda iki kişi haftada bir, farklı gün ve saatte, aynı kafede 60–120 dk birlikte oturuyor; birlikte geliyorlar, birlikte gidiyorlar ama hiç yer değiştirmiyorlar. Gerçek veride kafelerdeki kalabalık hafta içi 09–18 arası ortanca olarak Starbucks'ta 54, Yurt Cafe1'de 42 cihaz. Bu kalabalıkta 1/(n−1) ağırlığı 90 dakikayı yaklaşık 2–3 dakikaya indiriyor ve eşik (10) aşılmıyor. Kalabalık ağırlığı burada gerçek grupları fazla cezalandırıyor.
- Olası düzeltme (henüz denenmedi): birlikte gelme ve birlikte gitme kanıtı eklemek, cohort etkinliklerinde ×0,25 indirimle. Risk: cohort'u olmayan, tek seferlik kalabalık etkinliklerde yabancılar da birlikte geliyor. Ayrıca 10 dakikalık loglama nedeniyle "aynı bin'de geldi" bilgisi gürültülü. Bu düzeltme denenmeli ve aynı benchmark'la ölçülmeli.
- Sınırlar: sadece gürültüsüz seviye ve tek seed. Senaryolar Sabancı varsayımlarını taşıyor. Sonuçlar bu yüzden iyimser olabilir.

## 5a. Gerçek haftada v0 fazla cömert

Planted benchmark'ta precision ölçülemiyor; negatifler kolay (gecikmeli kopyalar) ya da dar (ders yabancıları, kafe müdavimleri). Gerçek 7 Kasım haftasında v0:

| | |
|---|---|
| Companion çifti | 183.719 (episode'u olan 1,69 milyon çiftin %11'i) |
| Cihaz başına companion | **~37** |
| Grup | 35.158; en büyük boyutu 6+ olan 3.049 |
| Ömür | ortanca 40 dk, Kaplan–Meier ortancası 65 dk, p99 1.245 dk |
| Mekân | yurt %31, bilinmeyen %29, geçiş %13, derslik %13, kafe %10, kütüphane %4 |

Bir cihazın haftada 37 "birlikte vakit geçirdiği kişi" olması gerçekçi değil. Muhtemel kaynaklar: oda/ofis arkadaşları, küçük kalabalıkta uzun süre yan yana oturan yabancılar, yurtta gece aynı AP'deki cihazların zincirlenmesi (20+ saatlik ömürler). **Bu düzeltilmeden group-size ve lifetime W1 anlamlı olmaz.**

## 5b. Varyantlar (aynı enjekte veri, gürültüsüz, seed 7)

v0 korunuyor; her varyant tek bir bileşeni değiştiriyor (`groups.py`, `VARIANTS`; `planted_groups.py --variants ...`).

| | v0 | v0-A (cohort indirimi yok) | v1 (+ birlikte geliş/gidiş) | v2 (+ önceki haftalarda buluşma) | v3 (kalabalık cezası 1/√n) |
|---|---|---|---|---|---|
| Yapay gruplar: pair / window / tam roster | 0,980 / 0,619 / 0,314 | aynı | 0,982 / 0,422 / 0,166 | 0,984 / 0,372 / 0,150 | 0,998 / 0,393 / 0,168 |
| Negatifler: kabul / grup | 0 / 0 | 0 / 0 | 0,025 / 0 | 0 / 0 | 0,005 / 0,015 |
| Cohort içi arkadaşlar: pair / window / tam | 0,95 / 0,97 / 0,90 | aynı | 0,95 / 0,71 / 0,60 | 0,95 / 0,61 / 0,60 | 0,95 / 0,66 / 0,56 |
| Ders yabancıları: kabul / grup | 0,004 / 0,002 | aynı | 0,011 / 0,004 | 0,019 / 0,004 | 0,021 / 0,005 |
| Kafe müdavimi (≥15 dk çakışma): kabul / grup | 0,028 / 0 | aynı | 0,056 / 0,028 | 0,056 / 0,028 | **0,361 / 0,333** |
| **Esnek arkadaşlar: pair / window / tam** | 0,026 / 0,024 / 0,012 | aynı | 0,154 / 0,078 / 0,018 | **1,000 / 0,482 / 0,452** | 0,872 / 0,223 / 0,084 |
| Kabul edilen companion episode (hafta + ekilenler) | 324.302 | 324.416 | 696.400 | 642.941 | 695.475 |

Okuma:
- **Pair recall ayırt edici değil** (her varyantta ~0,98). Cömertliği window/tam roster ve kabul hacmi gösteriyor.
- **v0-A = v0:** cohort indirimi şu an ölçülebilir bir iş yapmıyor; derslerdeki yabancıları zaten kalabalık cezası eliyor (indirimsiz hâlde yalnızca 114 episode fazladan kabul ediliyor).
- **v2 esnek buluşma sorununu çözüyor** ama hacmi 2 katına çıkarıyor; önceki haftalarda aynı yerde görülen herkes (oda/ofis arkadaşları) bonus alıyor. Window ve tam roster düşüyor, çünkü gruplara fazladan üye giriyor.
- **v3 kafe yabancılarını gruplamaya başlıyor** (%33). Kalabalık cezasını yumuşatmak tek başına kabul edilemez.
- **v1** esnek arkadaşlara az katkı veriyor (10 dk loglama nedeniyle geliş/gidiş sinyali kaba) ve hacmi yine 2 katına çıkarıyor.
- Hiçbir varyant tek başına kabul edilebilir değil. Cihaz başına sınır (top-k) fikri bırakıldı: amaç bir arkadaşlık ağı değil, zaman içindeki grup davranışları. Bunun yerine v4 (bölüm 3, `groups.py`) episode düzeyinde coordinated / scheduled / passive ayrımı yapıyor. v4 sonuçları bölüm 5c ve 5d'de.

## 5c. v4 sonuçları: esnek tekrar bonusu fazla güçlü

Planted benchmark (aynı enjekte veri, gürültüsüz, seed 7):

| | v0 | v4 |
|---|---|---|
| Yapay gruplar: pair / window / tam roster | 0,980 / 0,619 / 0,314 | 0,860 / 0,424 / 0,247 |
| Negatifler: kabul / grup | 0 / 0 | 0 / 0 |
| **Esnek arkadaşlar: pair / window / tam** | 0,026 / 0,024 / 0,012 | **0,654 / 0,289 / 0,271** |
| Cohort içi arkadaşlar: pair / window / tam | 0,95 / 0,97 / 0,90 | 0,40 / 0,41 / 0,39 |
| Ders yabancıları: kabul / grup | 0,004 / 0,002 | 0,020 / 0,005 |
| Kafe müdavimi (≥15 dk çakışma): kabul / grup | 0,028 / 0 | 0,028 / 0 |
| Kabul edilen episode (hafta + ekilenler) | 324.302 | **413.755** |

Gerçek 7 Kasım haftası, v4: 2,56 milyon episode'un 411.200'ü `coordinated`, 143.185'i `scheduled`, 2.006.713'ü `passive`. 31.013 grup (6+ boyutlu 2.645), KM ömür ortancası 55 dk, birlikte hareket payı %22, yurt grupları 13.730 (v0'da 10.944).

**Teşhis:** Esnek tekrar bonusu olmadan aynı haftada yalnızca **27.074** episode `coordinated` oluyor. Yani v4'ün kabul ettiği episode'ların ~%93'ü yalnızca tekrar bonusuyla geçiyor. Neden: iki önceki hafta × 5 = 10 = eşik, yani tekrar tek başına yetiyor; ve "önceki haftada başka bir yerde ya da başka bir saatte en az 15 dk aynı AP" çok zayıf bir kanıt. Aynı bölümden öğrencilerin başka derslerde, yurt komşularının yan AP'lerde, kalabalık koridorlarda rastlaşması bunu kolayca sağlıyor. Kanıt kalabalığa göre ağırlıklandırılmadığı için, bugünkü episode'da kullandığımız ilke önceki haftalarda uygulanmamış oluyor.

Doğrudan sinyallerin kendisi işliyor: 27 bin episode'un dağılımı ortak geçiş + eşzamanlılık 8.758, aynı yer + eşzamanlılık 5.038, yalnız eşzamanlılık 4.781, yalnız geçiş 3.151.

**Öneri (5d'de uygulandı ve ölçüldü):** v4.1 = v4, ama önceki haftadaki birliktelik de kalabalığa göre ağırlıklandırılır (o haftanın doluluğuyla, v0'daki 1/(n−1) mantığı) ve hafta ancak bu ağırlıklı kanıt eşiği geçerse sayılır. Cohort içi arkadaşlardaki düşüş ayrıca incelenecek.

## 5d. v4 ailesi (aynı enjekte veri, gürültüsüz, seed 7)

| | v0 | v4 | v4-direct | v4.1 | v4.2 |
|---|---|---|---|---|---|
| Yapay gruplar: pair / window / tam roster | 0,980 / 0,619 / 0,314 | 0,860 / 0,424 / 0,247 | 0,739 / 0,584 / **0,497** | 0,849 / 0,565 / 0,403 | 0,800 / 0,513 / 0,396 |
| Esnek arkadaşlar: pair / tam | 0,026 / 0,012 | **0,654 / 0,271** | 0 / 0 | 0 / 0 | 0,321 / 0,241 |
| Cohort içi arkadaşlar: pair / tam | **0,95 / 0,90** | 0,40 / 0,39 | 0,40 / 0,44 | 0,40 / 0,44 | 0,40 / 0,44 |
| Ders yabancıları: kabul / grup | 0,004 / 0,002 | 0,020 / 0,005 | **0 / 0** | 0,002 / 0,002 | 0,001 / 0,001 |
| Kafe müdavimi (≥15 dk): kabul / grup | 0,028 / 0 | 0,028 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Kabul edilen episode | 324.302 | 413.755 | **27.324** | 221.291 | 188.500 |
| Yalnız tekrar sayesinde kabul | – | 386.431 | – | 193.967 | 161.176 |
| …bunların yurtta olanı | – | 143.160 | – | 131.023 | 131.041 |
| …cohort etkinliği içinde olanı | – | 55.858 | – | 11.717 | 7.147 |

Okuma:
- **v4-direct** en temiz: en yüksek tam roster, sıfır ders yabancısı, hacim v0'ın %8'i. Ama esnek (kalabalık kafede buluşan) arkadaşları hiç bulamıyor.
- **v4.1** beklendiği gibi gerçek kalabalık kafelerde esnek arkadaşları kaçırıyor: gerçek kafelerde ~50 cihaz var, 90 dk birlikte kalış 1/(n−1) ile ~1,8 ediyor, eşik 5.
- **v4.2** esnek arkadaşların bir kısmını buluyor (0,32) ve ders yabancılarını büyük ölçüde eliyor, ama yine 161 bin episode'u yalnız tekrar sayesinde kabul ediyor; bunların 131 bini **yurtta**. Kaynağı büyük ihtimalle yer tablosu: yurtta her AP ayrı mekân sayıldığından oda arkadaşlarının yan AP'lerdeki ortak bulunuşları "başka yerde buluşma" olarak sayılıyor.
- **Cohort içi arkadaşlar** bütün v4 varyantlarında 0,40'ta kalıyor (v0'da 0,95). Ders içinde doğrudan sinyaller kalabalık ağırlığıyla zayıflıyor; v0 bunları uzun ortak kalışla yakalıyordu. Ayrıca incelenmeli.
- Sonuç: hiçbir v4 varyantı her senaryoda iyi değil. Detector seçimini şimdilik bırakıp sonraki aşamaları detector'dan bağımsız geliştirdik; geçici kütüphane v4-direct (en muhafazakâr) ile üretildi.

## 5e. Geçici motif kütüphanesi (24 Ekim – 7 Kasım, v4-direct) — nihai deneylerde kullanılmayacak

Dosyalar (`output/group-trial/provisional/`, yerel): `group-motifs.json`, `group-statistics.json`, `validation.json`, olay ve maruziyet dosyaları; okunabilir önizlemeler `group-motifs-preview.csv` ve `instances-preview.csv`.

| | Sonuç |
|---|---|
| Koordineli episode | Her hafta ~%1 (scheduled %8–14, passive %85–91) |
| Grup olayı | 43.867 (haftada 13–15,5 bin) |
| Oluşumdaki boyut | 2: %84, 3: %14, 4+: %2 |
| Ömür (KM) | ortanca 50 dk, p90 205 dk; %14 sansürlü |
| Motif | 16.051 aday, 582 destek eşiğini geçti (1 segment 137, 2 segment 353, 3 segment 92); 231'inde 3+ kişi, 94'ünde ayrılma/katılma |
| Held-out (birini dışarıda bırak) | dizi JSD 0,012; boyut W1 0,004; ömür W1 1–5 dk; "sonra nereye" JSD 0,001 — haftalar çok benzer |

Örnek motifler: yurtta gece buluşan çiftler; yurt → kafe (2 kişi, 373 roster-gün); sınıf → sınıf birlikte geçiş; koridor → bilinmeyen mekân; yurtta 3 kişi → biri ayrılıyor → 2 kişi devam (360 roster-gün).

Sorunlar:
1. **AP düzeyinde mekân.** En sık çok-mekânlı motifler `yurt > yurt` ve `bilinmeyen > bilinmeyen`, 10'ar dakikalık segmentlerle: aynı binada yan AP'ye geçiş "başka mekâna birlikte gitti" gibi görünüyor. Çözüm yer tablosunda bina/bölge düzeyinde mekân tanımı (ör. `router_names_detaylı.csv`'deki bölge sütunu); kod değişmez.
2. **`unknown` mekânlar.** Motiflerin 168'i `unknown` ile başlıyor (164 AP tipsiz). WI-4 elle tipleme gerekiyor.
3. **Motif kapsaması (%99) yanıltıcı.** Tek segmentli çift motifleri neredeyse her şeyi kapsıyor; ölçüt çok segmentli motifler için ayrıca raporlanmalı ve generative model ekleme eşiği (%70) yeniden tanımlanmalı.

### Bölge düzeyinde yeniden üretim (`output/group-trial/provisional-zone/`)

Aynı 3 hafta, aynı v4-direct, yeni mekân tablosu, `--segment-level zone`:

| | Oda düzeyi | Bölge düzeyi |
|---|---|---|
| Motif (1 / 2 / 3 segment) | 582 (137 / 353 / 92) | 520 (155 / 325 / 40) |
| Çok-mekânlı motif / bunların aynı tipte kalanı | 445 / 201 | 365 / 121 |
| İlk mekânı `unknown` olan motif | 168 | 111 |
| `yurt > yurt` (en sık, 2 kişi, buluşup birlikte gidip dağılan) | 1.878 roster-gün | 679 |
| `bilinmeyen > bilinmeyen` | 1.259 | 332 |
| Held-out dizi JSD / boyut W1 / ömür W1 | 0,012 / 0,004 / 3,5 dk | 0,012 / 0,004 / 3,5 dk |

Bölge düzeyinde en sık çok-mekânlı motifler artık anlamlı geçişler: sınıf → sınıf (604), yurt → kafe (394 + 284), koridor → kafe (283), koridor ↔ bilinmeyen. Kalan `yurt > yurt` geçişleri farklı kat ya da blok arası. `cafe > cafe` (328) büyük ihtimalle aynı kafe kompleksinin iki AP'si (ör. UC Starbucks ve kubbe Starbucks); bunlar tabloda aynı bölgeye alınabilir. Boyut ve ömür dağılımları değişmiyor (gruplar aynı, yalnız segmentleme değişiyor). Bölge düzeyinde birkaç segmentte "var" sayılan rol sayısı 1'e düşebiliyor (birleşen kısımlarda üyelerin yarıdan azı aynı anda bulunuyor); payı ~%0.

### Kütüphaneyi kullanılabilir hale getiren dört düzeltme

1. **Oluşma oranı ile görülme oranı ayrıldı** (`rates.formation`, `rates.occurrence`). Eskiden tek oran, grubun başladığı pencerelerle uzun grupların içindeki pencereleri karıştırıyordu.
2. **Roller ve üyelik olayları tutarlı.** Roller bulunma desenine göre kanonik; ayrılma/katılma/birlikte hareket segmentlerdeki bulunma listelerinden türetiliyor. Gerçek veride tutarsız pencere: **0**. Segment ortasında olup bulunmayı değiştirmeyen ham ayrılma/katılma olayları sayılıyor (pencere başına sayıldığı için çakışan pencerelerde tekrar ediyor): 23.408.
3. **Yapısal anahtar eklendi** (`motifs.py --key structural`), ayrıntılı anahtarla karşılaştırıldı.
4. **Kapsama dörde ayrıldı:** herhangi pencere, tek segment, çok segment, tam dizi.

Bölge düzeyindeki olaylarda (3 eğitim haftası, v4-direct):

| | Ayrıntılı anahtar | Yapısal anahtar |
|---|---|---|
| Aday / dışa aktarılan motif | 14.124 / 543 | 7.537 / 316 |
| Uzunluğa göre (1 / 2 / 3 / 4 segment) | 155 / 348 / 40 / 0 | 28 / 169 / 114 / 5 |
| Kapsama: herhangi / tek / çok / tam dizi | 0,989 / 0,989 / 0,776 / 0,780 | 0,999 / 0,999 / 0,947 / 0,891 |
| Held-out kapsama: çok segment / tam dizi | 0,701 / 0,748 | **0,925 / 0,873** |
| Ayrılma/katılma içeren motif | 87 | 103 |
| Oluşma oranı olan motif | 257 | 315 |

Okuma: ayrıntılı anahtar aynı yapıyı başlangıç/bitiş işaretlerine göre 4–6 parçaya bölüyor (ör. `yurt > yurt, 2 kişi`: 679 + 420 + 365 + … roster-gün), bu yüzden uzun motifler destek eşiğine takılıyor ve held-out çok segment kapsaması %70 sınırında. Yapısal anahtar aynı yapıyı birleştiriyor (2.059 roster-gün; başlangıçların 1.207'si `form:meet`, 250'si `form:arrive_together`, 420'si gözlenmemiş, 689'u daha uzun bir grubun içinde), 3–4 segmentli motif sayısı 40'tan 119'a çıkıyor ve held-out kapsama %87–93. **Öneri: kütüphane yapısal anahtarla üretilsin; başlangıç/bitiş bilgisi motif içinde histogram olarak kalsın.**

**Uygulandı:** `motifs.py` ve `validate.py` artık varsayılan olarak yapısal anahtarla çalışıyor (`--key detailed` ile eski hâl); `group_statistics.py` dizi sıklıklarını da yapısal anahtarla sayıyor. `output/group-trial/provisional-zone/group-motifs.json` yapısal anahtarla yeniden üretildi: 316 motif; held-out kapsama çok segment 0,925, tam dizi 0,873; dizi JSD 0,010. Önizleme `group-motifs-preview.csv`: her motif için bulunma deseni (`{r0,r1,r2} > {r0,r1}`), üyelik olayları (`leave r2 (0>1)`), başlangıç türlerinin payları (buluşma / birlikte gelme / gözlenmedi / daha uzun grubun içinde), bitiş türlerinin payları, ortanca segment süreleri, oluşma ve görülme oranları.

Örnek ayrılma/katılma motifleri: yurtta 3 kişi → biri ayrılıyor → 2 kişi başka kata/bloğa birlikte (399 roster-gün); yurtta 2 kişiye üçüncü katılıyor (371); dersten 3 kişi çıkıp biri ayrılıyor, 2 kişi başka dersliğe (251); bilinmeyen mekândan koridora 3 → 2 (213).

Dosyalar: `output/group-trial/provisional-zone/group-motifs-detailed.json`, `group-motifs-structural.json`, `validation-detailed.json`, `validation-structural.json`.

## 5f. Doruk ile paylaşılacaklar

| Ne | Dosya | Not |
|---|---|---|
| Format önerisi | `GROUP_OUTPUT_FORMAT.md` | Bölüm 10'daki 6 soru toplantının gündemi |
| Örnek kütüphane | `output/group-trial/provisional-zone/group-motifs.json` (+ `group-motifs-preview.csv`; yerelde üretilir) | Kimlik içermiyor; geçici, nihai değil |
| Örnek istatistikler | `group-statistics.json` (özellikle `group_od`, `formation_rate`, `size_at_formation`, `lifetime_minutes`) | Binder'ın "kaç grup, kaç kişi, ne kadar" sorusunun cevabı |
| Kod | bu klasör, bu belge, [GROUP_BEHAVIOR_README.md](GROUP_BEHAVIOR_README.md) | `group-behavior-motifs` branch'i |
| Paylaşılmayacak | `instances-*.jsonl.gz`, `instances-preview.csv`, `.member-salt`, episode dosyaları | Gerçek kişilere ait olay kayıtları; yerel kalır |

Simülatörde deneme: Doruk'un `crowd_simulation/retarget/group_binding.py` modülü (G2) grup olaylarını eski iki dedektörden (`motif_events.py`: hareket ve birliktelik, eşik 0,5) alıyor; kaynak günün kadrosunu olduğu gibi kopyalayıp üyeleri tamsayılı programla ortak bir bölgeye bağlıyor. Bu, gözlenen kadroların yeniden oynatılması; grup motifi (mekân tipi, anonim roller, oranlar) okumuyor. Bölüm 5'teki benchmark'a göre bu dedektörlerden birliktelik tarafı yerel grupları hiç bulmuyor, hareket tarafı gürültüde çöküyor. Grup motiflerini denemek için G2'nin girdisi motiflerden üretilmeli (rolleri ajanlara, slotları bölgelere bağlayarak) ya da motiflerden basit `stays` üreten küçük bir örnekleyici yazılmalı.

## 6. Commit'ler (`group-behavior-motifs` branch'i)

| Commit | İçerik |
|---|---|
| `517e8a7` | Saat düzeltmesi (Pasifik → İstanbul) |
| `dfca8f9` | Tek hafta çalıştırıcı (`week_trial.py`) |
| `91d00eb`, `aa50cf1` | Planted benchmark ve senaryolar, tekrarlanabilirlik |
| `a3efa0c` | `episodes.py` (1. aşama) |
| `45dbe36` | `place_map.py`, `cohorts.py`, `groups.py`, testler, benchmark'a yeni yöntem |
| son commit | Varyantlar v0-A…v4.2, `segments.py`, `motifs.py`, `group_statistics.py`, `validate.py`, yeni testler, benchmark `--variants`/`volume`/`classification`, `GROUP_OUTPUT_FORMAT.md`, `GROUP_BEHAVIOR_README.md` ve görseller, bu belge |

## 7. Doruk ile konuşulacaklar

Önerilen çıktı formatı ve açık sorular: [GROUP_OUTPUT_FORMAT.md](GROUP_OUTPUT_FORMAT.md).

1. Saat düzeltmesi `crowd_simulation/retarget` tarafında henüz yok (`zoneinfo` ya da Pasifik dönüşümü bulunmuyor). E1 pilotundan önce eklenmeli.
2. Grup olaylarının binder'a hangi biçimde gireceği. G2 şu an `events-<hafta>.jsonl` (roster, 30 dk pencere, `anchor_place`) bekliyor ve bunu eski dedektörlerden üretiyor. Grup motifleri bu girdinin yerine ya da yanına nasıl konacak?
3. Mekân tablosu: binder'ın bölgeleri (R) ile `place_id`'ler aynı düzeyde mi? Plan 42 mekân diyor, bizim tablo oda düzeyinde 603 mekân.
4. 10 dakikalık loglama: dwell W1 ve zamanlama metriklerine etkisi.
5. Mevcut kodda sosyal grup çıktısının tek tüketicisi `social-behavior-library` (`evidence.fit_graph`): 2 saatlik dilim × boyut bandı başına snapshot/geçiş sayımları, 8 elle yazılmış davranış kartına destek ağırlığı olarak. Ömür, mekân sırası, üyelik değişimi ve cihaz başına companion sayısı hiçbir yerde kullanılmıyor. `crowd_simulation/retarget` sosyal grup girdisi almıyor (oradaki "group" kimlik birleştirme). Yol haritasında binder için "ortak grup olayının üyelerini birlikte ata" maddesi var (`behaviour-retargeting-todo.md`, WI-5) ama yazılmamış: kimde, hangi girdi formatını bekliyor?
6. Group-size ve lifetime dağılımlarının E1'de gerçek ve simülasyon tarafında aynı detector'la ölçülmesi.
