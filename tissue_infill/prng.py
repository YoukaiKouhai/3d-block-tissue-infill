"""Mulberry32 with unsigned 32-bit overflow. Divide by 2**32 for [0, 1)."""

MASK = 0xFFFFFFFF


class Mulberry32:
    def __init__(self, seed: int):
        if type(seed) is not int or not 0 <= seed <= MASK:
            raise ValueError("seed must be an unsigned 32-bit integer")
        self.state = seed

    def uint32(self) -> int:
        self.state = (self.state + 0x6D2B79F5) & MASK
        t = self.state
        t = ((t ^ (t >> 15)) * (t | 1)) & MASK
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & MASK)) & MASK
        return (t ^ (t >> 14)) & MASK

    def random(self) -> float:
        return self.uint32() / 4294967296
