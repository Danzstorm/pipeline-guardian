"""Extracción paginada en memoria. Publica únicamente al terminar todas las páginas."""
import json
import os
import tempfile
from pathlib import Path
import httpx


def extract(client, batch, size=2, inject_503=False, expected_count=None):
    if batch not in ("A", "B", "C"):
        raise ValueError("Lote desconocido")
    page, rows, seen = 1, [], set()
    while page is not None:
        for attempt in range(2):
            params = {"batch": batch, "page": page, "size": size}
            if inject_503 and page == 1 and attempt == 0:
                params["fail"] = True
            response = client.get("/orders", params=params)
            if response.status_code != 503 or attempt == 1:
                response.raise_for_status()
                break
        body = response.json()
        if body["batch"] != batch or body["page"] != page or not body["items"]:
            raise ValueError("Página inválida")
        for row in body["items"]:
            key = row["payload"]["order_id"]
            if row["batch_id"] != batch or not key or key in seen:
                raise ValueError("Pedido duplicado o lote incorrecto")
            seen.add(key)
            rows.append(row)
        nxt = body["next_page"]
        if nxt is not None and (nxt != page + 1 or nxt > 1000):
            raise ValueError("Cursor inválido")
        page = nxt
    if expected_count is not None and len(rows) != expected_count:
        raise ValueError("El número de pedidos no coincide con el control independiente")
    return rows


def extract_and_publish(client, batch, path, inject_503=False):
    response = client.get("/manifest", params={"batch": batch})
    response.raise_for_status()
    manifest = response.json()
    if (not isinstance(manifest, dict) or manifest.get("batch_id") != batch
            or type(manifest.get("row_count")) is not int or manifest["row_count"] <= 0):
        raise ValueError("Manifiesto de origen inválido")
    data = extract(client, batch, size=1, inject_503=inject_503,
                   expected_count=manifest["row_count"])
    path = Path(path)
    content = "".join(json.dumps(r, sort_keys=True) + "\n" for r in data)
    path.parent.mkdir(parents=True, exist_ok=True)
    publish_atomic(path, content)
    return len(data)


def publish_atomic(path, content):
    """Publish one immutable batch without exposing incomplete files."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=path.parent, suffix=".tmp", delete=False) as f:
            temp = Path(f.name)
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        try:
            if os.name == "nt":
                os.rename(temp, path)
            else:
                os.link(temp, path)
        except FileExistsError:
            if path.read_text(encoding="utf-8") != content:
                raise ValueError("Contenido diferente para el mismo lote")
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("batch", choices=["A","B","C"])
    parser.add_argument("--fail-first", action="store_true")
    args = parser.parse_args()
    path = Path("local-data") / args.batch / "orders.ndjson"
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=10) as client:
        count = extract_and_publish(client, args.batch, path, inject_503=args.fail_first)
    print(count, "pedidos guardados en", path)
