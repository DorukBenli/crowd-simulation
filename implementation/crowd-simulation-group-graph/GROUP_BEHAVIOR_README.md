# Grup davranışı örüntüleri: Wi-Fi loglarından grup motiflerine

Bu klasördeki yeni hat, Wi-Fi loglarından **zaman içindeki grup davranışlarının tekrar eden yapısını** çıkarıyor:

- hangi tip mekânda,
- kaç kişi,
- ne kadar süre,
- birlikte nereye gidiyorlar,
- kim ayrılıyor ya da katılıyor,
- ne sıklıkla.

Amaç gözlenen olayları yeniden oynatmak değil. Simülasyondaki binder'ın yeni bir kampüse bağlayabileceği **mekân tipi düzeyinde grup motifleri ve oranlar** üretmek. Hat yalnızca eş-bulunmayı (co-presence) ölçüyor; sohbet ya da arkadaşlık iddiası yok.

Ayrıntılar için:
- kod ve kararlar: [HANDOFF-group-pipeline.md](HANDOFF-group-pipeline.md);
- çıktı formatı ve gerekçesi: [GROUP_OUTPUT_FORMAT.md](GROUP_OUTPUT_FORMAT.md).

## 1. Hat

![Grup davranışı hattı A–H](docs/group-behavior/1-pipeline.svg)

| Aşama | Dosya | Ne yapar |
|---|---|---|
| Girdi | `place_map.py` | Her AP için mekân, tip (derslik, kafe, yurt…), bölge ve bina. Kampüse özgü tek girdi bu tablo; başka bir kampüse geçerken kod değil tablo değişiyor. |
| A | `episodes.py`, `cohorts.py` | İki cihazın aynı yerde kesintisiz geçirdiği süre (episode). Her episode için kalabalık, geliş/gidiş, öncesi/sonrası ve sansür bilgisi. Her hafta aynı saatte aynı odada tekrar eden etkinlikler (dersler, cohort). |
| B | `groups.py` | Her episode'a etiket: `passive`, `scheduled` ya da `coordinated`. |
| C | `groups.py` | Yalnızca coordinated episode'lardan grup kurma; oluşma, katılma, ayrılma, birlikte hareket ve dağılmayı izleme. |
| D | `segments.py` | Grubu bölge segmentlerine bölme. Kimlikler atılıyor, üyeler anonim rollere dönüşüyor. |
| E | `motifs.py` | Tekrar eden yapıları motif olarak toplama; destek eşiğini geçenleri dışa aktarma. |
| F | `motifs.py` + `--exposure` | Motif başına oluşma oranı ve görülme oranı (100 cihaz-saat başına). |
| G | `group_statistics.py` | Boyut, ömür, köken → hedef, katılım payı. Gerçek ve simüle veri aynı kodla ölçülüyor. |
| H | `validate.py` | Yapay grup benchmark'ı, gerçek hafta sağlık kontrolü, haftayı dışarıda bırakma (held-out). |

Bütün eşikler önceden elle konmuş; öğrenen bir model yok. Test haftalarına (14 ve 21 Kasım 2016) dokunulmadı. Eski dedektörler (`build_graph.py`, `recurrence_graph.py`) değiştirilmedi, baseline olarak duruyorlar.

## 2. Sınıflandırma: grubu dersten ve kalabalıktan ayırmak

![Bir öğle arasının etiketlenmesi](docs/group-behavior/2-classification.svg)

Ham episode'ların çoğu grup değil, aynı ortamda bulunmak. 40 kişilik bir ders tek başına 780 çift üretiyor. Bu yüzden her episode üç sınıftan birine giriyor:

| Sınıf | Anlamı | Simülasyonda nereden gelir |
|---|---|---|
| `passive` | Tesadüfen aynı kalabalıkta | Bireysel motiflerden kendiliğinden oluşur |
| `scheduled` | Aynı derste | Bireysel motifler ve ders programı |
| `coordinated` | Birlikte hareket eden grup | **Bu hattın grup motifleri** |

Koordinasyon kanıtları şunlar:
- birlikte yer değiştirme;
- birlikte gelme;
- birlikte gitme;
- 10 dakika içinde eşzamanlılık.

