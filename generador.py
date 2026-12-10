"""
Generador de instancias de la fase eliminatoria: Corte y Despacho.

Produce instancias reproducibles por semilla con el formato de
ESQUEMA.md.  Solo usa la biblioteca estandar.

Uso:
    python generador.py --semilla 2201 --ronda integrado --salida E3.json
    python generador.py --semilla 2201 --ronda corte --sitios 5 --clientes 40 --tipos 14 --patrones 80

Rondas:  corte      solo produccion (z), demanda agregada, capacidad por sitio
         red        solo envio (x) desde un inventario ya cortado, peso minimo por arco
         integrado  ambos

Garantia de factibilidad: el generador construye una asignacion
cliente -> sitio(s) que respeta el peso minimo y fija capacidades e
inventarios a partir de ella, de modo que siempre existe al menos una
solucion valida.
"""
from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

RONDAS = {"corte": "E1", "red": "E2", "integrado": "E3"}
LAMINA = (2440, 1220)            # tablero estandar, mm (ancho x alto)
DENSIDAD_G_M2 = 11500            # MDF de 15 mm aprox.
LADO_MAPA = 300                  # km


# ---------------------------------------------------------------------------
# Piezas y patrones
# ---------------------------------------------------------------------------

def generar_piezas(rng: random.Random, K: int, familias: int) -> list[dict]:
    """Tipos de pieza agrupados en familias de altura parecida (encajan en la misma tira)."""
    alturas_base = rng.sample([200, 250, 300, 350, 400, 450, 550, 600], familias)
    piezas = []
    for k in range(K):
        f = k % familias
        h = alturas_base[f] - rng.choice([0, 0, 0, 50]) if rng.random() < 0.8 else alturas_base[f]
        w = rng.choice(range(250, 1250, 10))
        peso = round(DENSIDAD_G_M2 * w * h / 1e6)
        piezas.append({"id": k, "nombre": f"T{k:02d}", "familia": f, "ancho": w, "alto": h, "peso_g": peso})
    return piezas


def _tira(rng, piezas, pool, h_tira, x0, y0, L):
    """Llena una tira horizontal de alto h_tira, de izquierda a derecha."""
    coloc, x = [], x0
    while True:
        cand = [p for p in pool if p["alto"] <= h_tira and p["ancho"] <= L - x]
        if not cand:
            cand = [p for p in piezas if p["alto"] <= h_tira and p["ancho"] <= L - x]
            if not cand:
                break
        p = rng.choice(cand)
        coloc.append({"pieza": p["id"], "x": x, "y": y0, "ancho": p["ancho"], "alto": p["alto"]})
        x += p["ancho"]
    return coloc


def cortes_de(coloc: list[dict], L: int, H: int) -> list[list[int]]:
    """Segmentos de corte de un patron guillotina de 2 etapas (tiras horizontales).

    Una pasada recta = un corte.  Se corta cada borde que no coincide con el
    borde de la lamina: fin de tira, fin de pieza dentro de la tira y el
    recorte de altura cuando la pieza es mas baja que su tira.
    """
    tiras: dict[int, list[dict]] = {}
    for c in coloc:
        tiras.setdefault(c["y"], []).append(c)
    segs = []
    ys = sorted(tiras)
    for y0 in ys:
        fila = sorted(tiras[y0], key=lambda c: c["x"])
        h = max(c["alto"] for c in fila)
        if y0 + h < H:
            segs.append([0, y0 + h, L, y0 + h])
        for c in fila:
            xe = c["x"] + c["ancho"]
            if xe < L:
                segs.append([xe, y0, xe, y0 + h])
            if c["alto"] < h:
                segs.append([c["x"], y0 + c["alto"], xe, y0 + c["alto"]])
    return segs


def patron_desde(coloc, K, L, H) -> dict:
    cuenta = [0] * K
    for c in coloc:
        cuenta[c["pieza"]] += 1
    segs = cortes_de(coloc, L, H)
    area = sum(c["ancho"] * c["alto"] for c in coloc)
    return {"piezas": cuenta, "num_cortes": len(segs),
            "aprovechamiento": round(area / (L * H), 4),
            "colocacion": coloc, "cortes": segs}


def patron_homogeneo(p: dict, K: int, L: int, H: int) -> dict:
    coloc = []
    nx, ny = L // p["ancho"], H // p["alto"]
    for j in range(ny):
        for i in range(nx):
            coloc.append({"pieza": p["id"], "x": i * p["ancho"], "y": j * p["alto"],
                          "ancho": p["ancho"], "alto": p["alto"]})
    return patron_desde(coloc, K, L, H)


