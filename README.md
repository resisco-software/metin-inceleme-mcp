# Metin İncelemesi

Codex ve Claude Code içinde bir belgeyi seçtiğiniz kaynaklarla karşılaştırın. Eklenti, eşleşen pasajları ve bu pasajların belgedeki payını gösterir. Türkçe ve İngilizce düz yazı için deneysel bir AI yazım raporu da üretir.

Kurulum yapmadan kullanmak için belgeyi tarayıcınızda açabilirsiniz. Belge ve kaynaklar kendi cihazınızda işlenir. Raporu PDF olarak indirip paylaşabilirsiniz. [Web uygulamasını aç](https://resisco-software.github.io/metin-inceleme-mcp/)

## Kurulum

Bilgisayarınızda Git ve `uvx` komutları bulunmalı. İlk çalıştırmada `uvx` sunucuyu ve Python bağımlılıklarını indirir. [uv kurulumu](https://docs.astral.sh/uv/getting-started/installation/)

**Codex**

```sh
codex plugin marketplace add resisco-software/metin-inceleme-mcp
codex plugin add metin-inceleme@resisco-metin
```

**Claude Code**

```sh
claude plugin marketplace add resisco-software/metin-inceleme-mcp
claude plugin install metin-inceleme@resisco-metin
```

Yeni bir oturumda belgelerin bulunduğu projeyi açın. Örneğin şöyle isteyebilirsiniz.

> Metin İncelemesi ile rapor.pdf dosyasının AI göstergesini ver. Raporda işaretlenen pasajları göster. Ayrıca kaynak.docx ile eşleşen bölümleri karşılaştır.

**Belge klasörünü kendiniz seçmek için** eklentiyi MCP sunucusu olarak da ekleyebilirsiniz. Aşağıdaki komutlardan kullandığınız istemciye uygun olanı çalıştırın ve klasör yolunu değiştirin. Bu seçenek marketplace kurulumunun alternatifidir.

```sh
codex mcp add metin-inceleme -- uvx --from git+https://github.com/resisco-software/metin-inceleme-mcp.git@v0.3.0 metin-inceleme-mcp --root "C:/Belgeler"
claude mcp add --scope local metin-inceleme -- uvx --from git+https://github.com/resisco-software/metin-inceleme-mcp.git@v0.3.0 metin-inceleme-mcp --root "C:/Belgeler"
```

Dosyalar için klasör sırasıyla `--root`, `METIN_INCELEME_ROOT`, `CLAUDE_PROJECT_DIR` veya sunucunun çalışma dizininden alınır. İstemci farklı bir dizinde başlıyorsa `--root` seçeneğini kullanın. [Codex MCP kılavuzu](https://developers.openai.com/codex/mcp) · [Claude Code MCP kılavuzu](https://code.claude.com/docs/en/mcp)

## Sonuçları okuma

- **Kaynak benzerliği** en az sekiz ardışık ortak sözcüğün belge içinde kapladığı paydır. Büyük/küçük harf ve noktalama farklılıkları normalleştirilir. Aynı sözcük iki kaynakta geçse de toplamda yalnız bir kez sayılır. Kaynak eklenmediğinde yüzdelik alan boş kalır. Yüzde sıfır, verilen kaynaklarda bu uzunlukta eşleşme bulunamadığını gösterir. Doğru atıf yapılmış alıntılar da eşleşebilir.
- **İnceleme adayları** isteğe bağlıdır. Araç, en az dört ortak içerik sözcüğü olan pasajları iki kümenin kesişim/birleşim oranıyla sıralar. Eşik 0,45’tir. Kaynak başına en çok üç örneğin metnini ve konumunu verir. Benzer konu da aday üretebilir. Farklı sözcüklerle tamamen yeniden anlatılmış bir fikir gözden kaçabilir. Bu öneriler için bağımsız isabet ölçümü yapılmamıştır.
- **Olası AI yazımı** modelin işaretlediği cümlelerdeki sözcüklerin değerlendirilen düz yazıdaki payıdır. Kaynak yüklemek isteğe bağlıdır. En az 300 sözcüklük düz yazı gerekir. Belgedeki toplam sözcük sınırı 30.000’dir. Model cümleleri yaklaşık 100 sözcüklük bağlamda değerlendirir. Bu bağımsız modelin yazar veya üretim yöntemi hakkındaki tahmini hatalı olabilir.

| AI göstergesi | Raporun anlamı |
| --- | --- |
| `0%` | Model uygun düz yazıda olası AI üretimi bulmadı. |
| `*%` | İşaretlenen pay sıfırdan büyük ve %20’nin altında. Yüzde ve AI pasajları gizlidir. |
| `20%`–`100%` | İşaretlenen düz yazının tam sayıya yuvarlanan yüzdesi ve pasajların konumları gösterilir. |
| Ölçülmedi | Dil, uygun düz yazı miktarı veya belge uzunluğu nedeniyle AI raporu üretilemedi. |

Yüzdelik aralıklar Turnitin’in yayımladığı gösterim kuralını izler. Modeller ve kaynak koleksiyonları bağımsızdır. [Turnitin AI raporu kılavuzu](https://guides.turnitin.com/hc/en-us/articles/22774058814093-Using-the-AI-Writing-Report)

v0.3.0, bütünüyle AI ile üretilen AI01 belgesinde `32%`, insan yazımı PLOS ONE makalesinde `*%` verdi. Önceki sürüm iki belgede de `*%` göstermişti. AI01, modelin bir belgedeki AI payını ne kadar düşük tahmin edebildiğine bir örnektir. [AI01 araştırması](https://link.springer.com/article/10.1007/s40979-026-00226-w) · [PLOS ONE makalesi](https://doi.org/10.1371/journal.pone.0249286)

## Araçlar

| Araç | Girdi | Çıktı |
| --- | --- | --- |
| `compare_files` | Bir belge yolu ve en çok sekiz kaynak yolu. PDF, DOCX, UTF-8 TXT ve Markdown | Benzerlik, kaynak numaraları, karşılıklı pasajlar ve AI göstergesi |
| `compare_texts` | Belge metni ve `name`, `text` alanları olan kaynak listesi | Aynı analiz |

Her iki araçta da `language` değeri `auto`, `tr` veya `en` olabilir. Adayları açmak için `include_candidates=true`, yalnızca AI raporu için `sources=[]` kullanın. `writing.display` kullanıcıya gösterilecek metindir. `writing.percent` yıldızlı veya ölçülemeyen sonuçta `null` değerindedir. `writing.highlights` yalnız sayısal pozitif raporda belge konumlarını ve ilk 12 pasajın kısa alıntısını içerir. Sözcük konumları 1’den başlar. Karakter aralıkları normalleştirilmiş belgede sıfırdan başlar ve bitişi hariç tutar. Dosya başına 8 MiB ve metin başına 600.000 karakter sınırı vardır. Taranmış PDF için OCR çıktısı gerekir.

Dosya aracında yalnızca seçtiğiniz dosyalar yerel olarak açılır. MCP istemcisi sonuçları ve dönen kısa pasajları görür. Yapıştırılan metinler de istemcinin konuşma bağlamına girer. Eklenti sohbet geçmişi toplamaz, dosyaları kalıcı olarak saklamaz ve kullanıcı metinleriyle kendiliğinden eğitim yapmaz.

## Model kaynakları ve geliştirme

Web uygulaması ve eklenti aynı katsayıları kullanır. v3, 5.400 Türkçe ve 7.160 İngilizce etiketli belgede eğitildi. Sözcüklerin, sözcük çiftlerinin ve sözcük sonlarının ağırlıkları, üslup özellikleriyle birlikte öğrenildi. Modeller yüklenen dosyaları yerel olarak puanlar. Kullanıcı belgeleri eğitim kümesine eklenmez.

%20 ve üzerindeki sayısal uyarı ölçütünde Türkçe ana testte 80 AI haberinin 73’ü ve 142 insan metninin hiçbiri işaretlendi. İngilizcede 232 AI metninin 196’sı ve 312 insan metninin altısı sayısal uyarı aldı. Uzun İngilizce akademik kontrolde 39 AI belgesinin yalnız 16’sı sayısal eşiği geçti. İnsanların yazdığı 39 makalenin 36’sında `*%` görüldü. Farklı Türkçe kaynaklar ve karışık yazarlı belgeler ayrı değerlendirildi. Türkçe tezler için doğruluk oranı henüz ölçülmedi. [Eğitim ve sınama yöntemi](training/README.md) · [Belge türüne göre bütün ölçümler](training/evaluation.json)

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```
