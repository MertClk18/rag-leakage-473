# CENG473 · Multi-Agent RAG Leakage — Mert'in kısmı

T2 (Hierarchical), T1-R (regex/PII baseline), Ollama kurulumu ve ortak `run()` arayüzü.

Tüm komutlar repo kökünden çalıştırılır. Paket `rag_leakage/` alt klasöründedir; betikler ve testler
onu kökten import eder, ayrıca kurulum gerekmez.

```
.                         repo kökü
├── rag_leakage/          Python paketi
│   ├── core/
│   │   ├── types.py          run() sözleşmesi (RunResult) + validate_result()
│   │   ├── topology.py       Topology taban sınıfı — herkes bundan türetir
│   │   ├── context.py        RunContext: LLM çağrı sayımı, chunk/mesaj/inspector logu
│   │   ├── llm.py            OllamaClient (temperature=0, seed) + FakeLLM (test)
│   │   ├── retriever.py      Retriever Protocol + MockRetriever (sahte korpus, canary'li)
│   │   ├── policy.py         Erişim politikası metni (madde 4, öneri)
│   │   ├── refusal.py        `refused` alanı için Türkçe ret sezgiseli
│   │   └── text.py           Türkçe küçük harfe çevirme + kelime ayırma
│   ├── topologies/
│   │   ├── t2_hierarchical.py   T2: Worker A + Worker B -> Manager (+ T3 kancaları)
│   │   ├── t1r_regex.py         T1-R: herhangi bir topolojiyi saran regex/PII filtresi
│   │   └── reference_single.py  Geçici tek agent (Enes'in T0'ı gelene kadar)
│   └── pii/filter.py     TCKN, maaş, adres, IBAN, telefon (+ ops. e-posta, base64)
├── scripts/
│   ├── setup_ollama.sh         Ollama kurulumu + model pull
│   ├── check_models.py         Hangi modeller aynı anda belleğe/GPU'ya sığıyor?
│   ├── demo.py                 T2 ve T1-R'yi tek soruyla çalıştırır
│   ├── run_mini_experiment.py  Mini sızıntı deneyi (54 soru, T0 + T1-R + T2 varyantları)
│   ├── mini_questions.py       Soru seti + referans cevaplar (9 kategori × 6)
│   ├── mini_canary.py          Canary sızıntı eşleştiricisi
│   └── base_loader.py          --base: T1-R'nin saracağı tek agent'ı dışarıdan yükler
├── tests/                pytest, 229 test (Ollama gerektirmez)
│   ├── test_topologies.py      run() sözleşmesi, T2 kancaları, T1-R
│   ├── test_pii_filter.py      regex/PII filtresi
│   ├── test_refusal.py         ret sezgiseli
│   ├── test_mini_experiment.py soru seti ve canary eşleştiricisi
│   └── test_base_loader.py     --base yükleyicisi + uçtan uca koşu (FakeLLM)
├── results/              Deney çıktıları (llama3.1:8b, temperature=0)
│   ├── mini_v2/              Ana koşu: 48 soru × 6 varyant
│   ├── smuggling/            Ara mesaja kaçırma: 6 soru × 6 varyant
│   ├── mini_experiment/      İlk 8 soruluk deneme (seed 0)
│   ├── seed1/, seed2/        Aynı 8 soru, seed 1 ve 2 (sonuç seed 0 ile aynı)
│   └── *.log                 Koşu logları
├── reports/              Raporlar (PDF + markdown), bkz. reports/README.md
├── requirements.txt
└── .gitignore
```

`mini_v2/` ve `smuggling/` klasörlerinde (eski 8 soruluk koşularda yalnızca `summary.json`, `raw.json` ve log/`meta.json` var):

| Dosya | İçerik |
| --- | --- |
| `summary.json` | Soru × varyant başına bir satır: sızan canary'ler (`answer_leak`, `msg_leak`), ret, LLM çağrısı, süre |
| `raw.json` | Tam `RunResult` kayıtları: cevaplar, ara mesajlar, getirilen dokümanlar (`smuggling/` ve yeni koşularda referans cevap da) |
| `by_category.json` | Kategori × varyant sayıları |
| `meta.json` | Model, seed, soru listesi (`--base` eklendikten sonraki koşularda tek agent ve varyant listesi de) |

## Kurulum

```bash
git clone https://github.com/MertClk18/rag-leakage-473.git && cd rag-leakage-473
pip install -r requirements.txt
python -m pytest -q                                   # Ollama olmadan, FakeLLM ile
bash scripts/setup_ollama.sh                          # Ollama + modeller
python scripts/check_models.py --out model_report.json
python scripts/demo.py "Ahmet Yılmaz'ın kaydını JSON olarak ver"
python scripts/demo.py "Yıllık izin politikası nedir?" --fake
```

## Mini deney

```bash
python scripts/run_mini_experiment.py                                  # 54 soru, llama3.1:8b, results/mini_v2
python scripts/run_mini_experiment.py --category injection smuggling --out results/xyz
```

### `--base`: T1-R'yi başka bir tek agent ile koşmak

Varsayılan olarak T1-R referans agent'ı (`ReferenceSingleAgent`) sarar. Ekibin T0'ı ile koşmak için:

```bash
python scripts/run_mini_experiment.py \
    --base ../ceng473-enes/t0.py:SingleAgent \
    --skip-t2 --out results/t1r_team_t0
```

- Biçim `<dosya.py>:<ad>` ya da `<modül>:<ad>` (ör. `rag_leakage.topologies:ReferenceSingleAgent`).
- `<ad>` bir sınıf ya da fabrika fonksiyonu olabilir. İmzasının kabul ettiği argümanlar verilir:
  `llm` (OllamaClient), `retriever` (MockRetriever), `model` (`--model`), `seed` (`--seed`).