def patron_mixto(rng, piezas, K, L, H) -> dict:
    fams = sorted({p["familia"] for p in piezas})
    elegidas = rng.sample(fams, rng.choice([1, 1, 2, 2, 3]))
    pool = [p for p in piezas if p["familia"] in elegidas]
    coloc, y = [], 0
    while True:
        cand = [p for p in pool if p["alto"] <= H - y] or [p for p in piezas if p["alto"] <= H - y]
        if not cand:
            break
        h = rng.choice(cand)["alto"]
        coloc += _tira(rng, piezas, pool, h, 0, y, L)
        y += h
    return patron_desde(coloc, K, L, H)


def generar_patrones(rng, piezas, P, L, H) -> list[dict]:
    K = len(piezas)
    pats = [patron_homogeneo(p, K, L, H) for p in piezas]
    vistos = {tuple(p["piezas"]) for p in pats}
    intentos = 0
    while len(pats) < P and intentos < 200 * P:
        intentos += 1
        p = patron_mixto(rng, piezas, K, L, H)
        if p["aprovechamiento"] < 0.80 or tuple(p["piezas"]) in vistos:
            continue
        vistos.add(tuple(p["piezas"]))
        pats.append(p)
    rng.shuffle(pats)
    for i, p in enumerate(pats):
        p["id"] = i
    return [{"id": p["id"], **{k: v for k, v in p.items() if k != "id"}} for p in pats]


# ---------------------------------------------------------------------------
# Geografia, demanda y costos
# ---------------------------------------------------------------------------

def generar_mapa(rng, m, n, familias, num_cumulos):
    sitios = [{"id": i, "nombre": f"Planta {chr(65 + i)}",
               "x": rng.randint(20, LADO_MAPA - 20), "y": rng.randint(20, LADO_MAPA - 20)} for i in range(m)]
    centros = [(rng.randint(30, LADO_MAPA - 30), rng.randint(30, LADO_MAPA - 30),
                rng.sample(range(familias), min(familias, 2))) for _ in range(num_cumulos)]
    clientes = []
    for j in range(n):
        cx, cy, fams = centros[j % num_cumulos]
        clientes.append({"id": j, "nombre": f"C{j:02d}", "cumulo": j % num_cumulos,
                         "x": min(LADO_MAPA, max(0, round(rng.gauss(cx, 18)))),
                         "y": min(LADO_MAPA, max(0, round(rng.gauss(cy, 18)))), "_fams": fams})
    return sitios, clientes


def generar_demanda(rng, clientes, piezas):
    K = len(piezas)
    for c in clientes:
        preferidas = [p["id"] for p in piezas if p["familia"] in c["_fams"]]
        otras = [p["id"] for p in piezas if p["familia"] not in c["_fams"]]
        tipos = rng.sample(preferidas, min(len(preferidas), rng.randint(2, 4)))
        if otras and rng.random() < 0.5:
            tipos.append(rng.choice(otras))
        d = [0] * K
        for k in tipos:
            d[k] = rng.randint(4, 30)
        c["demanda"] = d


def peso_g(vec, piezas):
    return sum(q * p["peso_g"] for q, p in zip(vec, piezas))


def tarifas(rng, sitios, clientes):
    """Pesos por kg de cada arco: base + costo por km (la matriz es la fuente de verdad)."""
    base = rng.randint(200, 400)
    por_km = rng.choice([12, 14, 16, 18])
    T = []
    for s in sitios:
        fila = []
        for c in clientes:
            d = math.hypot(s["x"] - c["x"], s["y"] - c["y"])
            fila.append(int(base + por_km * d * rng.uniform(0.9, 1.15)))
        T.append(fila)
    return T


# ---------------------------------------------------------------------------
# Asignacion testigo (garantiza factibilidad)
# ---------------------------------------------------------------------------

def asignacion_testigo(rng, sitios, clientes, piezas, wmin):
    """Reparte la demanda de cada cliente entre 1 o 2 sitios; cada envio pesa >= wmin."""
    m, K = len(sitios), len(piezas)
    asig = [[[0] * K for _ in clientes] for _ in range(m)]
    for c in clientes:
        tipos = [k for k in range(K) if c["demanda"][k] > 0]
        i1 = rng.randrange(m)
        if len(tipos) >= 2 and rng.random() < 0.35:
            i2 = rng.choice([i for i in range(m) if i != i1]) if m > 1 else i1
            rng.shuffle(tipos)
            corte = rng.randint(1, len(tipos) - 1)
            a = [k if k in tipos[:corte] else None for k in range(K)]
            parte1 = [c["demanda"][k] if a[k] is not None else 0 for k in range(K)]
            parte2 = [c["demanda"][k] - parte1[k] for k in range(K)]
            if peso_g(parte1, piezas) >= wmin and peso_g(parte2, piezas) >= wmin:
                asig[i1][c["id"]] = parte1
                asig[i2][c["id"]] = parte2
                continue
        asig[i1][c["id"]] = list(c["demanda"])
    return asig


