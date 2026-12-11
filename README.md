# Metin İncelemesi

Codex ve Claude Code içinde bir belgeyi, kopyalanmış olabileceğini düşündüğünüz kaynaklarla karşılaştırın. Eklenti iki metindeki eşleşen pasajları, sözcük konumlarını ve belge içinde kapladıkları oranı döndürür. Türkçe ve İngilizce yazım için ayrıca deneysel bir AI skoru verir.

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

> Metin İncelemesi ile rapor.pdf dosyasını kaynak.docx ile karşılaştır. Birebir eşleşmeleri iki taraftaki başlangıç sözcükleriyle göster. Sözcükleri kısmen değiştirilmiş olabilecek pasajları da ayrı bir listede incele.

**Belge klasörünü kendiniz seçmek için** eklentiyi MCP sunucusu olarak da ekleyebilirsiniz. Aşağıdaki komutlardan kullandığınız istemciye uygun olanı çalıştırın ve klasör yolunu değiştirin. Bu seçenek marketplace kurulumunun alternatifidir.

```sh
codex mcp add metin-inceleme -- uvx --from git+https://github.com/resisco-software/metin-inceleme-mcp.git@v0.1.0 metin-inceleme-mcp --root "C:/Belgeler"
claude mcp add --scope local metin-inceleme -- uvx --from git+https://github.com/resisco-software/metin-inceleme-mcp.git@v0.1.0 metin-inceleme-mcp --root "C:/Belgeler"
```

Dosyalar için klasör sırasıyla `--root`, `METIN_INCELEME_ROOT`, `CLAUDE_PROJECT_DIR` veya sunucunun çalışma dizininden alınır. İstemci farklı bir dizinde başlıyorsa `--root` seçeneğini kullanın. [Codex MCP kılavuzu](https://developers.openai.com/codex/mcp) · [Claude Code MCP kılavuzu](https://code.claude.com/docs/en/mcp)

## Sonuçları okuma

- **Kaynak benzerliği** en az sekiz ardışık ortak sözcüğün belge içinde kapladığı paydır. Büyük/küçük harf ve noktalama farklılıkları normalleştirilir. Aynı sözcük iki kaynakta geçse de toplamda yalnız bir kez sayılır. Kaynak eklenmediğinde yüzdelik alan boş kalır. Yüzde sıfır, verilen kaynaklarda bu uzunlukta eşleşme bulunamadığını gösterir. Doğru atıf yapılmış alıntılar da eşleşebilir.
- **İnceleme adayları** isteğe bağlıdır. Araç, en az dört ortak içerik sözcüğü olan pasajları iki kümenin kesişim/birleşim oranıyla sıralar. Eşik 0,45’tir. Kaynak başına en çok üç örneğin metnini ve konumunu verir. Benzer konu da aday üretebilir. Farklı sözcüklerle tamamen yeniden anlatılmış bir fikir gözden kaçabilir. Bu öneriler için bağımsız isabet ölçümü yapılmamıştır.
- **AI yazım skoru** yalnızca incelenen metnin dil özelliklerine göre 0–100 arasında hesaplanır. En az 50 sözcük gerekir. Türkçe için v2, İngilizce için v1 kullanılır. Kaynakların değişmesi skoru etkilemez. Skor, metnin AI tarafından yazılan yüzdesini ölçmez ve tek başına yazarlığı kanıtlamaz.

## Araçlar

| Araç | Girdi | Çıktı |
| --- | --- | --- |
| `compare_files` | Bir belge yolu ve en çok sekiz kaynak yolu. PDF, DOCX, UTF-8 TXT ve Markdown | Benzerlik, kaynak numaraları, karşılıklı pasajlar ve yazım skoru |
| `compare_texts` | Belge metni ve `name`, `text` alanları olan kaynak listesi | Aynı analiz |

Her iki araçta da `language` değeri `auto`, `tr` veya `en` olabilir. Adayları açmak için `include_candidates=true`, yalnızca yazım skorunu istemek için `sources=[]` kullanın. Sözcük konumları 1’den başlar. Dosya başına 8 MiB ve metin başına 600.000 karakter sınırı vardır. Taranmış PDF için OCR çıktısı gerekir.

Dosya aracında yalnızca seçtiğiniz dosyalar yerel olarak açılır. MCP istemcisi sonuçları ve dönen kısa pasajları görür. Yapıştırılan metinler de istemcinin konuşma bağlamına girer. Eklenti sohbet geçmişi toplamaz, dosyaları kalıcı olarak saklamaz ve kullanıcı metinleriyle kendiliğinden eğitim yapmaz.

## Model kaynakları ve geliştirme

Belge çözümleme, birebir eşleştirme ve iki dilin katsayıları Metin İncelemesi web uygulamasının aynı sürümünden alınmıştır. v1 etiketli Türkçe ve İngilizce metinlerle, v2 ayrıca haberlerin eğitim bölümüyle eğitildi. v2’nin akademik İngilizce paragraflarda daha düşük sonuç vermesi nedeniyle İngilizcede v1 korunmuştur. Depoda çalıştırılabilir model katsayıları bulunur. [Etiketli metinler](https://huggingface.co/datasets/aycabostancioglu/Arabic-English-Turkish-AI-Human-Text) · [Haber veri kümesi](https://huggingface.co/datasets/tum-nlp/neural-news-benchmark)

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```
