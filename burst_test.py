import urllib.error
import urllib.request
from collections import Counter

codes = []
for i in range(30):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:8080/burst{i}", timeout=5) as response:
            codes.append(response.status)
    except urllib.error.HTTPError as error:
        codes.append(error.code)

print("30 rapid requests ->", dict(Counter(codes)))