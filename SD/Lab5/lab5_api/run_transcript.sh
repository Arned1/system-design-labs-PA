#!/usr/bin/env bash
# Transcriere reală: Redis 7.2.5 local, fără persistență; sursa durabilă = SQLite (fixtură sintetică)
R=/home/claude/redis_build/redis-7.2.5/src
export PATH="$R:$PATH"
CACHED_AT="2026-11-30T09:46:10Z"
run() { echo "\$ $*"; "$@"; }
runq() { # afișează comanda cu JSON între apostrofuri
  local shown="$1"; shift
  echo "\$ $shown"; "$@"; }

redis-server --daemonize yes --save "" --appendonly no --port 6379 --logfile /tmp/redis.log >/dev/null
sleep 0.5
echo "=== 4.1 conexiune și persistență ==="
run redis-cli PING
run redis-cli CONFIG GET save
run redis-cli CONFIG GET appendonly

echo; echo "=== 4.2 Cazul A: Stock price (TTL simplu, EX 20) ==="
run redis-cli FLUSHALL >/dev/null
run redis-cli GET price:v1:lse:SHEL
echo "\$ python3 build_values.py price $CACHED_AT SHEL    # citește latest_price din SQLite"
VA=$(python3 build_values.py price $CACHED_AT SHEL); echo "$VA"
runq "redis-cli SET price:v1:lse:SHEL '$VA' EX 20" redis-cli SET price:v1:lse:SHEL "$VA" EX 20
run redis-cli GET price:v1:lse:SHEL
sleep 3
run redis-cli TTL price:v1:lse:SHEL

echo; echo "=== 4.3 Cazul B: Overview (stale-while-revalidate, EX 180) ==="
run redis-cli GET overview:v1:lse-main:top3
echo "\$ python3 build_values.py overview $CACHED_AT    # citește latest_price din SQLite"
VB=$(python3 build_values.py overview $CACHED_AT); echo "$VB"
runq "redis-cli SET overview:v1:lse-main:top3 '$VB' EX 180" redis-cli SET overview:v1:lse-main:top3 "$VB" EX 180
run redis-cli GET overview:v1:lse-main:top3
sleep 3
run redis-cli TTL overview:v1:lse-main:top3

echo; echo "=== 4.4 TTL nu dovedește actualitatea ==="
OLD='{"ticker":"VOD","price":"71.2","unit":"GBX","previous_close":"72.6","provider_time":"2026-11-30T08:55:00Z","cached_at":"2026-11-30T09:46:10Z","schema":1}'
runq "redis-cli SET price:v1:lse:VOD '$OLD' EX 20" redis-cli SET price:v1:lse:VOD "$OLD" EX 20
run redis-cli GET price:v1:lse:VOD
run redis-cli TTL price:v1:lse:VOD

echo; echo "=== 4.5 restart Redis (fără persistență) ==="
run redis-cli DBSIZE
run redis-cli SHUTDOWN NOSAVE
sleep 1
redis-server --daemonize yes --save "" --appendonly no --port 6379 --logfile /tmp/redis.log >/dev/null
sleep 0.5
run redis-cli DBSIZE
run redis-cli GET price:v1:lse:SHEL
redis-cli SHUTDOWN NOSAVE >/dev/null 2>&1
