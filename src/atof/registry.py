import json
from dataclasses import dataclass
from .package_data import read_text

@dataclass(frozen=True)
class Feature:
    id: str
    name: str
    trigger: str
    implemented: bool
    classification: str

class FeatureRegistry:
    def __init__(self):
        raw=json.loads(read_text("catalog/features.json"))
        self._features={x['id']:Feature(**x) for x in raw}
        if not self._features or len(self._features) != len(raw):
            raise ValueError('Feature catalog requires nonempty, distinct feature IDs')

    def all(self):
        return list(self._features.values())

    def get(self, identifier):
        return self._features[identifier]
