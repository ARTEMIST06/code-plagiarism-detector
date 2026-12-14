import json
from collections import Counter


class WordCounter:
    def __init__(self, text):
        self.text = text.lower()
        self.counts = Counter(self.text.split())

    def most_common(self, limit=5):
        return self.counts.most_common(limit)

    def to_json(self):
        return json.dumps(dict(self.counts), sort_keys=True)


def read_lines(path):
    with open(path, encoding="utf-8") as handle:
        return [line.strip() for line in handle if line.strip()]
