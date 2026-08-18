from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class BillingProduct:
    code: str
    name: str | None = None
    saleprice: float | None = None
    product: str | None = None
    brand: str | None = None
    unit: str | None = None


@dataclass(frozen=True)
class BillingProductBatch:
    productcode: str
    barcode: str | None = None
    salesprice: float | None = None
    quantity: float | None = None
    batch: str | None = None


class BillingConnector(ABC):
    """Vendor-agnostic billing database interface.

    Implementations may target PostgreSQL, MySQL, or SQL Server.
    Price sync must use stored billing_code → master_product_id mappings,
    not fuzzy matching.
    """

    @abstractmethod
    def get_products(self) -> list[BillingProduct]:
        raise NotImplementedError

    @abstractmethod
    def get_product_batches(self) -> list[BillingProductBatch]:
        raise NotImplementedError

    @abstractmethod
    def get_changed_products(self, since: datetime) -> list[BillingProduct]:
        raise NotImplementedError
