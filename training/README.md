# AI yazım dedektörünü eğitme ve sınama

Her dil için sözcüklerin, ardışık sözcük çiftlerinin, sözcük sonlarının ve üslup özelliklerinin ağırlıkları etiketli metinlerden öğrenilir. Metin pencereleri 50–100 sözcüktür. Bir belgeden en çok üç pencere seçilir. Öğrenmede her kaynak ve her yazarlık sınıfı eşit toplam ağırlık alır. Çalışan dedektör yalnızca Python ve model katsayılarını kullanır.

## Ölçüm

Bir belge, en az 300 sözcüklük uygun düz yazısı varsa ve model sözcüklerin en az %20’sini işaretlerse **sayısal uyarı** alır. Bu tanım web, PDF ve MCP raporuna uygulanan kuralla aynıdır. `*%` sonuçları ayrıca sayılır. İnsan ve AI sınıflarında gerçek sözcük payını ölçen bir doğrulama için cümle düzeyinde yazarlık etiketleri gerekir. Bu deneyde etiketler belge düzeyindedir.

- Eğitim, eşik seçimi ve son test için farklı belgeler kullanılır. Haberlerde bilinen başlık grupları, RAID’de aynı kaynaktan gelen insan ve GPT-4 eşleri birlikte tutulur. Aynı metin veya eğitimle en az 23 ardışık normalleştirilmiş sözcük paylaşan sınama belgeleri elenir. Eşik seçilen belgeler ve bunlarla örtüşen metinler son teste girmez.
- Aday modelin eşiği, doğrulama belgelerinde insanlara verilen sayısal uyarıları toplamda en çok %5, en az 15 insan belgesi olan her kaynakta en çok %10 tutan seçenekler arasından seçilir. Bu sınırlar doğrulama hedefidir. Son testin hata oranları ayrıca ölçülür.
- Model geçişinde adayın doğrulama ve son testte dengeli doğruluğu artırmasına ve en az 15 insan belgesi olan ayrı akademik kontrollerde sayısal yanlış alarmın %10’u geçmemesine bakılır. Karşılamayan dilde önceki varsayılan korunur. Deneysel adayın çıktıları ayrıca incelenebilir.
- AI01 ve önceki PLOS örneği eğitim ve eşik seçiminde kullanılmaz. Uzun İngilizce makale kontrolünde AI02–AI40 ile 2018–2020 tarihli 39 PLOS ONE araştırması ayrıldı. İki grup farklı kaynaklardan gelir. Türkçede ChatGPT öncesi makale özetleri insan yanlış alarmlarını ölçer. Türkçe Claude düzenleme çiftlerinden her iki metni de 300 uygun sözcüğe ulaşan çift çıkmadı.
- İlk Türkçe aday farklı türlerdeki 80 sentetik metinden hiçbirine sayısal uyarı vermedi. Ardından aynı derlemin farklı bölümlerinden alınan 850 sentetik belge ve 275 sözcükten kısa 850 akademik insan özeti eğitime eklendi. İlk 80 belge ile ana Türkçe test bu aşamada daha önce görülmüş geliştirme kontrolleridir. Son değerlendirmede ayrı iki veri dilimi, eğitimde bulunmayan bir üreticinin öyküleri ve 2014–2018 döneminden öğrenci denemeleri ilk kez açıldı. Öğrenci denemeleri yalnız araştırma değerlendirmesinde kullanılır. [İlk deneme](initial-tr.json) · [Yeni sonuçlar](evaluation.json)
- Karışık belge deneyinde farklı yazarlardan alınan yaklaşık 200’er sözcüklük insan ve AI pasajları sırayla başa konur. Her dilde 20 belgede, gerçek AI sözcük payı ile modelin işaretlediği pay arasındaki ortalama mutlak fark hesaplanır. Türkçede yeni öyküler ile öğrenci denemeleri, İngilizcede uzun akademik metinler kullanıldı. Gerçek bir yazarın cümleleri tek tek düzenlediği süreç ayrıca doğrulanmayı gerektirir.

