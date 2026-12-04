import json, time
from urllib.parse import quote
from selenium import webdriver
from selenium.webdriver.common.by import By
from buscador2 import CATEGORIAS, FACTOR_CALLES, VELOCIDAD, distancia_km, elegir_categorias, geocodificar

BUSQUEDAS = {
    "supermercado": "supermercado", "farmacia": "farmacia",
    "clinica": "clínica médica", "restaurante": "restaurante",
    "transporte": "parada de autobús",
}
SELECTORES = "a.listings-item, li[data-entityid], div[data-entity]"
PALABRAS_VIA = ("calle", "c/", "av", "avenida", "plaza", "paseo", "carrer", "camino", "ronda")

def leer_tarjeta(texto):
    lineas = [l.strip() for l in texto.split("\n") if l.strip() and not l.strip().isdigit()]
    if len(lineas) < 2:
        return None
    dir_s = next((l for l in lineas[1:] if "," in l or any(p in l.lower() for p in PALABRAS_VIA)), None)
    return (lineas[0], dir_s) if dir_s else None

def generar_json_bing(nombre, direccion, categorias=None, radio=1000, archivo="datos_bing.json"):
    categorias = categorias or CATEGORIAS
    lat, lon, encontrada, exacta = geocodificar(direccion)
    partes = [p.strip() for p in encontrada.split(",") if p.strip()]
    zona = ", ".join(partes[-2:]) if len(partes) >= 2 else encontrada

    servicios, totales = [], dict.fromkeys(categorias, 0)
    driver = webdriver.Chrome()
    driver.implicitly_wait(4)
    try:
        driver.get("https://www.bing.com/maps")
        time.sleep(2)
        try:
            driver.find_element(By.ID, "bnp_btn_accept").click()
        except Exception:
            pass

        for cat in categorias:
            print("Buscando", cat, "en Bing Maps...")
            driver.get(f"https://www.bing.com/maps?q={quote(BUSQUEDAS[cat])}&cp={lat}~{lon}&lvl=16")
            time.sleep(3)

            cercanos, vistos = [], set()
            for tarjeta in driver.find_elements(By.CSS_SELECTOR, SELECTORES)[:10]:
                dato = leer_tarjeta(tarjeta.text)
                if not dato or dato[0] in vistos:
                    continue
                vistos.add(dato[0])
                try:
                    la, lo, _, ex = geocodificar(f"{dato[1]}, {zona}")
                    km_recta = distancia_km(lat, lon, la, lo)
                    if ex and km_recta * 1000 <= radio:
                        cercanos.append((km_recta, dato[0], dato[1], la, lo))
                except Exception:
                    pass

            cercanos.sort()
            totales[cat] = len(cercanos)
            for km_recta, nom, dir_s, la, lo in cercanos[:5]:
                km = km_recta * FACTOR_CALLES
                servicios.append({
                    "categoria": cat, "establecimiento": nom, "direccion": dir_s,
                    "lat": la, "lon": lo, "distancia_km": round(km, 2),
                    "tiempo_min": round(km / VELOCIDAD * 60, 1)
                })
    finally:
        driver.quit()

    servicios.sort(key=lambda s: s["distancia_km"])
    datos = {
        "fuente": "Bing Maps",
        "alojamiento": {"nombre": nombre, "direccion": encontrada, "lat": lat, "lon": lon, "direccion_exacta": exacta},
        "parametros": {"radio_metros": radio, "velocidad_kmh": VELOCIDAD, "factor_calles": FACTOR_CALLES, "categorias": categorias},
        "totales_encontrados": totales,
        "servicios": servicios
    }
    with open(archivo, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=4)
    return datos

if __name__ == "__main__":
    try:
        datos = generar_json_bing(
            input("Nombre del alojamiento: "),
            input("Dirección (calle, municipio, provincia, país): "),
            categorias=elegir_categorias()
        )
        print("Guardado datos_bing.json con", len(datos["servicios"]), "servicios")
    except Exception as e:
        print("ERROR:", e)