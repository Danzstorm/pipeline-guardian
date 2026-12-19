"""Simulador local determinista. No invoca servicios de nube ni un LLM."""
import sys
from pathlib import Path
import json
from decimal import Decimal
mode=sys.argv[1] if len(sys.argv)==2 else ''
print('Simulación local | Sin llamadas a GCP ni a Gemini')
if mode=='503':
    pedidos={}
    for i,status in enumerate([503,200],1):
        print(f'Intento {i}: HTTP {status} simulado')
        if status==503:
            print('No hubo escritura. Se permite un reintento del mismo lote.')
            continue
        rows=Path(__file__).with_name('fixtures').joinpath('A.ndjson').read_text().splitlines()
        for _ in range(2):
            for r in rows:
                p=json.loads(r)['payload']
                pedidos[p['order_id']]=Decimal(str(p['total_amount']))
    print('Al repetir el lote:',len(pedidos),'pedidos únicos. Total S/',sum(pedidos.values()))
elif mode=='esquema':
    print('Lote / lectura original / lectura compatible')
    import comprobar
    print('Total válido A + B: S/',Decimal(comprobar.check('A',True))+Decimal(comprobar.check('B',True)))
elif mode=='volumen':
    expected,received=10000,1000
    drop=1-received/expected
    print(f'Esperados: {expected} | Recibidos: {received} | Caída: {drop:.0%}')
    if drop>=.5: print('Publicación bloqueada. Verificar paginación y pedir confirmación al origen.')
else: sys.exit('Uso: python demo.py 503 | esquema | volumen')
