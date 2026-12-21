import dataclasses
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any


@dataclass
class BilkaDataClass:
    """What the client returns. `dict(obj)` gives its fields, nested ones too.

    Its fields and properties are public. Its `from_*` constructors and `_raw` read Bilka's
    answers as they are today, and are internal: they change when Bilka does.
    """

    def __iter__(self) -> Iterator[tuple[str, Any]]:
        for f in dataclasses.fields(self):
            if f.name == "_raw":
                continue
            value = getattr(self, f.name)
            if isinstance(value, BilkaDataClass):
                value = dict(value)
            elif isinstance(value, list):
                value = [dict(item) if isinstance(item, BilkaDataClass) else item for item in value]
            yield f.name, value
