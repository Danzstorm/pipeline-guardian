"""Consola de votación del expositor, sin red ni API."""
from pathlib import Path
import sys,subprocess
cases={
 '503':('La API falló antes de escribir. ¿Cómo seguimos?', ['Repetir el mismo lote','Crear pedidos nuevos','Modificar el SQL'],1,'El primer intento no escribió. Usamos las mismas claves al recuperar el lote.'),
 'esquema':('El importe cambió de nombre. ¿Qué revisarías primero?',['Reemplazar todo NULL por cero','Comprobar moneda e impuestos en el contrato','Omitir el control de nulos'],2,'El contrato v2 confirma el total final en soles. Se admiten ambas versiones y se rechaza N/D.'),
 'volumen':('Solo llegaron 1.000 de 10.000 pedidos. ¿Qué hacemos?',['Publicar ahora','Completar los pedidos con el promedio','Pausar y contrastar el conteo con el comercio'],3,'La caída por sí sola no determina la causa. Hay que revisar la paginación y confirmar las ventas.')}
mode=sys.argv[1] if len(sys.argv)>1 else ''
if mode not in cases: sys.exit('Uso: python votar.py 503 | esquema | volumen')
q,options,answer,why=cases[mode]
print('DevFest Lima   /   Simulación local\n\n'+q)
for n,opt in enumerate(options,1): print(n, opt)
choice=input('\n¿Qué opción eligió la sala? [1/2/3] ').strip()
while choice not in ('1','2','3'): choice=input('Elige 1, 2 o 3: ').strip()
print('Coincide con la política.' if int(choice)==answer else 'La política de la tienda elige la opción '+str(answer)+'.')
print(why,flush=True)
subprocess.run([sys.executable,str(Path(__file__).with_name('demo.py')),mode],check=True)
