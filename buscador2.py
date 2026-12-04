import json
import time
from math import radians, sin, cos, asin, sqrt

import requests

# ---------------- CONFIGURACIÓN ----------------
HEADERS = {"User-Agent": "proyecto-atd-estudiante"}
SERVIDORES = ["https://overpass-api.de/api/interpreter",
              "https://overpass.kumi.systems/api/interpreter"]
VELOCIDAD = 5                  # km/h andando
FACTOR_CALLES = 1.3            # la ruta por calles es ~30 % más larga que la línea recta (1.0 = línea recta)
MAX_POR_CATEGORIA = 5        # cuántos servicios guardamos de cada tipo

# (etiqueta de OpenStreetMap, valor) -> categoría
TIPOS = {
    ("shop", "supermarket"): "supermercado",
    ("amenity", "pharmacy"): "farmacia",
    ("amenity", "clinic"): "clinica",
    ("amenity", "hospital"): "clinica",
    ("amenity", "doctors"): "clinica",
    ("amenity", "restaurant"): "restaurante",
    ("highway", "bus_stop"): "transporte",
    ("railway", "station"): "transporte",
    ("railway", "subway_entrance"): "transporte",
    ("railway", "tram_stop"): "transporte",
}


# categorías sin repetir y en orden: es el "índice" que verá el usuario
CATEGORIAS = list(dict.fromkeys(TIPOS.values()))



# ---------------- FUNCIONES ----------------
def geocodificar(direccion):
    """
    Convierte la dirección que escribe el usuario en coordenadas (latitud y longitud), usando Nominatim.
    Si no encuentra la dirección, lanza un error (no busca versiones más generales).
    """
    r = requests.get("https://nominatim.openstreetmap.org/search",
                     params={"q": direccion, "format": "json", "limit": 1},
                     headers=HEADERS, timeout=30)
    r.raise_for_status()
    datos = r.json()
    time.sleep(1)                      # Nominatim: máx. 1 petición/s
    if not datos:
        raise ValueError("No se encontró la dirección: " + direccion)
    # el último valor (True) se mantiene para que los programas de Google y Bing sigan funcionando
    return float(datos[0]["lat"]), float(datos[0]["lon"]), datos[0]["display_name"], True


def overpass(lat, lon, radio, categorias):
    
    """
    Descarga de OpenStreetMap todos los supermercados, farmacias, clínicas, restaurantes y paradas que hay alrededor
    de esas coordenadas. Si un servidor falla, prueba con el otro.
    """
    filtros = "".join(f'nwr["{k}"="{v}"](around:{radio},{lat},{lon});'
                      for (k, v), c in TIPOS.items() if c in categorias)
    consulta = f"[out:json][timeout:60];({filtros});out center;"
    for servidor in SERVIDORES:
        try:
            r = requests.get(servidor, params={"data": consulta},
                             headers=HEADERS, timeout=60)
            r.raise_for_status()
            return r.json()["elements"]
        except requests.exceptions.RequestException:
            pass                           # probamos con el siguiente servidor
    raise RuntimeError("Overpass no respondió")



def distancia_km(lat1, lon1, lat2, lon2):
    
    """
    Calcula la distancia en línea recta entre dos puntos con la fórmula de Haversine.
    Se usa para medir del alojamiento a cada servicio.
    """
    
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * 6371 * asin(sqrt(a))





#----- funciones para poner la dirección del establecimiento encontrado en el json-----
def direccion_de(etiquetas):  
    
    '''
    Saca la dirección (calle y número) de los datos que ya trae el servicio. 
    Es rápida, pero muchos servicios no la traen.
    '''
    
    """Dirección 'Calle, número' a partir de las etiquetas del sitio (o None si no la trae)."""    # preguntamos a 
    calle = etiquetas.get("addr:street")  # bucamos la calle en el diccionario
    if not calle:
        return None  # si no está devolvemos None
    numero = etiquetas.get("addr:housenumber")  # busca el número del portal
    return calle + ", " + numero if numero else calle  # si hay número del portal lo devuelve, si no devuelve solo la calle


