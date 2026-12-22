"""Cola del broker en Redis (ya en el stack): un ZSET con la hora a la que toca cada mensaje (reintentos con espera
creciente) y una lista de fallidos. `MemoryQueue` es la misma interfaz para pruebas."""
import time

import redis

from app.config import REDIS_URL

QUEUE, DEAD = "wa:queue", "wa:dead"


class RedisQueue:
    def __init__(self, url: str = REDIS_URL):
        self.r = redis.Redis.from_url(url, socket_connect_timeout=2)

    def push(self, message_id: str, delay: float = 0) -> None:
        self.r.zadd(QUEUE, {message_id: time.time() + delay})

    def ensure(self, message_id: str) -> None:
        """Lo encola solo si no estaba: no adelanta un reintento que ya espera."""
        self.r.zadd(QUEUE, {message_id: time.time()}, nx=True)

    def pop_due(self, limit: int = 10) -> list[str]:
        due = self.r.zrangebyscore(QUEUE, 0, time.time(), start=0, num=limit)
        # ZREM devuelve 1 solo para quien lo saca: con varios workers, cada mensaje lo procesa uno
        return [m.decode() for m in due if self.r.zrem(QUEUE, m)]

    def dead(self, message_id: str) -> None:
        self.r.rpush(DEAD, message_id)


class MemoryQueue:
    def __init__(self):
        self.items: dict[str, float] = {}
        self.dead_ids: list[str] = []

    def push(self, message_id: str, delay: float = 0) -> None:
        self.items[message_id] = time.time() + delay

    def ensure(self, message_id: str) -> None:
        self.items.setdefault(message_id, time.time())

    def pop_due(self, limit: int = 10) -> list[str]:
        due = [m for m, at in sorted(self.items.items(), key=lambda kv: kv[1]) if at <= time.time()][:limit]
        for m in due:
            del self.items[m]
        return due

    def dead(self, message_id: str) -> None:
        self.dead_ids.append(message_id)
