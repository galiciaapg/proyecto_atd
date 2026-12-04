# -*- coding: utf-8 -*-
"""
SERVIDOR TCP del proyecto (basado en el servidor de la práctica L8).

Petición que entiende:   BUSCAR;fuente;nombre;direccion;categorias
    fuente     = osm | google | bing
    categorias = nombres separados por comas (por ejemplo: farmacia,transporte)
Respuesta: el JSON con los resultados, o  ERROR;motivo

Hay que dejar este archivo en la MISMA carpeta que buscador2.py,
buscador_google.py y buscador_bing.py.
"""

import json
from socket import *

from buscador2 import generar_json                 # OpenStreetMap (API)
from buscador_google import generar_json_google    # Google Maps (Selenium)
from buscador_bing import generar_json_bing        # Bing Maps (Selenium)

# fuente -> función que hace la búsqueda
FUENTES = {'osm': generar_json, 'google': generar_json_google, 'bing': generar_json_bing}

socket_servidor = socket(AF_INET, SOCK_STREAM)
socket_servidor.bind(('', 10000))
socket_servidor.listen()
print('Servidor esperando peticiones en el puerto 10000 (Ctrl+C para parar)')

while True:
    (socket_conexion, direccion) = socket_servidor.accept()
    recibido = socket_conexion.recv(4096)
    recibido = recibido.decode()
    recibido = recibido.rstrip('\r\n')            # necesario para Telnet
    print('Petición recibida:', recibido)

    partes = recibido.split(';')
    if len(partes) == 5 and partes[0] == 'BUSCAR' and partes[1] in FUENTES:
        _, fuente, nombre, dire, categorias = partes
        try:
            datos = FUENTES[fuente](nombre, dire, categorias=categorias.split(','))
            respuesta = json.dumps(datos, ensure_ascii=False)
        except Exception as error:                # si algo falla, avisamos al cliente y el servidor sigue vivo
            respuesta = 'ERROR;' + str(error)
    else:
        respuesta = 'ERROR;petición no válida'

    socket_conexion.sendall(respuesta.encode())
    socket_conexion.close()                       # al cerrar, el cliente sabe que ya no hay más datos
    print('Respuesta enviada')