Belgeler, model veya üretici adlarıyla puanlanmaz. Rapor metni, Turnitin sonuçları, dosya adları ve bilinen sınıf etiketleri tahmin girdileri arasında yer almaz. Kullanıcı yüklemeleri eğitimde kullanılmaz.

Son Türkçe sınamasında yeni model, 80 sentetik düz yazının 79’una ve 80 BILGE öyküsünün 76’sına sayısal uyarı verdi. 80 insan denemesinin yedisine yanlış sayısal uyarı, 16’sına yıldız verdi. Önceki sürümde aynı sayısal sonuçlar sırasıyla 51, 47 ve 29’du. Karışık metinlerde yeni modelin ortalama mutlak yüzde hatası Türkçede 23,9, İngilizcede 27,8 puandı. Bu testlerde gerçek AI payı ortalama yaklaşık %50’ydi.

## Kaynaklar

Eğitim verilerinin sabit sürümleri ve SHA-256 özetleri `data.py` içindedir. Uzun makalelerin kimlikleri ve özetleri `external-sources.json` dosyasındadır. [Çok dilli insan ve AI metinleri](https://huggingface.co/datasets/aycabostancioglu/Arabic-English-Turkish-AI-Human-Text) · [Çok dilli haberler](https://huggingface.co/datasets/tum-nlp/neural-news-benchmark) · [Eşleştirilmiş RAID metinleri](https://huggingface.co/datasets/danielfein/raid-balanced-paired)

Bağımsız akademik kontrollerin kaynakları yayımlanmış araştırmalar ve araştırma arşivleridir. [VUB yöntemi ve paylaşılan dosyalar](https://link.springer.com/article/10.1007/s40979-026-00226-w) · [PLOS ONE](https://journals.plos.org/plosone/) · [DergiPark akademik özetleri](https://huggingface.co/datasets/musapeker/dergipark-tr-en-abstracts) · [Türkçe insan–Claude düzenleme çiftleri](https://github.com/Simya00/dergipark-llm-izi/blob/abeef4ed505facea707c8cf862f0dee85aa9768b/deney/kayit/deney_ornekleri_2026-12-04_claude_K1.json)

Türkçe kaynakların ek örneklem kimlikleri ve dosya özetleri `turkish_data.py` içindedir. Dağıtım paketine ham metinler girmez. [Türkçe sentetik düz yazı](https://huggingface.co/datasets/cturan/turkish-synthetic-corpus) · [BILGE sentetik öyküleri](https://huggingface.co/datasets/BILGEM-AI/BILGE-Synthetic-Stories) · [Bilkent Türkçe yazıları, v1](https://github.com/selimfirat/bilkent-turkish-writings-dataset)

## Yeniden çalıştırma

Depo kökünde, Python 3.11 veya üzeri bir sanal ortamda çalıştırın. İlk indirme için `OSF_VIEW_ONLY` değerini VUB makalesinde paylaşılan arşiv bağlantısındaki `view_only` değeriyle ayarlayın. Veri dizini hazırsa `--download` seçeneğini çıkarabilirsiniz.

```sh
python -m pip install -e . -r training/requirements.txt
python training/train_detector.py --language tr --data ./corpora --out ./fit --download
python training/train_detector.py --language en --data ./corpora --out ./fit
python training/stress_test.py --data ./corpora --out ./fit --download
python training/package_results.py --fit ./fit --weights ./fit/detector-v3.json --evaluation ./fit/evaluation.json
```

Her dil için ağırlıklar, seçilen eşik, üç bölümün belge özetleri ve önceki modelle karşılaştırmalı sonuçlar yazılır. Model eğitimi CPU üzerinde çalışır. İlk Türkçe adayı yeniden üretmek için farklı bir çıktı dizinine `--initial-tr` ile Türkçe eğitimi çalıştırın, İngilizce ağırlıkları oraya kopyalayın ve aynı seçenekle `stress_test.py` çalıştırın.
