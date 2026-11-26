# Benchmark & Observability Report — Day 14

> Mọi con số dưới đây được trích trực tiếp từ `reports/*.json`, `benchmark-results/*.csv` và log thực tế khi chạy stack.

**Họ tên:** Vũ Quang Thanh  
**Ngày chạy:** 2026-11-26  
**Môi trường:** Ubuntu Linux, Python 3.13 (`.venv`), Docker Engine 29.10.1

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | `< 500 ms` | Đảm bảo 95% người dùng nhận phản hồi dưới nửa giây khi không rơi vào tail latency |
| Error rate `/ask` | `< 2.0 %` | Phù hợp với ngưỡng lỗi upstream giả lập (~1%), đảm bảo error budget hợp lý |
| Accuracy trên golden dataset | `≥ 80 %` | Đảm bảo chất lượng trả lời của RAG agent trước khi cho phép deploy |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.78 | 190.4 | 220.0 | 1677.3 | 0.67% | ✅ PASS |
| 10 | 37.30 | 190.0 | 221.3 | 1700.9 | 1.00% | ✅ PASS |
| 50 | 106.64 | 197.1 | 249.5 | 1705.5 | 0.67% | ✅ PASS |
| 100 | 72.81 | 365.7 | 3101.0 | 3337.2 | 0.33% | ❌ FAIL |

**Nhận xét:** RPS tăng từ `4.78` (`c=1`) lên `37.30` (`c=10`) và đạt đỉnh `106.64` (`c=50`), nhưng đến `c=100` thì RPS tụt xuống `72.81` và `p95` vọt lên `3101.0 ms` (vượt SLO `500 ms`). Nguyên nhân là ở concurrency quá cao trên 1 process uvicorn local, các request phải xếp hàng chờ xử lý nên tail latency và độ trễ tổng thể tăng phi tuyến.

### 2.2 Tail latency (`--requests 300 --concurrency 20`)

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 192.5 | 217.7 | 227.0 |
| 0.03 (mặc định) | 218.2 | 222.4 | 1674.7 |
| 0.1 | 340.0 | 1691.9 | 1719.0 |