def direccion_inversa(lat, lon):
    
    '''
    Para los servicios que no traen dirección, le pregunta a Nominatim qué calle y número hay en sus coordenadas.
    Es más lenta (1 segundo por servicio).
    '''
    """Coordenadas -> 'Calle, número' preguntando a Nominatim (geocodificación inversa)."""
    try:
        r = requests.get("https://nominatim.openstreetmap.org/reverse",
                         params={"lat": lat, "lon": lon, "format": "json",
                                 "addressdetails": 1, "zoom": 18},
                         headers=HEADERS, timeout=30)
        r.raise_for_status()
        time.sleep(1)                      # Nominatim: máx. 1 petición/s
        a = r.json().get("address", {})
    except requests.exceptions.RequestException:
        return None
    calle = a.get("road") or a.get("pedestrian") or a.get("footway") or ""
    if calle and "house_number" in a:
        return calle + ", " + a["house_number"]
    return calle or None

# ----------------------------------------------------------------------------------



def generar_json(nombre, direccion, radio=1000, archivo="datos_alojamiento.json", categorias=None):
    """Busca los servicios cercanos al alojamiento, guarda el JSON y lo devuelve.
    categorias: lista de categorías a buscar (None = todas).
    Lanza ValueError / RuntimeError / RequestException si algo falla."""
    if categorias is None:
        categorias = CATEGORIAS

    lat, lon, encontrada, exacta = geocodificar(direccion)

    servicios = []
    for e in overpass(lat, lon, radio, categorias):
        etiquetas = e.get("tags", {})
        # primera categoría cuyas etiquetas coinciden (o None)
        categoria = next((c for (k, v), c in TIPOS.items() if etiquetas.get(k) == v), None)
        if categoria not in categorias:    # también descarta el caso None
            continue
        # los puntos traen lat/lon; los edificios traen "center"
        lat_s, lon_s = (e["lat"], e["lon"]) if "lat" in e else (e["center"]["lat"], e["center"]["lon"])
        km = distancia_km(lat, lon, lat_s, lon_s) * FACTOR_CALLES
        servicios.append({"categoria": categoria,
                          "establecimiento": etiquetas.get("name", "Sin nombre"),
                          "direccion": direccion_de(etiquetas),
                          "lat": lat_s, "lon": lon_s,
                          "distancia_km": round(km, 2),
                          "tiempo_min": round(km / VELOCIDAD * 60, 1)})

    servicios.sort(key=lambda s: s["distancia_km"])    # más cerca primero

    # contamos cuántos hay de cada categoría elegida y nos quedamos con los más cercanos
    totales = dict.fromkeys(categorias, 0)
    seleccion = []
    for s in servicios:
        totales[s["categoria"]] += 1
        if totales[s["categoria"]] <= MAX_POR_CATEGORIA:
            seleccion.append(s)

    # a los que no traen dirección les preguntamos a Nominatim (solo a los seleccionados)
    for s in seleccion:
        if s["direccion"] is None:
            s["direccion"] = direccion_inversa(s["lat"], s["lon"]) or "Dirección no disponible"

    datos = {
        "alojamiento": {"nombre": nombre, "direccion": encontrada,
                        "lat": lat, "lon": lon, "direccion_exacta": exacta},
        "parametros": {"radio_metros": radio, "velocidad_kmh": VELOCIDAD,
                       "factor_calles": FACTOR_CALLES, "categorias": categorias},
        "totales_encontrados": totales,
        "servicios": seleccion
    }
    with open(archivo, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=4)
    return datos



# ---------- PARA QUE EL USUARIO ELIJA CATEGORÍAS------------

def elegir_categorias():
    """Muestra el índice de categorías y devuelve las que elija el usuario."""
    print("\nCategorías disponibles:")
    for i, c in enumerate(CATEGORIAS, start=1):
        print(" ", i, "-", c)
    texto = input("Elige los números separados por comas (Enter = todas): ")

    if texto.strip() == "":
        return CATEGORIAS

    elegidas = []
    for parte in texto.split(","):
        parte = parte.strip()
        if parte.isdigit() and 1 <= int(parte) <= len(CATEGORIAS):
            c = CATEGORIAS[int(parte) - 1]
            if c not in elegidas:
                elegidas.append(c)
    if not elegidas:
        raise ValueError("No elegiste ninguna categoría válida")
    return elegidas




# ---------------- PROGRAMA PRINCIPAL ----------------
if __name__ == "__main__":
    # Se ejecuta solo si lanzas este archivo directamente (F5 en Spyder)
    try:
        nombre = input("Nombre del alojamiento: ")
        direccion = input("Dirección (calle, municipio, provincia, país): ")
        categorias = elegir_categorias()
        datos = generar_json(nombre, direccion, categorias=categorias)
        print("Guardado datos_alojamiento.json con", len(datos["servicios"]),
              "servicios de:", ", ".join(categorias))
    except (ValueError, RuntimeError, requests.exceptions.RequestException) as error:
        print("ERROR:", error)