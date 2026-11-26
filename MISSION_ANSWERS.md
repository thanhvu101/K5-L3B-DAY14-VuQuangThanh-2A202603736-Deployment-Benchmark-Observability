# Day 14 Lab - Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found in `01-localhost-vs-production/develop/app.py`

1. **Hardcode secret trong mã nguồn (dòng 17–18)**: `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"` bị ghi trực tiếp vào code, dễ bị lộ ngay khi push lên GitHub.
2. **Hardcode cấu hình ứng dụng (dòng 21–22)**: `DEBUG = True`, `MAX_TOKENS = 500` không đọc từ biến môi trường, không thể đổi cấu hình theo môi trường `development` / `staging` / `production`.
3. **Dùng `print()` thay cho structured logging và log lộ secret (dòng 33–38)**: In plain text bằng `print()` và thậm chí in cả `OPENAI_API_KEY` ra stdout (dòng 34).
4. **Thiếu health check và readiness endpoint (dòng 42–43)**: Không có `GET /health` hay `GET /ready`, nền tảng cloud không biết khi nào container treo hoặc chưa sẵn sàng.
5. **Bind `localhost`, cứng port và bật `reload=True` (dòng 49–53)**: `host="localhost"` khiến container không nhận kết nối từ bên ngoài, `port=8000` bỏ qua biến `PORT` do cloud cấp, và `reload=True` không phù hợp cho production.

### Exercise 1.2: Kết quả gọi bản `develop`

```bash
curl -X POST "http://localhost:8000/ask?question=Hello"
# {"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

### Exercise 1.3: Bảng so sánh Develop vs Production

| Feature | Develop (`develop/app.py`) | Production (`production/app.py` + `config.py`) | Why Important? |
|---|---|---|---|
| Config & Secrets | Hardcode trực tiếp trong code (`OPENAI_API_KEY`, `DEBUG`) | Đọc từ biến môi trường qua `Settings` (`os.getenv`) và fail-fast nếu thiếu `AGENT_API_KEY` ở production | Tránh lộ secret lên Git và đổi cấu hình dễ dàng giữa các môi trường |
| Logging | Dùng `print()` plain text, log lộ secret | Dùng `logging` format JSON (`time`, `level`, `msg`), không log secret | Dễ parse và tìm kiếm trên log aggregator (Loki, Datadog) |
| Network & Port | `host="localhost"`, `port=8000`, `reload=True` | `host="0.0.0.0"`, `port=int(os.getenv("PORT", 8000))`, `reload=settings.debug` | Bắt buộc để chạy trong container và nhận cổng động trên Railway/Render |
| Health & Lifecycle | Không có `/health`, `/ready`, không xử lý `SIGTERM` | Có `/health`, `/ready`, `lifespan` và `signal.signal(SIGTERM, ...)` | Cho phép load balancer kiểm tra tình trạng và tắt container êm không rớt request |

---

## Part 2: Docker

### Exercise 2.1: Dockerfile questions (`02-docker/develop/Dockerfile`)

1. **Base image**: `FROM python:3.11` chọn image Python 3.11 đầy đủ (~1 GB) làm nền tảng chứa sẵn hệ điều hành và Python runtime.
2. **Working directory**: `WORKDIR /app` đặt thư mục làm việc mặc định bên trong container là `/app` cho các lệnh `COPY`, `RUN`, `CMD` phía sau.
3. **Layer caching (`COPY requirements.txt` trước `COPY app.py`)**: Docker cache từng layer theo thứ tự; cài thư viện trước khi copy code giúp tận dụng cache khi chỉ sửa code Python mà không đổi `requirements.txt`.
4. **`EXPOSE 8000` và `CMD ["python", "app.py"]`**: `EXPOSE 8000` khai báo cổng ứng dụng lắng nghe (mang tính tài liệu), còn `CMD` chỉ định lệnh mặc định chạy khi container khởi động.

### Exercise 2.2: Kết quả gọi container

```bash
docker run --rm -d --name agent-dev -p 8000:8000 my-agent:develop
sleep 2
curl -X POST "http://localhost:8000/ask?question=What%20is%20Docker%3F"
# {"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
docker stop agent-dev
```

### Exercise 2.3: Image size comparison (đo bằng `docker images my-agent`)

- **Develop (`my-agent:develop`)**: `1.67 GB` (content size `426 MB`) — dùng `python:3.11` single-stage.
- **Production (`my-agent:advanced` / `06-lab-complete` multi-stage)**: `240 MB` (content size `57.4 MB`) trên mẫu Part 2 và `238 MB` trên Part 6 (`python:3.11-slim` multi-stage).
- **Chênh lệch**: giảm từ `1.67 GB` xuống `240 MB`, tiết kiệm **~85.6%** dung lượng nhờ multi-stage build (bỏ `gcc`/build tools) và base image `python:3.11-slim`.

### Exercise 2.4: Kiến trúc Docker Compose stack (`02-docker/production/`)

- **Services**: `nginx` (cổng `80`/`443`, reverse proxy & load balancer) → `agent` (FastAPI chạy nội bộ cổng `8000`, kết nối `redis` và `qdrant` qua network `internal`) → `redis` (cache/rate limit) & `qdrant` (vector DB cho RAG).
- Chỉ `nginx` mở cổng ra ngoài, `agent`, `redis`, `qdrant` nằm hoàn toàn trong mạng nội bộ `internal`.

---

## Part 3: Cloud Deployment (CP6 — Deploy Agent Part 6)

### Exercise 3.1: Railway deployment

- **URL**: https://agent-production-35940bf6.up.railway.app
- **Kiểm tra CP6**: `GET /health` → `200`, `GET /ready` → `200` (kết nối Redis thành công), `POST /ask` không key → `401`, `POST /ask` có `X-API-Key` → `200`.
- **Screenshot**: `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png`

### Exercise 3.2 & 3.3: So sánh cấu hình & Cloud Run CI/CD

- **`railway.toml` vs `render.yaml`**: `railway.toml` dùng định dạng TOML ngắn gọn (`[build] builder = "DOCKERFILE"`, `[deploy] healthcheckPath = "/health"`), còn `render.yaml` dùng YAML khai báo đầy đủ hơn (service, runtime, env vars với `sync: false`/`generateValue: true`, hoặc kèm luôn managed Redis service trong Blueprint).
- **Cloud Run pipeline (`03-cloud-deployment/production-cloud-run/cloudbuild.yaml` & `service.yaml`)**: Khi push lên nhánh `main`, Cloud Build chạy tuần tự 4 bước: chạy `pytest` trong container Python slim (`test`), build Docker image gắn tag `$COMMIT_SHA` và `latest` (`build`), push image lên Container Registry (`push`), rồi gọi `gcloud run deploy` triển khai lên Cloud Run ở region `asia-southeast1`. File `service.yaml` khai báo IaC với `minScale: 1` để tránh cold start, `maxScale: 10`, `containerConcurrency: 80`, và lấy secret từ Google Secret Manager.

---

## Part 4: API Security

### Exercise 4.1–4.3: Test results (`curl -i`)

**1. Part 4 Develop (`AGENT_API_KEY=secret-key-123 python app.py`) — Thiếu API key (`401`) và Đúng API key (`200`):**

```http
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```

```http
HTTP/1.1 200 OK
content-type: application/json

