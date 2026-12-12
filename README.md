# AI Product Spec Extractor & Interactive BI Dashboard

**Live Streamlit App:** https://ai-appuct-spec-extractor-vi6rt6iwmnjgmaqfv9bwtu.streamlit.app/

An end-to-end Applied AI & Data Engineering pipeline that transforms noisy Thai e-commerce hardware SKU titles into strictly validated specifications using **Google Gemini API** + **Pydantic v2** guardrails, exports formatted multi-sheet `OpenPyXL` workbooks, and serves real-time pricing analytics via an interactive **Streamlit + Plotly** dashboard.

![Dashboard Preview](assets/spec-extractor-preview.png)

---

## Key Engineering Highlights & Evaluation Metrics

1. **Typed Pydantic v2 Guardrails (`schema.py`)**:
   - Enforces domain literals (`Notebook`, `MacBook`, `Mac mini`, `Desktop`, `Tablet`, `Accessory`), positive numeric constraints (`gt=0`, upper-bound guards), uppercase brand canonicalization, and unit normalization (`1TB` → `1024` GB, `"13-inch"` → `13.0`).
   - Blocks malformed JSON and out-of-range hallucinations (`4/4` adversarial payload tests rejected).
2. **100-SKU Ground-Truth Benchmark (`eval/evaluate_extraction.py`)**:
   - Evaluated across **100 real Thai IT catalog SKUs (600 attribute slots, 8 brands)**:
     - **Pydantic Schema Pass Rate:** `100.0%` (`100 / 100` SKUs)
     - **Audited Field Extraction Accuracy:** `100.0%` (`600 / 600` attribute slots; `100.0%` zero-hallucination `null` precision on unspecified RAM/SSD fields)
     - **LLM + Pydantic vs. Heuristic Regex Baseline:** Outperforms regex on ambiguous chassis/motherboard codes (`100.0%` vs `89.0%` on `screen_inch`, e.g., resolving `ASUS ROG STRIX G16 G614PM` to `16.0"` where naive regex misparses `G614` as `14.0"`).
3. **Batch Throughput & Cost Efficiency (`enrich_pipeline.py`)**:
   - Batches `batch_size=20` SKUs per request with exponential-backoff retries (`2s / 4s / 8s`), cutting HTTP round-trips by **95%** (`50` calls per `1,000` SKUs vs `1,000` single-item calls; estimated **`~$0.028` per 1,000 SKUs** on Gemini 2.5 Flash).
4. **Resilient Zero-Secret Dashboard Fallback (`dashboard.py`)**:
   - Resolves bundled sample data paths deterministically via `os.path.dirname(os.path.abspath(__file__))`, booting cleanly on Streamlit Community Cloud without requiring API secrets at view time.

---

## Run Locally & Verify Evaluation

```bash
pip install -r requirements.txt

# 1. Run the 100-SKU Ground-Truth & Pydantic Guardrail Benchmark
python3 eval/evaluate_extraction.py

# 2. Launch Interactive Streamlit + Plotly Dashboard
streamlit run dashboard.py

# 3. (Optional) Run live Gemini Batch Extraction on custom Excel input
cp .env.example .env  # set GEMINI_API_KEY=...
python3 enrich_pipeline.py
```
