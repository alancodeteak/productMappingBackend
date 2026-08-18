from __future__ import annotations

from collections import defaultdict

from app.models.product import Product


def block_key(product: Product, prefix_len: int) -> str:
    brand = product.normalized_brand or (product.normalized_name or "")[:prefix_len] or "UNKNOWN"
    size = product.size or ""
    unit = product.unit or ""
    return f"{brand}|{size}|{unit}"


def generate_candidate_pairs(
    products: list[Product],
    *,
    max_block_size: int,
    prefix_len: int,
) -> list[tuple[Product, Product]]:
    """Generate pairs inside attribute blocks. Avoids full N×N comparison."""
    usable = [p for p in products if p.normalized_name]
    groups: dict[str, list[Product]] = defaultdict(list)
    for product in usable:
        groups[block_key(product, prefix_len)].append(product)

    prefix_groups: dict[str, list[Product]] = defaultdict(list)
    for product in usable:
        prefix = (product.normalized_name or "")[:prefix_len]
        if prefix:
            prefix_groups[f"prefix:{prefix}"].append(product)

    pairs: list[tuple[Product, Product]] = []
    seen: set[tuple[str, str]] = set()

    for block_products in list(groups.values()) + list(prefix_groups.values()):
        chunks = _split_block(block_products, max_block_size, prefix_len)
        for chunk in chunks:
            for i, left in enumerate(chunk):
                for right in chunk[i + 1 :]:
                    key = (left.id, right.id) if left.id < right.id else (right.id, left.id)
                    if key in seen:
                        continue
                    seen.add(key)
                    pairs.append((left, right))
    return pairs


def _split_block(products: list[Product], max_block_size: int, prefix_len: int) -> list[list[Product]]:
    if len(products) <= max_block_size:
        return [products]
    finer: dict[str, list[Product]] = defaultdict(list)
    extra = max(4, prefix_len + 4)
    for product in products:
        finer[(product.normalized_name or "")[:extra]].append(product)
    chunks: list[list[Product]] = []
    for group in finer.values():
        if len(group) <= max_block_size:
            chunks.append(group)
        else:
            for i in range(0, len(group), max_block_size):
                chunks.append(group[i : i + max_block_size])
    return chunks
