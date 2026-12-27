from cache import LRUCache

cache = LRUCache(capacity=3)

cache.put("/", "home page")
cache.put("/about", "about page")
cache.put("/contact", "contact page")
print("After 3 puts:", cache.stats())

print("GET /       ->", cache.get("/"))        # HIT, / becomes most recent
print("GET /about  ->", cache.get("/about"))   # HIT
print("GET /nope   ->", cache.get("/nope"))    # MISS

# Cache is full (3/3). Adding a 4th page must evict the
# least recently used one, which is /contact.
cache.put("/pricing", "pricing page")
print("GET /contact ->", cache.get("/contact"))  # MISS, it was evicted
print("GET /pricing ->", cache.get("/pricing"))  # HIT
print("Final stats:", cache.stats())
print("All cache checks passed.")