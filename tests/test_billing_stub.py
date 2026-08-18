from datetime import datetime

import pytest

from app.connectors.billing.base import BillingConnector


def test_billing_connector_is_abstract():
    with pytest.raises(TypeError):
        BillingConnector()  # type: ignore[abstract]


def test_billing_connector_contract():
    assert {"get_products", "get_product_batches", "get_changed_products"} <= set(dir(BillingConnector))
    assert datetime.utcnow().year >= 2026
