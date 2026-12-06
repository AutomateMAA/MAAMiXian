"""Pure resource and round planning. No device access."""
from dataclasses import dataclass
import re


def integer(text: str) -> int:
    text = str(text).strip().replace(' ', '').replace(',', '')
    if not re.fullmatch(r'[0-9]+', text):
        raise ValueError(f'无法确认数字: {text!r}')
    return int(text)


@dataclass
class Plan:
    enabled: bool = False
    limit: int = 0
    rounds: int = 0

    def can_accelerate(self) -> bool:
        return self.enabled and (self.limit == 0 or self.rounds < self.limit)

    def batch(self, tickets: int, accelerators: int = 0) -> int:
        if tickets < 0 or accelerators < 0:
            raise ValueError('道具计数不能为负')
        size = min(4, tickets)
        if self.can_accelerate() and accelerators > 0:
            size = min(size, accelerators)
        return size

    def validate_cost(self, cost: int, available: int) -> None:
        if not self.can_accelerate() or not 1 <= cost <= 4 or cost > available:
            raise ValueError('加速轮次已达上限，或弹窗消耗量超过库存')

    def acknowledge(self, before: int, after: int, cost: int) -> None:
        self.validate_cost(cost, before)
        if before - after != cost:
            raise ValueError('加速道具扣除量与确认弹窗不符，停止后续加速')
        self.rounds += 1
