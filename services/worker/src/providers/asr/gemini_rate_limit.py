"""Conservative shared request/input budget for all file-ASR worker processes."""

import hashlib
import time
import uuid


class GeminiRateLimiter:
    # One model-wide bucket is deliberately stricter than per-project buckets:
    # API keys do not disclose their project, and keys may share one quota.
    SCRIPT = """
local now = redis.call('TIME')
local ms = tonumber(now[1]) * 1000 + tonumber(now[2]) / 1000
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ms - 61000)
local entries = redis.call('ZRANGE', KEYS[1], 0, -1, 'WITHSCORES')
local tokens = 0
for i = 1, #entries, 2 do tokens = tokens + tonumber(string.match(entries[i], '^(%d+):')) end
if #entries / 2 < tonumber(ARGV[1]) and tokens + tonumber(ARGV[2]) <= tonumber(ARGV[3]) then
  redis.call('ZADD', KEYS[1], ms, ARGV[2] .. ':' .. ARGV[4])
  redis.call('PEXPIRE', KEYS[1], 122000)
  return 0
end
return math.max(100, tonumber(entries[2]) + 61000 - ms)
"""

    def __init__(self, redis_url: str, model: str, rpm: int, tpm: int):
        import redis

        self.client = redis.Redis.from_url(redis_url)
        self.key = "asr:gemini:budget:" + hashlib.sha256(model.encode()).hexdigest()[:20]
        self.rpm, self.tpm = rpm, tpm

    def acquire(self, seconds: float) -> None:
        # Pilot usage is ~25 audio tokens/sec. Reserve 32/sec plus overhead.
        tokens = int(seconds * 32 + 512)
        if tokens > self.tpm:
            raise ValueError("ASR chunk vượt ngân sách TPM; giảm GEMINI_ASR_CHUNK_SECONDS")
        while True:
            delay = self.client.eval(self.SCRIPT, 1, self.key, self.rpm, tokens, self.tpm, uuid.uuid4().hex)
            if not delay:
                return
            time.sleep(min(float(delay) / 1000, 1))
