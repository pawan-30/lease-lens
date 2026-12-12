## Model Benchmark Comparison

| Model | Schema Pass | Field Accuracy | Flag Recall | Human Review Acc | Avg Latency | p95 Latency | Est. Cost / 1k Leases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemini/gemini-3.5-flash-lite` | 100.0% | 100.0% | 100.0% | 100.0% | 7846 ms | 19219 ms | $0.9918 |
| `gemini/gemini-3.5-flash` | 100.0% | 100.0% | 100.0% | 100.0% | 42902 ms | 50208 ms | $4.1962 |

## Per-Case Breakdown

| Case ID | Model | Mode | Field Acc | Flag Recall | Review OK | Latency | Mismatches / Notes |
| --- | --- | --- | ---: | ---: | :---: | ---: | --- |
| `01_standard_office` | `gemini-3.5-flash-lite` | markdown | 100.0% | 100.0% | YES | 19219 ms | Exact match |
| `02_retail_high_risk` | `gemini-3.5-flash-lite` | markdown | 100.0% | 100.0% | YES | 4656 ms | Exact match |
| `03_warehouse_math_trap` | `gemini-3.5-flash-lite` | markdown | 100.0% | 100.0% | YES | 5455 ms | Exact match |
| `04_scanned_clinic_vision` | `gemini-3.5-flash-lite` | vision | 100.0% | 100.0% | YES | 6770 ms | Exact match |
| `05_real_indian_blank_template` | `gemini-3.5-flash-lite` | markdown | 100.0% | 100.0% | YES | 6115 ms | Exact match |
| `06_real_ou_hangar_27p` | `gemini-3.5-flash-lite` | markdown | 100.0% | 100.0% | YES | 4861 ms | Exact match |
| `01_standard_office` | `gemini-3.5-flash` | markdown | 100.0% | 100.0% | YES | 35776 ms | Exact match |
| `02_retail_high_risk` | `gemini-3.5-flash` | markdown | 100.0% | 100.0% | YES | 42297 ms | Exact match |
| `03_warehouse_math_trap` | `gemini-3.5-flash` | markdown | 100.0% | 100.0% | YES | 42219 ms | Exact match |
| `04_scanned_clinic_vision` | `gemini-3.5-flash` | vision | 100.0% | 100.0% | YES | 50208 ms | Exact match |
| `05_real_indian_blank_template` | `gemini-3.5-flash` | markdown | 100.0% | 100.0% | YES | 40342 ms | Exact match |
| `06_real_ou_hangar_27p` | `gemini-3.5-flash` | markdown | 100.0% | 100.0% | YES | 46567 ms | Exact match |

## Takeaway
- **Accuracy leader:** `gemini-3.5-flash-lite` (100.0% field accuracy, 100.0% human-review accuracy).
- **Speed & cost leader:** `gemini-3.5-flash-lite` avg `7846 ms`; `gemini-3.5-flash-lite` est. `$0.9918` per 1,000 leases.
