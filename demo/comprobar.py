"""Simula el contrato de estos ejemplos. No ejecuta BigQuery ni ADK."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
import json
def check(batch,patched):
    data=(Path(__file__).parent/'fixtures'/f'{batch}.ndjson').read_text().splitlines()
    rows=[json.loads(x) for x in data]
    assert len(rows)==2 and len({r['payload']['order_id'] for r in rows})==2
    total=Decimal(0)
    for r in rows:
        p=r['payload']
        assert r['batch_id']==batch and p['currency']=='PEN' and p['status']=='completed'
        field='amount' if patched and r['source_version']==2 else 'total_amount'
        try: total+=Decimal(str(p[field]))
        except (InvalidOperation,KeyError): return 'BLOQUEADO'
    return f'{total:.2f}'
for batch,expected in [('A',('150.00','150.00')),('B',('BLOQUEADO','200.00')),('C',('BLOQUEADO','BLOQUEADO'))]:
    result=tuple(check(batch,patched) for patched in (False,True))
    if result!=expected: raise ValueError((batch,result))
    print(batch, *result)
