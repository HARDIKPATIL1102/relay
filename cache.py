import threading
import time


class Node:
    """One entry in the doubly linked list."""

    def __init__(self, key=None, value=None, expires_at=None):
        self.key = key
        self.value = value
        self.expires_at = expires_at
        self.prev = None
        self.next = None


class LRUCache:
    """Least-Recently-Used cache with TTL expiry, built from scratch.

    A hash map gives O(1) lookup by key.
    A doubly linked list keeps entries ordered by recent use:
    most recent near the head, least recent near the tail.
    Each entry also has an expiry time. After that time, get()
    treats the entry as missing and removes it, so Relay never
    serves a stale page forever.
    """

    def __init__(self, capacity, default_ttl=None):
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self.default_ttl = default_ttl
        self.map = {}
        self.head = Node()  # dummy head, most-recent side
        self.tail = Node()  # dummy tail, least-recent side
        self.head.next = self.tail
        self.tail.prev = self.head
        self.hits = 0
        self.misses = 0
        self.evictions = 0
        self.expirations = 0
        # One lock guards the whole cache: many Relay threads
        # will call get()/put() at the same time, and without
        # this they could corrupt the linked list mid-update.
        self._lock = threading.Lock()

    def _remove(self, node):
        node.prev.next = node.next
        node.next.prev = node.prev

    def _add_to_front(self, node):
        node.next = self.head.next
        node.prev = self.head
        self.head.next.prev = node
        self.head.next = node

    def _is_expired(self, node):
        return node.expires_at is not None and time.monotonic() >= node.expires_at

    def get(self, key):
        with self._lock:
            return self._get_locked(key)

    def _get_locked(self, key):
        node = self.map.get(key)
        if node is None:
            self.misses += 1
            return None
        if self._is_expired(node):
            self._remove(node)
            del self.map[key]
            self.expirations += 1
            self.misses += 1
            return None
        self.hits += 1
        self._remove(node)
        self._add_to_front(node)
        return node.value

    def put(self, key, value, ttl=None):
        with self._lock:
            self._put_locked(key, value, ttl)

    def _put_locked(self, key, value, ttl=None):
        if ttl is None:
            ttl = self.default_ttl
        expires_at = None if ttl is None else time.monotonic() + ttl

        node = self.map.get(key)
        if node is not None:
            node.value = value
            node.expires_at = expires_at
            self._remove(node)
            self._add_to_front(node)
            return
        node = Node(key, value, expires_at)
        self.map[key] = node
        self._add_to_front(node)
        if len(self.map) > self.capacity:
            lru = self.tail.prev
            self._remove(lru)
            del self.map[lru.key]
            self.evictions += 1

    def stats(self):
        with self._lock:
            return self._stats_locked()

    def _stats_locked(self):
        total = self.hits + self.misses
        hit_ratio = (self.hits / total) if total else 0.0
        return {
            "size": len(self.map),
            "capacity": self.capacity,
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
            "expirations": self.expirations,
            "hit_ratio": round(hit_ratio, 3),
        }

    def keys(self):
        """Cached keys, most recently used first (for the dashboard)."""
        with self._lock:
            result = []
            node = self.head.next
            while node is not self.tail:
                result.append(node.key)
                node = node.next
            return result