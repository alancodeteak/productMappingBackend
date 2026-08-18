from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.publish_mapper import MappedPublishRow


def _unique_slug(catalog: Session, shop_id: str, base_slug: str) -> str:
    slug = base_slug[:120] or "product"
    candidate = slug
    n = 2
    while True:
        exists = catalog.execute(
            text(
                """
                SELECT 1
                FROM public.global_products
                WHERE scope = 'private'
                  AND owner_shop_id = CAST(:shop_id AS uuid)
                  AND slug = :slug
                LIMIT 1
                """
            ),
            {"shop_id": shop_id, "slug": candidate},
        ).first()
        if exists is None:
            return candidate
        candidate = f"{slug}-{n}"
        n += 1


def _resolve_brand_id(catalog: Session, shop_id: str, brand_label: str | None) -> str | None:
    if not brand_label:
        return None
    row = catalog.execute(
        text(
            """
            SELECT id::text
            FROM public.global_brands
            WHERE is_deleted = false
              AND lower(name) = lower(:name)
              AND (
                (scope = 'shared' AND owner_shop_id IS NULL)
                OR (scope = 'private' AND owner_shop_id = CAST(:shop_id AS uuid))
              )
            ORDER BY CASE WHEN scope = 'private' THEN 0 ELSE 1 END
            LIMIT 1
            """
        ),
        {"name": brand_label.strip(), "shop_id": shop_id},
    ).first()
    return str(row[0]) if row else None


def upsert_shop_product(
    catalog: Session,
    *,
    shop_id: str,
    mapped: MappedPublishRow,
) -> dict[str, Any]:
    row = mapped.row
    barcode = str(row["barcode"])
    name = str(row["name"])
    slug = str(row.get("slug") or "product")
    base_unit = str(row.get("baseUnit") or "each")
    unit_size = float(row.get("unitSize") or 1)
    if unit_size <= 0:
        unit_size = 1.0
    price_minor = int(row["priceMinorPerUnit"])
    offer_minor = int(row.get("offerPriceMinorPerUnit") or price_minor)
    brand_id = _resolve_brand_id(catalog, shop_id, row.get("brandLabel"))

    existing = catalog.execute(
        text(
            """
            SELECT gp.id::text AS global_product_id, sp.id::text AS shop_product_id
            FROM public.global_products gp
            LEFT JOIN public.shop_products sp
              ON sp.global_product_id = gp.id
             AND sp.shop_id = CAST(:shop_id AS uuid)
            WHERE gp.scope = 'private'
              AND gp.owner_shop_id = CAST(:shop_id AS uuid)
              AND gp.barcode = :barcode
            LIMIT 1
            """
        ),
        {"shop_id": shop_id, "barcode": barcode},
    ).mappings().first()

    if existing and existing["global_product_id"]:
        gp_id = existing["global_product_id"]
        catalog.execute(
            text(
                """
                UPDATE public.global_products
                SET name = :name,
                    base_unit = :base_unit,
                    unit_size = :unit_size,
                    global_brand_id = CAST(:brand_id AS uuid),
                    barcode = :barcode,
                    updated_at = now()
                WHERE id = CAST(:gp_id AS uuid)
                """
            ),
            {
                "name": name,
                "base_unit": base_unit,
                "unit_size": unit_size,
                "brand_id": brand_id,
                "barcode": barcode,
                "gp_id": gp_id,
            },
        )
        if existing["shop_product_id"]:
            catalog.execute(
                text(
                    """
                    UPDATE public.shop_products
                    SET status = 'active',
                        availability = 'in_stock',
                        price_minor_per_unit = :price,
                        offer_price_minor_per_unit = :offer,
                        barcode = :barcode,
                        updated_at = now()
                    WHERE id = CAST(:sp_id AS uuid)
                    """
                ),
                {
                    "price": price_minor,
                    "offer": offer_minor,
                    "barcode": barcode,
                    "sp_id": existing["shop_product_id"],
                },
            )
            return {"action": "updated", "shop_product_id": existing["shop_product_id"], "global_product_id": gp_id}

        sp_id = str(uuid.uuid4())
        catalog.execute(
            text(
                """
                INSERT INTO public.shop_products (
                  id, shop_id, global_product_id, status, availability,
                  price_minor_per_unit, offer_price_minor_per_unit, barcode,
                  created_at, updated_at
                ) VALUES (
                  CAST(:id AS uuid), CAST(:shop_id AS uuid), CAST(:gp_id AS uuid),
                  'active', 'in_stock', :price, :offer, :barcode, now(), now()
                )
                """
            ),
            {
                "id": sp_id,
                "shop_id": shop_id,
                "gp_id": gp_id,
                "price": price_minor,
                "offer": offer_minor,
                "barcode": barcode,
            },
        )
        return {"action": "inserted", "shop_product_id": sp_id, "global_product_id": gp_id}

    gp_id = str(uuid.uuid4())
    final_slug = _unique_slug(catalog, shop_id, slug)
    catalog.execute(
        text(
            """
            INSERT INTO public.global_products (
              id, scope, owner_shop_id, global_category_id, global_brand_id,
              name, slug, base_unit, unit_size, barcode, inferred, created_at, updated_at
            ) VALUES (
              CAST(:id AS uuid), 'private', CAST(:shop_id AS uuid), NULL,
              CAST(:brand_id AS uuid), :name, :slug, :base_unit, :unit_size, :barcode,
              false, now(), now()
            )
            """
        ),
        {
            "id": gp_id,
            "shop_id": shop_id,
            "brand_id": brand_id,
            "name": name,
            "slug": final_slug,
            "base_unit": base_unit,
            "unit_size": unit_size,
            "barcode": barcode,
        },
    )
    sp_id = str(uuid.uuid4())
    catalog.execute(
        text(
            """
            INSERT INTO public.shop_products (
              id, shop_id, global_product_id, status, availability,
              price_minor_per_unit, offer_price_minor_per_unit, barcode,
              created_at, updated_at
            ) VALUES (
              CAST(:id AS uuid), CAST(:shop_id AS uuid), CAST(:gp_id AS uuid),
              'active', 'in_stock', :price, :offer, :barcode, now(), now()
            )
            """
        ),
        {
            "id": sp_id,
            "shop_id": shop_id,
            "gp_id": gp_id,
            "price": price_minor,
            "offer": offer_minor,
            "barcode": barcode,
        },
    )
    return {"action": "inserted", "shop_product_id": sp_id, "global_product_id": gp_id}