{"question":"Hello","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

**2. Part 4 Production (JWT `POST /auth/token` với `student`/`demo123`, giới hạn 10 req/phút) — Vòng lặp 12 requests:**

```text
Request 1 -> HTTP 200
Request 2 -> HTTP 200
Request 3 -> HTTP 200
Request 4 -> HTTP 200
Request 5 -> HTTP 200
Request 6 -> HTTP 200
Request 7 -> HTTP 200
Request 8 -> HTTP 200
Request 9 -> HTTP 200
Request 10 -> HTTP 200
Request 11 -> HTTP 429
Request 12 -> HTTP 429
```

Output `curl -i` khi chạm rate limit (`429`):

```http
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
retry-after: 59
content-type: application/json

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

### Exercise 4.4: Cost guard implementation

- **Rate limiting** bảo vệ tốc độ gọi (số request trong một cửa sổ thời gian), còn **Cost guard** bảo vệ ngân sách tiền (tổng token/chi phí USD theo ngày hoặc tháng). Cần cả hai vì kẻ xấu vẫn có thể gửi request dưới ngưỡng rate limit nhưng nhồi prompt rất dài để đốt tiền API LLM.
- Cách cài đặt trong `04-api-gateway/production/cost_guard.py` (và dùng Redis ở Part 6): trước khi gọi LLM, gọi `check_budget()` kiểm tra tổng chi phí hiện tại so với `DAILY_BUDGET_USD` (vượt ngưỡng trả `402 Payment Required`); sau khi LLM trả lời, tính chi phí từ `input_tokens` và `output_tokens` rồi cộng dồn bằng `record_cost()`.

---

## Part 5: Scaling & Reliability

### Exercise 5.1–5.5: Implementation notes & `test_stateless.py`

- **Liveness (`/health`) vs Readiness (`/ready`)**: `/health` kiểm tra tiến trình còn sống hay không (nếu lỗi, nền tảng restart container). `/ready` kiểm tra khả năng nhận traffic (khi mới khởi động, đang shutdown, hoặc Redis mất kết nối thì trả `503` để load balancer ngừng gửi request mới vào, nhưng không restart container gây restart storm).
- **Graceful shutdown**: Khi nhận `SIGTERM`, ứng dụng đặt cờ sẵn sàng về `False`, chờ các request đang xử lý (`in_flight`) hoàn thành rồi mới thoát với exit code `0`.
- **Kết quả chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` và `python test_stateless.py` (cổng `8080`, `POST /chat`):**

```text
Session ID: d2e8326b-ab1f-4ada-9df2-42b7287a1aeb

Request 1: [instance-0f5ac0]
Request 2: [instance-66edf4]
Request 3: [instance-5c5bb6]
Request 4: [instance-0f5ac0]
Request 5: [instance-66edf4]

Total requests: 5
Instances used: {'instance-5c5bb6', 'instance-0f5ac0', 'instance-66edf4'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

Nginx điều phối 5 request vòng tròn qua cả 3 container agent khác nhau, nhưng lịch sử 10 message (5 lượt hỏi-đáp) vẫn được giữ nguyên vẹn vì toàn bộ state session được lưu tập trung trong Redis.

---

## Part 6: Final Project (`06-lab-complete/`) — `check_production_ready.py`

```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 41/41 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

---

## AI Log

- **Mục đích dùng AI**: Hỗ trợ hoàn thiện các `TODO` trong `06-lab-complete/` (cấu hình Redis client không crash khi khởi động, sliding window rate limiter, cost guard, JSON formatter, multi-stage Dockerfile, graceful shutdown), chạy kiểm tra các bài lab Part 1–7, và tổng hợp số liệu đo thực tế vào tài liệu.
- **Tự kiểm tra & xác minh**: Chạy `python check_production_ready.py` đạt `PASS 12/12` (`41/41 checks passed`, Docker image `238 MB`, `docker stop` `0.4s`), chạy trực tiếp `curl -i` cho Part 4 (`401`, `200`, `429`), và chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` + `test_stateless.py` cho Part 5.
