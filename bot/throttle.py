import random, time
from typing import Tuple

class Throttler:
    def __init__(self, base_delay: Tuple[float, float]):
        self.base = base_delay
    def human_delay(self, a=None, b=None):
        lo, hi = (a, b) if a and b else self.base
        time.sleep(random.uniform(lo, hi))
