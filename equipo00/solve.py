"""
Solver de ejemplo del equipo00 (fase eliminatoria: Corte y Despacho).

Es deliberadamente sencillo y solo usa la biblioteca estandar.  Su objetivo es
mostrar el formato de entrega y dar una base que cualquier equipo deberia
poder superar con un modelo PLEM bien planteado.

  corte      voraz: agrega laminas (sitio, patron) con la mejor relacion
             area util / costo hasta cubrir la demanda y luego quita las
             sobrantes.
  red        cada cliente arranca completo en su sitio mas barato; una
             busqueda local con penalizacion mueve piezas entre sitios hasta
             respetar inventario y peso minimo, y sigue bajando el costo.
  integrado  igual que red, pero cada sitio corta (voraz) lo que le toca
             enviar y la penalizacion es por capacidad de laminas.

Uso:
    python solve.py --instancia ../instancias_practica/E3-S0303-M5N40.json --salida equipo00.json --tiempo 60
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from validador import validar  # noqa: E402

PENAL = 1e7          # COP por unidad de violacion (kg de peso faltante, pieza o lamina de exceso)


class Datos:
    def __init__(self, inst):
        self.inst = inst
        self.ronda = inst["meta"]["ronda"]
        self.K, self.P = len(inst["piezas"]), len(inst["patrones"])
        self.m, self.n = len(inst["sitios"]), len(inst["clientes"])
        self.w = [p["peso_g"] for p in inst["piezas"]]
        self.area = [p["ancho"] * p["alto"] for p in inst["piezas"]]
        self.wmin = inst["parametros"]["peso_minimo_g"]
        self.T = inst["tarifas"]
        self.dem = [c["demanda"] for c in inst["clientes"]]
        self.tipos = [[k for k in range(self.K) if d[k] > 0] for d in self.dem]
        self.a = [p["piezas"] for p in inst["patrones"]]
        self.nz = [[k for k in range(self.K) if a[k] > 0] for a in self.a]
        S = inst["sitios"]
        self.cap = [s.get("capacidad_laminas", math.inf) for s in S]
        self.inv = [s["inventario"] for s in S] if self.ronda == "red" else None
        if self.ronda != "red":
            self.costo_pat = [[s["costo_lamina"] + s["costo_corte"] * p["num_cortes"] for p in inst["patrones"]]
                              for s in S]


# ---------------------------------------------------------------------------
# Corte voraz
# ---------------------------------------------------------------------------

def cortar(D: Datos, demanda, sitios, cap):
    """Cubre `demanda` con laminas de `sitios`.  Devuelve ({(i,p): veces}, costo, laminas por sitio).

    Si la capacidad no alcanza, sigue cortando en el sitio mas barato (la
    llamada decide como penalizar el exceso).
    """
    falta = list(demanda)
    usado = {i: 0 for i in sitios}
    z: dict = {}
    while any(q > 0 for q in falta):
        mejor, arg = 0.0, None
        abiertos = [i for i in sitios if usado[i] < cap[i]] or sitios
        for i in abiertos:
            for p in range(D.P):
                util = sum(D.area[k] * min(D.a[p][k], falta[k]) for k in D.nz[p] if falta[k] > 0)
                if util > 0 and util / D.costo_pat[i][p] > mejor:
                    mejor, arg = util / D.costo_pat[i][p], (i, p)
        i, p = arg
        # repetir el patron mientras no sobreproduzca ninguna pieza que aun falta
        reps = min((falta[k] // D.a[p][k] for k in D.nz[p] if falta[k] > 0), default=1)
        reps = max(1, min(reps, cap[i] - usado[i] if usado[i] < cap[i] else 1))
        z[arg] = z.get(arg, 0) + reps
        usado[i] += reps
        for k in D.nz[p]:
            falta[k] -= D.a[p][k] * reps
    # quitar laminas redundantes (las mas caras primero)
    prod = [0] * D.K
    for (i, p), v in z.items():
        for k in D.nz[p]:
            prod[k] += D.a[p][k] * v
    for (i, p) in sorted(z, key=lambda ip: -D.costo_pat[ip[0]][ip[1]]):
        while z[i, p] > 0 and all(prod[k] - D.a[p][k] >= demanda[k] for k in D.nz[p]):
            z[i, p] -= 1
            usado[i] -= 1
            for k in D.nz[p]:
                prod[k] -= D.a[p][k]
    z = {ip: v for ip, v in z.items() if v > 0}
    return z, sum(D.costo_pat[i][p] * v for (i, p), v in z.items()), usado


# ---------------------------------------------------------------------------
# Estado: x[j][i] = vector de piezas que el sitio i envia al cliente j
# ---------------------------------------------------------------------------

def evaluar(D: Datos, x, cache: dict):
    """Costo penalizado y detalle.  La penalizacion es 0 si la solucion es valida."""
    costo, viol = 0.0, 0.0
    fallas = []                                   # violaciones, para los movimientos de reparacion
    salida = [[0] * D.K for _ in range(D.m)]
    for j in range(D.n):
        for i in range(D.m):
            vec = x[j][i]
            w = sum(vec[k] * D.w[k] for k in D.tipos[j])
            if w == 0:
                continue
            if w < D.wmin:
                viol += (D.wmin - w) / 1000
                fallas.append(("liviano", i, j))
            costo += D.T[i][j] * w / 1000
            for k in D.tipos[j]:
                salida[i][k] += vec[k]
    z = {}
    for i in range(D.m):
        if D.ronda == "red":
            for k in range(D.K):
                if salida[i][k] > D.inv[i][k]:
                    viol += salida[i][k] - D.inv[i][k]
                    fallas.append(("exceso", i, k))
        elif any(salida[i]):
            clave = (i, tuple(salida[i]))
            if clave not in cache:
                cache[clave] = cortar(D, salida[i], [i], D.cap)
            zi, c, usado = cache[clave]
            z.update(zi)
            costo += c
            if usado[i] > D.cap[i]:
                viol += usado[i] - D.cap[i]
                fallas.append(("exceso", i, None))
    return costo + PENAL * viol, viol, (z, fallas)


def costo_estimado(D: Datos, i, j):
    """Costo aproximado de surtir todo el pedido de j desde i (para el arranque)."""
    c = sum(D.T[i][j] * D.w[k] * D.dem[j][k] for k in D.tipos[j]) / 1000
    if D.ronda != "red":
        L, H = D.inst["parametros"]["lamina"]["ancho"], D.inst["parametros"]["lamina"]["alto"]
        c += min(D.costo_pat[i]) * sum(D.area[k] * D.dem[j][k] for k in D.tipos[j]) / (0.85 * L * H)
    return c


def intercambio(D: Datos, x, j, i, rng: random.Random):
    """Pivote de transporte: j pasa q piezas k de i a i2 y otro cliente j2 pasa q de i2 a i.

    No cambia lo que sale de cada sitio, asi que no rompe inventario ni capacidad.
    """
    ks = [k for k in D.tipos[j] if x[j][i][k] > 0]
    if not ks:
        return None
    k = rng.choice(ks)
    destinos = [s for s in range(D.m) if s != i and any(x[j][s])] or [s for s in range(D.m) if s != i]
    i2 = rng.choice(destinos)
    socios = [j2 for j2 in range(D.n) if j2 != j and x[j2][i2][k] > 0]
    if not socios:
        return None
    j2 = rng.choice(socios)
    q = min(x[j][i][k], x[j2][i2][k])
    nuevo = x[:]
    f1, f2 = [v[:] for v in x[j]], [v[:] for v in x[j2]]
    f1[i][k] -= q
    f1[i2][k] += q
    f2[i2][k] -= q
    f2[i][k] += q
    nuevo[j], nuevo[j2] = f1, f2
    return nuevo


def reparar(D: Datos, x, fallas, rng: random.Random):
    """Movimiento dirigido a una violacion concreta."""
    tipo, i, b = rng.choice(fallas)
    if tipo == "liviano" and rng.random() < 0.5:
        nuevo = intercambio(D, x, b, i, rng)
        if nuevo is not None:
            return nuevo
    if tipo == "liviano":                         # juntar el envio liviano i->j con otro arco de j
        j = b
        fila = [v[:] for v in x[j]]
        otros = [s for s in range(D.m) if s != i and any(fila[s])] or [s for s in range(D.m) if s != i]
        i2 = rng.choice(otros)
        for k in D.tipos[j]:
            fila[i2][k] += fila[i][k]
            fila[i][k] = 0
    elif b is not None and D.inv and rng.random() < 0.6:
        # exceso de inventario de la pieza b en i: llevarla a un sitio con holgura de b
        holgura = [D.inv[s][b] - sum(x[j][s][b] for j in range(D.n)) for s in range(D.m)]
        con = [s for s in range(D.m) if s != i and holgura[s] > 0]
        clientes = [j for j in range(D.n) if x[j][i][b] > 0]
        if not con or not clientes:
            return vecino(D, x, rng)
        i2, j = rng.choice(con), rng.choice(clientes)
        q = min(x[j][i][b], holgura[i2])
        fila = [v[:] for v in x[j]]
        fila[i][b] -= q
        fila[i2][b] += q
    else:                                         # sacar del sitio i una pieza (k=b) o un cliente completo
        clientes = [j for j in range(D.n) if any(x[j][i]) and (b is None or x[j][i][b] > 0)]
        j = rng.choice(clientes)
        fila = [v[:] for v in x[j]]
        i2 = rng.choice([s for s in range(D.m) if s != i])
        ks = [b] if b is not None and rng.random() < 0.6 else D.tipos[j]
        for k in ks:
            fila[i2][k] += fila[i][k]
            fila[i][k] = 0
    nuevo = x[:]
    nuevo[j] = fila
    return nuevo


def vecino(D: Datos, x, rng: random.Random):
    """Copia de x con un movimiento aleatorio.  Solo copia la fila del cliente tocado."""
    j = rng.randrange(D.n)
    fila = [v[:] for v in x[j]]
    usados = [i for i in range(D.m) if any(fila[i])]
    i = rng.choice(usados)
    i2 = rng.choice([s for s in range(D.m) if s != i])
    r = rng.random()
    if r < 0.3:
        nuevo = intercambio(D, x, j, i, rng)
        if nuevo is not None:
            return nuevo
        r = rng.random()
    if r < 0.4:                                   # mover todo el envio i->j a i2 (junta o traslada arcos)
        for k in D.tipos[j]:
            fila[i2][k] += fila[i][k]
            fila[i][k] = 0
    else:                                         # mover una pieza, completa o parte
        ks = [k for k in D.tipos[j] if fila[i][k] > 0]
        k = rng.choice(ks)
        q = fila[i][k] if r < 0.75 else rng.randint(1, fila[i][k])
        fila[i][k] -= q
        fila[i2][k] += q
    nuevo = x[:]
    nuevo[j] = fila
    return nuevo


def busqueda_local(D: Datos, x, limite: float, rng: random.Random):
    cache: dict = {}
    actual, viol, (z, fallas) = evaluar(D, x, cache)
    mejor = (actual, viol, x, z)
    # Recocido simulado en dos fases.  Mientras no haya solucion factible la
    # temperatura se mide en unidades de violacion (con recalentamientos);
    # despues, en COP, y la penalizacion vuelve practicamente prohibido romper
    # la factibilidad.
    temp = 0.002 * actual if viol == 0 else 5 * PENAL
    factible = viol == 0
    it = 0
    while time.time() < limite:
        it += 1
        nuevo = reparar(D, x, fallas, rng) if fallas and rng.random() < 0.5 else vecino(D, x, rng)
        c, v, (zn, fn) = evaluar(D, nuevo, cache)
        if c <= actual or rng.random() < math.exp((actual - c) / temp):
            x, actual, viol, z, fallas = nuevo, c, v, zn, fn
            if c < mejor[0]:
                mejor = (c, v, x, z)
        if not factible:
            if v == 0:
                factible, temp = True, 0.002 * c
            else:
                temp *= 0.9998
                if temp < 0.05 * PENAL:
                    temp = 5 * PENAL
        else:
            temp = max(temp * 0.9995, 1.0)
        if len(cache) > 200_000:
            cache.clear()
    return mejor, it


# ---------------------------------------------------------------------------

def resolver(inst: dict, tiempo: float, semilla: int = 1):
    D = Datos(inst)
    rng = random.Random(semilla)
    limite = time.time() + tiempo
    if D.ronda == "corte":
        total = [sum(D.dem[j][k] for j in range(D.n)) for k in range(D.K)]
        z, _, usado = cortar(D, total, list(range(D.m)), D.cap)
        if any(usado[i] > D.cap[i] for i in range(D.m)):
            raise SystemExit("el corte voraz no cabe en la capacidad")
        return {"produccion": [{"sitio": i, "patron": p, "veces": v} for (i, p), v in sorted(z.items())]}

    x = [[[0] * D.K for _ in range(D.m)] for _ in range(D.n)]
    resto = [list(v) for v in D.inv] if D.inv else None
    peso_cli = lambda j: sum(D.dem[j][k] * D.w[k] for k in D.tipos[j])
    for j in sorted(range(D.n), key=peso_cli, reverse=True):
        orden = sorted(range(D.m), key=lambda i: costo_estimado(D, i, j))
        i = next((i for i in orden if resto is None or all(resto[i][k] >= D.dem[j][k] for k in D.tipos[j])), None)
        if i is not None:                         # un solo sitio surte todo el pedido
            x[j][i] = list(D.dem[j])
            if resto:
                for k in D.tipos[j]:
                    resto[i][k] -= D.dem[j][k]
            continue
        for k in D.tipos[j]:                      # repartir por pieza segun inventario (puede dejar envios livianos)
            falta = D.dem[j][k]
            for i in orden:
                q = min(falta, resto[i][k])
                x[j][i][k] += q
                resto[i][k] -= q
                falta -= q
            x[j][orden[0]][k] += falta            # si no alcanza, la penalizacion lo reporta
    (c, viol, x, z), it = busqueda_local(D, x, limite, rng)
    print(f"busqueda local: {it} iteraciones, violacion final {viol:g}")
    if viol > 0:
        raise SystemExit("no se encontro una solucion factible; aumenta --tiempo o cambia --semilla")
    env = [{"sitio": i, "cliente": j, "piezas": x[j][i]}
           for i in range(D.m) for j in range(D.n) if any(x[j][i])]
    sol = {"envios": env}
    if D.ronda == "integrado":
        sol["produccion"] = [{"sitio": i, "patron": p, "veces": v} for (i, p), v in sorted(z.items())]
    return sol


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--instancia", required=True)
    ap.add_argument("--salida", default="equipo00.json")
    ap.add_argument("--tiempo", type=float, default=30)
    ap.add_argument("--semilla", type=int, default=1)
    ap.add_argument("--equipo", default="equipo00")
    a = ap.parse_args()
    inst = json.loads(Path(a.instancia).read_text(encoding="utf-8"))
    cuerpo = resolver(inst, a.tiempo, a.semilla)
    sol = {"meta": {"equipo": a.equipo, "instancia_id": inst["meta"]["id"], "version_esquema": "1.0",
                    "solver": "voraz + busqueda local (equipo00)"}, **cuerpo}
    res = validar(inst, sol)
    if not res["valida"]:
        print("INVALIDA:", res["errores"][:5])
        return 1
    sol["meta"]["objetivo_reportado"] = res["objetivo"]
    Path(a.salida).write_text(json.dumps(sol, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"objetivo {res['objetivo']:,.3f} -> {a.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