def laminas_homogeneas(dem_k, patrones_homog):
    return sum(math.ceil(q / patrones_homog[k]) for k, q in enumerate(dem_k) if q > 0)


# ---------------------------------------------------------------------------
# Principal
# ---------------------------------------------------------------------------

def generar(semilla, ronda, m, n, K, P, familias=None, cumulos=None, tiempo_limite_s=2700, hilos=4):
    rng = random.Random(semilla)
    L, H = LAMINA
    familias = familias or max(3, K // 3)
    cumulos = cumulos or max(3, n // 6)

    piezas = generar_piezas(rng, K, familias)
    patrones = generar_patrones(rng, piezas, P, L, H)
    sitios, clientes = generar_mapa(rng, m, n, familias, cumulos)
    generar_demanda(rng, clientes, piezas)

    # peso minimo: ~40% del peso mediano de un cliente; todo cliente debe superarlo
    pesos = sorted(peso_g(c["demanda"], piezas) for c in clientes)
    wmin = max(20_000, int(round(0.40 * pesos[len(pesos) // 2], -4)))
    for c in clientes:
        while peso_g(c["demanda"], piezas) < wmin:
            k = max(range(K), key=lambda k: c["demanda"][k])
            c["demanda"][k] += 2

    for s in sitios:
        s["costo_lamina"] = rng.randint(110, 190) * 1000
        s["costo_corte"] = rng.randint(4, 30) * 100

    asig = asignacion_testigo(rng, sitios, clientes, piezas, wmin)
    homog = [0] * K
    for p in patrones:
        nz = [k for k in range(K) if p["piezas"][k] > 0]
        if len(nz) == 1:
            homog[nz[0]] = max(homog[nz[0]], p["piezas"][nz[0]])
    for i, s in enumerate(sitios):
        dem_i = [sum(asig[i][j][k] for j in range(n)) for k in range(K)]
        necesarias = laminas_homogeneas(dem_i, homog)
        s["capacidad_laminas"] = max(necesarias, 1)
        if ronda == "red":
            total_k = [sum(c["demanda"][k] for c in clientes) for k in range(K)]
            # holgura total esperada ~30% por pieza, repartida al azar entre sitios
            s["inventario"] = [dem_i[k] + (round(rng.uniform(0.03, 0.15) * total_k[k]) if rng.random() < 0.7 else 0)
                               for k in range(K)]

    for c in clientes:
        del c["_fams"]

    inst = {
        "meta": {"id": f"{RONDAS[ronda]}-S{semilla:04d}-M{m}N{n}", "version_esquema": "1.0",
                 "semilla": semilla, "ronda": ronda, "fase": "eliminatoria",
                 "tiempo_limite_s": tiempo_limite_s, "hilos": hilos},
        "parametros": {"lamina": {"ancho": L, "alto": H}, "densidad_g_m2": DENSIDAD_G_M2,
                       "peso_minimo_g": wmin, "unidades": {"longitud": "mm", "peso": "g",
                                                          "costo": "COP", "tarifa": "COP/kg"}},
        "piezas": piezas,
        "patrones": patrones,
        "sitios": sitios,
        "clientes": clientes,
        "tarifas": tarifas(rng, sitios, clientes),
    }
    if ronda == "red":
        for s in inst["sitios"]:
            s.pop("capacidad_laminas")
    return inst


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--semilla", type=int, required=True)
    ap.add_argument("--ronda", choices=list(RONDAS), default="integrado")
    ap.add_argument("--sitios", type=int, default=5)
    ap.add_argument("--clientes", type=int, default=40)
    ap.add_argument("--tipos", type=int, default=14)
    ap.add_argument("--patrones", type=int, default=80)
    ap.add_argument("--tiempo", type=int, default=2700, help="meta.tiempo_limite_s (informativo)")
    ap.add_argument("--salida")
    a = ap.parse_args()
    inst = generar(a.semilla, a.ronda, a.sitios, a.clientes, a.tipos, a.patrones, tiempo_limite_s=a.tiempo)
    texto = json.dumps(inst, ensure_ascii=False, separators=(",", ":"))
    if a.salida:
        Path(a.salida).write_text(texto, encoding="utf-8")
        print(f"{inst['meta']['id']} -> {a.salida}  ({len(inst['patrones'])} patrones, "
              f"peso minimo {inst['parametros']['peso_minimo_g'] / 1000:g} kg)")
    else:
        print(texto)


if __name__ == "__main__":
    main()
