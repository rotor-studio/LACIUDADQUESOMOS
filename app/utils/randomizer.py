from __future__ import annotations

import random


def generate_value(minimum: int, maximum: int) -> int:
    low = min(minimum, maximum)
    high = max(minimum, maximum)
    return random.randint(low, high)
