

import json
from socket import *

CATEGORIAS = ['supermercado', 'farmacia', 'clinica', 'restaurante', 'transporte']
FUENTES = {'1': 'osm', '2': 'google', '3': 'bing'}


def pedir(peticion):
    """Conecta con el servidor, le envía la petición y devuelve su respuesta."""
    s = socket(AF_INET, SOCK_STREAM)
    s.connect(('localhost', 10000))
    s.sendall(peticion.encode())
    respuesta = b''
    while True:                       # la respuesta es grande: la leemos por trozos
        trozo = s.recv(4096)
        if not trozo:                 # el servidor ha cerrado la conexión: no hay más datos
            break
        respuesta += trozo
    s.close()
    return respuesta.decode()


# ---------------- PROGRAMA PRINCIPAL ----------------
try:
    # el ';' separa los campos de la petición, así que lo quitamos de lo que escribe el usuario
    nombre = input('Nombre del alojamiento: ').replace(';', ',')
    direccion = input('Dirección (calle, municipio, provincia, país): ').replace(';', ',')

    print('\nCategorías disponibles:')
    for i, c in enumerate(CATEGORIAS, start=1):
        print(' ', i, '-', c)
    texto = input('Elige los números separados por comas (Enter = todas): ')
    if texto.strip() == '':
        elegidas = CATEGORIAS
    else:
        elegidas = [CATEGORIAS[int(n) - 1] for n in texto.split(',')
                    if n.strip() in ('1', '2', '3', '4', '5')]

    if not elegidas:
        print('ERROR: no has elegido ninguna categoría válida')
    else:
        print('\nFuentes de datos: 1 - OpenStreetMap   2 - Google Maps   3 - Bing Maps')
        opcion = input('Elige una fuente (Enter = las tres): ').strip()
        fuentes = [FUENTES[opcion]] if opcion in FUENTES else list(FUENTES.values())

        for fuente in fuentes:
            print('\nPidiendo datos al servidor (' + fuente + '), puede tardar...')
            respuesta = pedir('BUSCAR;' + fuente + ';' + nombre + ';' + direccion + ';' + ','.join(elegidas))
            if respuesta.startswith('ERROR;'):
                print(respuesta)
            else:
                datos = json.loads(respuesta)
                print('Servicios recibidos:', len(datos['servicios']))
                for s in datos['servicios'][:5]:
                    print('  ', s['categoria'], '|', s['establecimiento'], '|', s['direccion'],
                          '|', s['distancia_km'], 'km |', s['tiempo_min'], 'min')
except ConnectionRefusedError:
    print('ERROR: no hay ningún servidor escuchando. Arranca primero servidor_tcp.py')