Her kanıt **kalabalığa göre ağırlıklandırılıyor** (`min(1, 5/(n−1))`, eşik 10). 50 kişinin aynı anda çıktığı ders çıkışı neredeyse hiç puan getirmiyor; iki kişinin sakin bir kafeye birlikte geçmesi tam puan getiriyor.

Şu an kullanılan ayar **v4-direct**: yalnızca o günün doğrudan kanıtı sayılıyor, önceki haftalardaki buluşmalar puana katılmıyor. Gerçek veride episode'ların %1,0'ı coordinated, %10,1'i scheduled, %88,9'u passive çıkıyor.

## 3. Bir olaydan motife

![Bir olaydan motife ve binder'ın kullanımı](docs/group-behavior/3-motif.svg)

1. **Segmentleme.** Her grup izi bölge segmentlerine bölünüyor. Bölge düzeyinde çalışmanın nedeni şu: yurtta aynı katta AP değiştirmek yer değiştirme sayılmamalı.
2. **Yapısal anahtar.** Her olaydan, içinde en az bir coordinated segment olan 1–4 segmentlik pencereler alınıyor. Anahtar üç parçadan oluşuyor:
   - **mekân tipleri;**
   - **slotlar:** aynı yere dönüş aynı slot;
   - **segment başına bulunma:** roller kanonik sıralı; önce erken bulunanlar, ayrılan hep aynı rol.

   Ayrılma, katılma ve birlikte hareket bu bulunma listelerinden türetiliyor; böylece boyutlar, roller ve olaylar her zaman tutarlı.
3. **Destek eşiği.** Bir motifin dışa aktarılması için en az 20 roster-gün, 5 farklı cihaz ve 3 farklı tarih gerekiyor.
4. **Motifte saklananlar:**
   - başlangıç türlerinin dağılımı;
   - iki oran;
   - en fazla 128 **bütün** zamanlama örneği. Başlangıç saati, segment süreleri ve ayrılma anı birlikte örneklenir, böylece aralarındaki ilişki korunur.

**İki oranın farkı:**

| Oran | Ne sayar | Binder ne için kullanır |
|---|---|---|
| `rates.formation` | Bu motifle **başlayan** ve oluşumu gözlenmiş gruplar | "Kaç grup oluşturayım?" |
| `rates.occurrence` | Bütün görülmeler, uzun grupların içindekiler dahil | "Bu yapı ne sıklıkla görülüyor?" |

İkisinin paydası aynı: ilk mekân tipinde, aynı saat bandında ve gün tipinde geçirilen cihaz-saat. Oranlar cihaz-saat başına olduğu için yeni kampüsün ajan sayısına göre ölçekleniyor.

## 4. Gerçek veride ne çıktı

![Geçici kütüphanenin sonuçları](docs/group-behavior/4-results.svg)

Geçici kütüphane 3 eğitim haftasından (24 Ekim – 13 Kasım 2016) üretildi:

- **Kapsam:** 43.867 grup olayı, 316 motif.
- **Grup boyutu:** Grupların büyük çoğunluğu iki kişilik (%83), üç kişilikler %15.
- **Ömür:** Ortanca 50 dakika.
- **En sık iki segmentli motifler:** yurt › yurt (farklı kat ya da blok), yurt › kafe, derslik › derslik, koridor ↔ bilinmeyen mekân.
- **Ayrılma/katılma örnekleri:**
  - yurtta 3 kişiden biri ayrılıyor, 2'si birlikte devam ediyor (399 roster-gün);
  - dersten 3 kişi çıkıyor, biri ayrılıyor, 2'si başka dersliğe gidiyor (251).
- **Kararlılık:** Haftalar birbirine çok benziyor (dizi JSD 0,010). Bir hafta dışarıda bırakıldığında motifler o haftanın çok segmentli segmentlerinin %93'ünü, tam dizilerinin %87'sini kapsıyor. Bu yüzden şimdilik ayrı bir generative modele gerek görünmüyor.

Bu kütüphane **geçici**. Nihai deneylerde kullanılmayacak; amacı gerçek veride ne tür örüntüler çıktığını görmek.

## 5. Çıktılar

| Dosya | Kim kullanır | Paylaşılır mı |
|---|---|---|
| `group-motifs.json` | Binder (simülasyon girdisi) | Evet, kimlik yok |
| `group-statistics.json` | Gerçek ↔ simülasyon karşılaştırması | Evet |
| `validation.json` | Gürültü tabanı, kapsama | Evet |
| `group-motifs-preview.csv` | İnsan okuması | Evet |
| `exposure-*.json` | Oranların paydası | Evet |
| `instances-*.jsonl.gz`, `instances-preview.csv`, `.member-salt` | Yerel analiz | **Hayır**: gerçek kişilerin olayları |

Geçici dosyalar `output/group-trial/provisional-zone/` altında. `output/` git'e girmiyor.

## 6. Nasıl çalıştırılır

`wifi_project` klasöründen. Önce mekân tablosunu üret:

```bash
python3 implementation/crowd-simulation-group-graph/place_map.py --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --output output/group-trial/place-map-sabanci.csv --anchors output/group-trial/anchors-2016-11-07.json.gz --occupancy output/group-trial/occupancy-2016-11-07.json.gz
```

Her eğitim haftası için grupları ve olayları çıkar (örnek: 7 Kasım):

```bash
python3 implementation/crowd-simulation-group-graph/groups.py --input ~/Downloads/1617Güz_SabanciWifiLogs.csv --week 2016-11-07 --variant v4-direct --place-map output/group-trial/place-map-sabanci.csv --segment-level zone --output output/group-trial/provisional-zone/groups-v4direct-2016-11-07.json --instances output/group-trial/provisional-zone/instances-2016-11-07.jsonl.gz --exposure output/group-trial/provisional-zone/exposure-2016-11-07.json
```

Motifleri, istatistikleri ve doğrulamayı üret:

```bash
cd output/group-trial/provisional-zone && python3 ../../../implementation/crowd-simulation-group-graph/motifs.py --instances instances-*.jsonl.gz --exposure exposure-*.json --output group-motifs.json
```

```bash
cd output/group-trial/provisional-zone && python3 ../../../implementation/crowd-simulation-group-graph/group_statistics.py --instances instances-*.jsonl.gz --exposure exposure-*.json --groups-reports groups-v4direct-*.json --output group-statistics.json
```

```bash
cd output/group-trial/provisional-zone && python3 ../../../implementation/crowd-simulation-group-graph/validate.py --instances instances-*.jsonl.gz --groups-reports groups-v4direct-*.json --output validation.json
```

Testleri çalıştır (105 test):

```bash
cd implementation/crowd-simulation-group-graph && python3 -m unittest discover -s . -p 'test_*.py'
```

## 7. Bilinen sınırlar

- **Detector kusursuz değil.** Kalabalık kafede buluşan arkadaşlar ve ders içindeki arkadaşlar kaçabiliyor. Hiçbir varyant her senaryoda iyi değil (ayrıntılar: [HANDOFF-group-pipeline.md](HANDOFF-group-pipeline.md), bölüm 5–5d). Bu yüzden D–H aşamaları detector'dan bağımsız yazıldı; detector değişince yalnızca yeniden çalıştırılıyor.
- **Mekân tipleri eksik.** 93 AP'nin tipi bilinmiyor. Kullanım verisinden çıkarılan 35 tip önerisi (`type_source = usage`) elle doğrulanmalı.
- **Zamanlama kaba.** Loglama yaklaşık 10 dakikada bir; bunun altındaki zamanlama sinyal değil.
- **Motifler henüz simülatöre bağlı değil.** `crowd_simulation/retarget/group_binding.py` (G2) grup olaylarını eski iki dedektörden alıyor ve kaynak günün kadrosunu kopyalıyor; grup motifi okumuyor. Motiflerin G2'ye girdi olarak nasıl verileceği (rolleri ajanlara, slotları bölgelere bağlama) netleştirilecek. Bölüm 5'teki benchmark'a göre eski dedektörlerden birliktelik tarafı yerel grupları bulamıyor, hareket tarafı gürültüde çöküyor; motifler bu girdinin yerine ya da yanına konabilir.
