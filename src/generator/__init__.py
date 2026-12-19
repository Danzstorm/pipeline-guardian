"""Deterministic source data for the demonstration batches."""

_BATCHES = {
    "A": (1, ("100.00", "50.00")),
    "B": (2, ("159.90", "40.10")),
    "C": (2, ("159.90", "N/D")),
}


def generate_batch(batch: str) -> list[dict]:
    """Return new records without touching the filesystem or external services."""
    if batch not in _BATCHES:
        raise ValueError(f"Unknown batch: {batch}")
    version, amounts = _BATCHES[batch]
    rows = []
    for index, amount in enumerate(amounts, 1):
        payload = {"order_id": f"{batch}{index}", "currency": "PEN", "status": "completed"}
        if version == 1:
            from decimal import Decimal
            payload["total_amount"] = int(Decimal(amount))
        else:
            payload["amount"] = amount
        rows.append({"batch_id": batch, "source_version": version, "payload": payload})
    return rows
