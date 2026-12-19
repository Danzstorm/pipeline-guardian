"""Genera archivos de demostración sin credenciales ni paquetes externos."""
from pathlib import Path
import json
from decimal import Decimal
dest = Path(__file__).parent/'fixtures'
dest.mkdir(exist_ok=True)
for batch,version,amounts in [('A',1,['100.00','50.00']),('B',2,['159.90','40.10']),('C',2,['159.90','N/D'])]:
    rows=[]
    for i,value in enumerate(amounts,1):
        p={'order_id':f'{batch}{i}', 'currency':'PEN','status':'completed'}
        if version==1:
            p['total_amount']=int(Decimal(value))
        else:
            p['amount']=value
        rows.append({'batch_id':batch,'source_version':version,'payload':p})
    (dest/f'{batch}.ndjson').write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf8')