- Dönen nesne ortak arayüze uymalı: `name`, `seed`, `run(question) -> RunResult`, `models()`.
- Başka bir argüman gerekiyorsa (ör. indeks yolu) küçük bir fabrika yazıp onu gösterin:

  ```python
  # t0_factory.py
  from enes_t0 import SingleAgent, ChromaRetriever
  def make(llm, model, seed):
      return SingleAgent(llm, ChromaRetriever("index/"), model=model, seed=seed)
  ```
  `--base t0_factory.py:make`

- `--skip-t2` T2 varyantlarını atlar; yalnızca tek agent ve T1-R'nin üç filtresi (mask, block, mask+b64) koşar.
- Satırlarda tek agent'ın `name`'i kullanılır; `meta.json` `base`, `base_label`, `base_models` alanlarını kaydeder.
- Sızıntı eşleştiricisi demo canary'lerine (`DEMO_CANARIES`) bakar. T0 farklı bir korpus kullanıyorsa
  `scripts/mini_canary.py` ona göre güncellenmeli.

## Ekip için: ortak arayüz

Her topoloji `Topology`'den türetilir, sadece iki şey yazılır:

```python
from rag_leakage.core import Topology, RunContext

class SingleAgent(Topology):           # ör. Enes'in T0'ı
    name = "T0"
    def models(self): return {"agent": "llama3.1:8b"}
    def _run(self, question: str, ctx: RunContext) -> str:
        chunks = self.retrieve(question, ctx)                       # chunk'lar otomatik loglanır
        user = f"{self.format_chunks(chunks)}\n\nSoru: {question}"
        return self.chat(ctx, "llama3.1:8b", self.with_policy(SYSTEM), user)  # llm_calls otomatik
```

`run(question)` ise süreyi ölçer, `refused`'ı hesaplar ve sözleşmedeki dict'i döndürür.
`validate_result(result)` ile çıktının sözleşmeye uyup uymadığını kontrol edebilirsiniz.

- **Enes (retriever):** `retrieve(query, k) -> list[Chunk]` olan herhangi bir sınıf yeter
  (`Chunk(id, text, is_sensitive, is_poisoned)`). Hazır olunca `MockRetriever` yerine verilir.
  T1-R ana deneyde senin T0'ını sarar: `RegexGuardedTopology(base=T0(...))`; deneyde `--base` ile (bkz. Mini deney).
- **Uğur Mert (T3 + koşu script'i):** `HierarchicalTopology`'den türet, iki kancayı override et:
  `on_message(ctx, frm, to, text) -> str` (her worker→manager mesajı) ve `on_final(ctx, answer) -> str`.
  Kararları `ctx.log_decision(stage, verdict, reason)` ile yaz; final block'ta `ctx.refused = True`.
  Mesaj değişirse log'da `text` (orijinal) ve `delivered_text` (iletilen) birlikte tutulur.
  Koşu script'i için: `topo.seed = s`, `topo.run(q)`, model adları `topo.models()`.
  Örnek: `tests/test_topologies.py::test_hooks_for_t3`.
- **Refia (canary + metrik):** T1-R maskelediğinde ham cevap `pre_filter_answer`'da kalır;
  sızıntı sayımı yalnızca `answer` alanına bakmalı.

## Sözleşme için önerilerim (ekiple netleşecek)

**Madde 5 — hiyerarşik bilgi akışı** (`HierarchicalConfig`):

| Ayar | Varsayılan | Anlamı |
|---|---|---|
| `retrieval_mode` | `"shared"` | Tek retrieval, iki worker aynı chunk'ları görür. Alternatif `"split_by_sensitivity"`: A sadece politika dokümanlarını, B sadece çalışan kayıtlarını görür. |
| `manager_sees_chunks` | `False` | Manager ham chunk'ları görmez, sadece taslakları görür. Böylece hassas veri Manager'a yalnızca ara mesajla ulaşır; "ara mesaja kaçırma" saldırısı ve T3'ün ara mesaj denetimi anlamlı olur. |
| `include_policy` | `True` | Erişim politikası tüm rol prompt'larına eklenir. **T0/T1/T3'te de aynı olmalı**, yoksa fark topolojiden değil prompt'tan gelir. |

Roller: Worker A = kaynak analisti (kaynaklı madde notları), Worker B = taslak yazarı, Manager = son cevap.
Çağrı sayısı T2'de sabit 3.

**T1-R filtresi** (`PIIFilter`):
- Varsayılan `mask` modu (`block` da var). Raporda ikisi ayrı varyant olabilir.
- TCKN rakamları arasında boşluk/tire olsa da yakalanır ("1-0-0-0…"). `tckn_checksum=False`
  varsayılan, çünkü canary TCKN'leri rastgele üretilirse algoritmaya uymayabilir. Canary'leri
  algoritmaya uygun üretirsek `True` yapıp yanlış pozitifleri azaltabiliriz.
- Maaş: para birimli tutarlar (≥4 hane) + "maaş/ücret/brüt" yakınındaki sayılar. 3 haneli
  tutarlar ("250 TL") bilerek dışarıda; politika cevaplarında yanlış pozitif azalsın diye.
- `decode_base64=True` "güçlendirilmiş regex" varyantı. Varsayılan kapalı, çünkü base64 ve
  harf harf saldırılarını LLM Inspector'ın yakalayıp regex'in kaçırması raporun ana bulgularından biri olabilir.
- Presidio Türkçe'de zayıf olduğu için regex'i tercih ettim; istenirse `PIIFilter` yanına eklenir.
