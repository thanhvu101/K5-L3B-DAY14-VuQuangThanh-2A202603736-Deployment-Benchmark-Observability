# Deployment Information

## Public URL
https://agent-production-35940bf6.up.railway.app

## Platform
Railway (kèm managed Redis service trong cùng project `k5-day14-agent`)

## Test Commands

### Health & Readiness Check
```bash
curl https://agent-production-35940bf6.up.railway.app/health
# Expected: {"status":"ok",...}

curl https://agent-production-35940bf6.up.railway.app/ready
# Expected: {"ready":true,"redis":true}
```

### API Test (with authentication)
```bash
# Không có API key -> 401 Unauthorized
curl -i -X POST https://agent-production-35940bf6.up.railway.app/ask \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "Hello"}'

# Có API key -> 200 OK
curl -i -X POST https://agent-production-35940bf6.up.railway.app/ask \
  -H "X-API-Key: YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "Hello"}'
```

## Environment Variables Set
- `PORT` (Railway tự cấp)
- `REDIS_URL` (`${{Redis.REDIS_URL}}`)
- `AGENT_API_KEY` (đặt trên Railway Variables, không commit lên Git)
- `ENVIRONMENT` (`production`)
- `RATE_LIMIT_PER_MINUTE` (`10`)
- `DAILY_BUDGET_USD` (`1.0`)

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
