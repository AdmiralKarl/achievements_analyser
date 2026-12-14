-- Token bucket for RedisTokenBucket.acquire(). Redis runs a script atomically, so two workers never take the same token.
-- KEYS[1] bucket (hash: tokens, ts), KEYS[2] cooldown, KEYS[3] calls of the day
-- ARGV[1] calls per second, ARGV[2] capacity, ARGV[3] TTL of the day counter (s), ARGV[4] TTL of the bucket (ms)
-- Returns {1, calls today} or {0, milliseconds to wait}.

-- The clock of Redis, so all workers agree on the time
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)

local cooldown = redis.call('PTTL', KEYS[2])
if cooldown > 0 then return {0, cooldown} end

local rate = tonumber(ARGV[1])
local capacity = tonumber(ARGV[2])
local state = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(state[1])
local ts = tonumber(state[2])
if tokens == nil or ts == nil then tokens = capacity; ts = now end

-- Refill for the time since the last call, never above the capacity
tokens = math.min(capacity, tokens + (now - ts) * rate / 1000)
local acquired = tokens >= 1
if acquired then tokens = tokens - 1 end
redis.call('HSET', KEYS[1], 'tokens', tostring(tokens), 'ts', now)
-- A bucket unused this long would be full anyway
redis.call('PEXPIRE', KEYS[1], tonumber(ARGV[4]))

if not acquired then return {0, math.ceil((1 - tokens) * 1000 / rate)} end

local calls = redis.call('INCR', KEYS[3])
if calls == 1 then redis.call('EXPIRE', KEYS[3], tonumber(ARGV[3])) end
return {1, calls}