**Nhận xét:** `p99` (và khi tỷ lệ chậm lên 10% là cả `p95`) nhạy cảm nhất với các request chậm bất thường: từ `227.0 ms` ở `0%` nhảy vọt lên `1674.7 ms` chỉ với `3%` request chậm. Trong khi đó `avg` chỉ tăng nhẹ từ `192.5 ms` lên `218.2 ms`, che giấu hoàn toàn trải nghiệm tệ của nhóm người dùng đuôi, nên SLO không được đặt theo average.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 57.2 | 109.1 | 112.7 |
| Tổng cost (USD) | $0.000406 | $0.000762 | $0.000782 |
| Cost / câu đúng (USD) | $0.00040575 | $0.00003627 | $0.00003400 |
| Quality gate | ❌ FAIL | ✅ PASS | ✅ PASS |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry về JWT (chữ ký số, thời gian hết hạn `exp`, so sánh với API key) vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` và đồng bộ sang `production/utils/mock_llm.py` |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry về Kubernetes HPA (scale theo CPU, memory và custom metrics) vào `KNOWLEDGE_BASE` |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**  
Agent `v2` có thêm bước retrieval nên `Avg tokens / câu` tăng gần gấp đôi (`57.2` → `109.1–112.7`) và tổng chi phí tăng gần gấp đôi, nhưng độ chính xác tăng từ `4.3%` lên `100.0%`. Nhờ vậy **cost / câu đúng** của `v2` (`$0.00003400`) rẻ hơn khoảng **12 lần** so với `v1` (`$0.00040575`).

---

## 4. Observability stack (production)

Unit test alert rules (`promtool test rules /p/alert_rules_test.yml`): **SUCCESS**.

### 4.1 Screenshot

- [x] `screenshots/grafana-dashboard.png` — Dashboard Grafana khi đang có tải (thấy rõ Golden Signals)
- [x] `screenshots/jaeger-slow-trace.png` — Một trace chậm trong Jaeger (thấy span nào chiếm thời gian)
- [x] `screenshots/jaeger-error-trace.png` — Một trace lỗi trong Jaeger (có event `exception`)
- [x] `screenshots/prometheus-alert-firing.png` — Trang Alerts của Prometheus với ít nhất 2 alert đang **firing**

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | `35s` | Error rate (Golden Signals) |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | `1m10s` | Latency p95 / p99 |
| C | `LLM_MODEL=mock-llm-large` | Không có (xanh) | Chưa chạy riêng | Cost USD/giờ & LLM p95 |
| D | `docker pause` 1 instance | Không có (xanh) | Chưa chạy riêng | Instances up |
| E | `AGENT_VERSION=v1` | Không có (xanh) | — | Retrieval hit ratio & Tokens/s |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**  
Các metric hạ tầng (CPU, HTTP status 200, latency) đều bình thường khi chất lượng câu trả lời giảm, nên phải kết hợp **eval tự động trên golden dataset trong CI/CD** (quality gate trước khi deploy) và theo dõi các chỉ số đặc thù của RAG/LLM như `retrieval_hit_ratio`, phản hồi người dùng (thumbs up/down) hoặc LLM-as-a-judge sampling.

### 4.3 Debug bằng trace

Mẫu dòng log JSON thực tế có `trace_id` ghi nhận từ `agent-1`:

```json
{"ts": "2026-11-26T10:31:45.420766+00:00", "level": "INFO", "service": "observable-agent", "instance": "71b334382518", "event": "llm_call", "trace_id": "7c073384aa5c2e63721764b1e6f2b61a", "span_id": "16c3bc4fb82213da", "request_id": "8e4636e2afb9", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 81, "output_tokens": 46, "cost_usd": 4e-05, "llm_ms": 187.0}
```

*(Khi mở Jaeger chụp ảnh trace chậm nhất theo `Longest First`, điền thêm `trace_id` và tổng ms của trace chậm đó vào đây nếu muốn đối chiếu trực tiếp với ảnh chụp.)*

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Số liệu trích từ `benchmark-results/scale_1_stats.csv` và `benchmark-results/scale_3_stats.csv` (dòng `POST /ask`):

| Số instance | RPS (`POST /ask`) | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 60.24 | 190 | 230 | 1700 | 70 / 7175 (~0.98%) |
| 3 | 59.81 | 190 | 230 | 1700 | 78 / 7126 (~1.09%) |

**Giải thích kết quả:** Scale từ `1` lên `3` instance không làm giảm `p95` (`230 ms`) hay `p99` (`1700 ms`) và RPS giữ nguyên quanh `~60 req/s`. Lý do là với mô hình bất đồng bộ (`async`) và tải `100` users trong `locustfile.py` (có `wait_time`), 1 container `agent` chưa bị quá tải CPU, nên nút thắt nằm ở **độ trễ gọi LLM giả lập (`MOCK_LATENCY_MS` + `MOCK_SLOW_RATE`)**, không phải ở số lượng instance app server.

---

## 6. Kết luận

- **3 điều học được về benchmark & observability:**
  1. Không bao giờ đánh giá hiệu năng chỉ bằng latency trung bình (`avg`); phải dùng `p95` / `p99` để phát hiện tail latency.
  2. Eval trên golden dataset với quality gate và chỉ số `cost / câu đúng` giúp cân bằng rõ ràng giữa độ chính xác và chi phí khi nâng cấp RAG.
  3. Metrics (Prometheus/Grafana), Traces (OpenTelemetry/Jaeger) và JSON Logs gắn `trace_id` bổ trợ cho nhau để khoanh vùng nhanh lỗi thuộc về app, load balancer hay LLM upstream.
- **Nếu đưa agent này lên production thật, cần thêm metric / alert nào nữa?**  
  Thêm giám sát ở tầng Load Balancer/Gateway (bắt lỗi `502`/`504` mà container agent không tự đếm được), metric theo dõi tỷ lệ hit cache Redis, và cảnh báo chất lượng (retrieval hit ratio tụt bất thường hoặc điểm eval online giảm).
