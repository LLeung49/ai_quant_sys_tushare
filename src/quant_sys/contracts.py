"""Single-day raw stock slice result, not a three-projection release."""

from dataclasses import dataclass

from quant_sys.market import CanonicalBar


@dataclass(frozen=True)
class StockDayResult:
    bars: tuple[CanonicalBar, ...]
    expected: tuple[str, ...]
    missing: tuple[str, ...]
    issues: tuple[str, ...]

    @property
    def complete(self):
        return bool(self.expected) and not self.missing and not self.issues
