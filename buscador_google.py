import json
import re
import time
from urllib.parse import quote

import requests
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

# Reutilizamos lo que ya tenemos del programa de OpenStreetMap
from buscador2 import (CATEGORIAS, FACTOR_CALLES, MAX_POR_CATEGORIA, VELOCIDAD,
                       distancia_km, elegir_categorias, geocodificar)

# ---------------- CONFIGURACIÓN ----------------
RADIO_METROS = 1000        # solo guardamos servicios a menos de esta distancia
HEADLESS = False           # True = Chrome sin ventana (mejor probar primero con False)

# texto que se escribe en el buscador de Google Maps para cada categoría
BUSQUEDAS = {
    "supermercado": "supermercado",
    "farmacia": "farmacia",
    "clinica": "clínica médica",
    "restaurante": "restaurante",
    "transporte": "parada de autobús",
}


# ---------------- FUNCIONES ----------------
def extraer_coordenadas(enlace):
    """Google guarda las coordenadas del sitio dentro del enlace: ...!3d<lat>!4d<lon>...
    Devuelve (lat, lon) o None si el enlace no las trae."""
    m = re.search(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)", enlace or "")
    return (float(m.group(1)), float(m.group(2))) if m else None


def limpiar_direccion(texto):
    """'Dirección: Carrer Major 12, Alboraya' -> 'Carrer Major 12, Alboraya'."""
    return re.sub(r"^[^:]{1,20}:\s*", "", texto or "").strip()


def crear_driver():
    """Abre Chrome controlado por Selenium."""
    opciones = webdriver.ChromeOptions()
    opciones.add_argument("--lang=es")
    opciones.add_argument("--window-size=1400,900")
    if HEADLESS:
        opciones.add_argument("--headless=new")
    return webdriver.Chrome(options=opciones)


def aceptar_cookies(driver):
    """Cierra el aviso de cookies de Google si aparece."""
    try:
        WebDriverWait(driver, 5).until(
            EC.element_to_be_clickable((By.XPATH, "//button[contains(., 'Aceptar todo')]"))).click()
    except TimeoutException:
        pass                                   # no salió el aviso


def esperar_mapa(driver):
    """Espera a que Google Maps termine de cargar después de aceptar las cookies."""
    try:
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.ID, "searchboxinput")))
    except TimeoutException:
        pass                                   # si no aparece, seguimos igualmente


def leer_lista(driver, texto, lat, lon):
    """Busca 'texto' en Google Maps centrado en (lat, lon).
    Devuelve una lista de (nombre, enlace, lat, lon) con los resultados de la lista."""
    driver.get(f"https://www.google.com/maps/search/{quote(texto)}/@{lat},{lon},16z?hl=es")
    try:
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, 'div[role="feed"]')))
    except TimeoutException:
        return []
    time.sleep(2)                              # dejamos que termine de cargar la lista

    resultados, vistos = [], set()
    for a in driver.find_elements(By.CSS_SELECTOR, 'div[role="feed"] a[href*="/maps/place/"]'):
        nombre = a.get_attribute("aria-label")
        enlace = a.get_attribute("href")
        coords = extraer_coordenadas(enlace)
        if nombre and coords and enlace not in vistos:
            vistos.add(enlace)
            resultados.append((nombre, enlace, coords[0], coords[1]))
    return resultados


def leer_direccion(driver, enlace):
    """Abre la ficha de un sitio y lee su dirección."""
    driver.get(enlace)
    try:
        boton = WebDriverWait(driver, 8).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, 'button[data-item-id="address"]')))
        texto = limpiar_direccion(boton.get_attribute("aria-label") or boton.text)
        return texto or "Dirección no disponible"
    except TimeoutException:
        return "Dirección no disponible"


def generar_json_google(nombre, direccion, categorias=None, radio=RADIO_METROS,
                        archivo="datos_google.json"):
    """Busca en Google Maps los servicios cercanos al alojamiento, guarda el JSON y lo devuelve.
    Lanza ValueError / WebDriverException / RequestException si algo falla."""
    if categorias is None:
        categorias = CATEGORIAS

    # coordenadas del alojamiento (las sacamos con Nominatim, que ya sabemos que funciona)
    lat, lon, encontrada, exacta = geocodificar(direccion)

    servicios = []
    totales = dict.fromkeys(categorias, 0)
    driver = crear_driver()
    try:
        driver.get("https://www.google.com/maps?hl=es")
        aceptar_cookies(driver)
        esperar_mapa(driver)

        for categoria in categorias:
            print("Buscando", categoria, "en Google Maps...")

            # sitios de la lista que están dentro del radio, ordenados por cercanía
            lista = leer_lista(driver, BUSQUEDAS[categoria], lat, lon)
            if not lista:                      # a veces la búsqueda sale vacía: probamos otra vez
                print("  Lista vacía, reintentando...")
                time.sleep(3)
                lista = leer_lista(driver, BUSQUEDAS[categoria], lat, lon)

            cercanos = []
            for nombre_s, enlace, lat_s, lon_s in lista:
                km_recta = distancia_km(lat, lon, lat_s, lon_s)
                if km_recta * 1000 <= radio:
                    cercanos.append((km_recta, nombre_s, enlace, lat_s, lon_s))
            cercanos.sort()
            totales[categoria] = len(cercanos)
            print("  Leídos en la lista:", len(lista), "| dentro del radio:", len(cercanos))

            # abrimos la ficha solo de los más cercanos para leer su dirección
            for km_recta, nombre_s, enlace, lat_s, lon_s in cercanos[:MAX_POR_CATEGORIA]:
                km = km_recta * FACTOR_CALLES
                servicios.append({"categoria": categoria,
                                  "establecimiento": nombre_s,
                                  "direccion": leer_direccion(driver, enlace),
                                  "lat": lat_s, "lon": lon_s,
                                  "distancia_km": round(km, 2),
                                  "tiempo_min": round(km / VELOCIDAD * 60, 1)})
    finally:
        driver.quit()                          # cierra Chrome aunque algo falle

    servicios.sort(key=lambda s: s["distancia_km"])    # más cerca primero

    datos = {
        "fuente": "Google Maps",
        "alojamiento": {"nombre": nombre, "direccion": encontrada,
                        "lat": lat, "lon": lon, "direccion_exacta": exacta},
        "parametros": {"radio_metros": radio, "velocidad_kmh": VELOCIDAD,
                       "factor_calles": FACTOR_CALLES, "categorias": categorias},
        "totales_encontrados": totales,
        "servicios": servicios
    }
    with open(archivo, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=4)
    return datos


# ---------------- PROGRAMA PRINCIPAL ----------------
if __name__ == "__main__":
    # Se ejecuta solo si lanzas este archivo directamente (F5 en Spyder)
    try:
        nombre = input("Nombre del alojamiento: ")
        direccion = input("Dirección (calle, municipio, provincia, país): ")
        categorias = elegir_categorias()
        datos = generar_json_google(nombre, direccion, categorias=categorias)
        print("Guardado datos_google.json con", len(datos["servicios"]),
              "servicios de:", ", ".join(categorias))
    except (ValueError, WebDriverException, requests.exceptions.RequestException) as error:
        print("ERROR:", error)