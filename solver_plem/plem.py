"""
Solver PLEM para la fase eliminatoria: Corte y Despacho (HiGHS via highspy).

Un solo programa para las tres rondas; la ronda se lee de la instancia.

  corte      min  sum c_ip x_ip
             s.a. sum_p x_ip <= cap_i                       (capacidad)
                  sum_ip a_pk x_ip >= D_k                   (demanda agregada)
  red        min  sum T_ij w_k y_ijk / 1000
             s.a. sum_i y_ijk = d_jk                        (demanda exacta)
                  sum_j y_ijk <= inv_ik                     (inventario)
                  Wmin z_ij <= sum_k w_k y_ijk <= W_j z_ij  (peso minimo / activacion del arco)
                  y_ijk <= min(d_jk, inv_ik) z_ij           (desigualdad fuerte)
                  sum_i z_ij <= floor(W_j / Wmin)           (corte valido: cada arco pesa >= Wmin)
  integrado  ambas, y ademas sum_j y_ijk <= sum_p a_pk x_ip (cada sitio envia lo que corta)

Arranque en caliente con la solucion de equipo00/solve.py.  Cada incumbente
nueva que encuentra HiGHS se valida con validador.py y, si es valida y mejor,
se escribe de inmediato (escritura atomica) en el archivo de salida: pueden
subir el archivo en cualquier momento.  Ctrl-C detiene el solver y conserva
la mejor solucion escrita.

Uso (desde la carpeta del paquete):
    .venv/bin/python solver_plem/plem.py --instancia instancias_practica/E3-S0303-M5N40.json \
        --equipo equipo07 --tiempo 2400
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys
import threading
import time
from pathlib import Path

import highspy

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from validador import validar  # noqa: E402


# ---------------------------------------------------------------------------
# Datos
# ---------------------------------------------------------------------------

class Datos:
    def __init__(self, inst: dict):
        self.inst = inst
        self.ronda = inst["meta"]["ronda"]
        self.K, self.P = len(inst["piezas"]), len(inst["patrones"])
        self.m, self.n = len(inst["sitios"]), len(inst["clientes"])
        self.w = [p["peso_g"] for p in inst["piezas"]]
        self.wmin = inst["parametros"]["peso_minimo_g"]
        self.T = inst["tarifas"]
        self.dem = [c["demanda"] for c in inst["clientes"]]
        self.a = [p["piezas"] for p in inst["patrones"]]
        S = inst["sitios"]
        self.usa_prod = self.ronda in ("corte", "integrado")
        self.usa_env = self.ronda in ("red", "integrado")
        if self.usa_prod:
            self.cap = [s["capacidad_laminas"] for s in S]
            self.c = [[s["costo_lamina"] + s["costo_corte"] * p["num_cortes"] for p in inst["patrones"]]
                      for s in S]
        if self.ronda == "red":
            self.inv = [s["inventario"] for s in S]
        self.Wj = [sum(self.dem[j][k] * self.w[k] for k in range(self.K)) for j in range(self.n)]


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------

class Modelo:
    def __init__(self, D: Datos, hilos: int):
        self.D = D
        h = self.h = highspy.Highs()
        h.setOptionValue("output_flag", True)
        h.setOptionValue("log_to_console", True)
        h.setOptionValue("threads", hilos)
        h.setOptionValue("mip_rel_gap", 0.0)
        h.setOptionValue("mip_abs_gap", 1e-3)
        h.setOptionValue("random_seed", 1)
        h.HandleKeyboardInterrupt = True
        Int = highspy.HighsVarType.kInteger
        K, m, n = D.K, D.m, D.n
        self.x, self.y, self.z = {}, {}, {}

        # -- produccion -----------------------------------------------------
        if D.usa_prod:
            # patrones dominados: si p2 da al menos lo mismo que p y cuesta igual o menos en
            # todos los sitios, p no hace falta (los costos dependen solo de num_cortes)
            dom = {}
            for p in range(D.P):
                for q in range(D.P):
                    if q != p and all(D.a[q][k] >= D.a[p][k] for k in range(K)) and \
                       all(D.c[i][q] <= D.c[i][p] for i in range(m)) and \
                       (D.a[q] != D.a[p] or any(D.c[i][q] < D.c[i][p] for i in range(m)) or q < p):
                        dom[p] = q
                        break
            utiles = [p for p in range(D.P) if p not in dom]
            self.dom = {}
            for p in dom:                                # seguir la cadena hasta un patron no dominado
                q = p
                while q in dom:
                    q = dom[q]
                self.dom[p] = q
            self.patrones = utiles
            for i in range(m):
                for p in utiles:
                    self.x[i, p] = h.addVariable(0, D.cap[i], D.c[i][p], Int)
            for i in range(m):
                h.addConstr(h.qsum(self.x[i, p] for p in utiles) <= D.cap[i])

        # -- envios ---------------------------------------------------------
        if D.usa_env:
            for j in range(n):
                for i in range(m):
                    tipos = []
                    for k in range(K):
                        if D.dem[j][k] == 0:
                            continue
                        ub = D.dem[j][k] if D.ronda == "integrado" else min(D.dem[j][k], D.inv[i][k])
                        if ub > 0:
                            tipos.append((k, ub))
                    wmax = sum(ub * D.w[k] for k, ub in tipos)
                    if wmax < D.wmin:            # el arco nunca puede llegar al peso minimo
                        continue
                    z = self.z[i, j] = h.addVariable(0, 1, 0, Int)
                    for k, ub in tipos:
                        self.y[i, j, k] = h.addVariable(0, ub, D.T[i][j] * D.w[k] / 1000, Int)
                        h.addConstr(self.y[i, j, k] - ub * z <= 0)
                    peso = h.qsum(D.w[k] * self.y[i, j, k] for k, _ in tipos)
                    h.addConstr(peso - D.wmin * z >= 0)
                    h.addConstr(peso - min(wmax, D.Wj[j]) * z <= 0)
            for j in range(n):
                arcos = [self.z[i, j] for i in range(m) if (i, j) in self.z]
                h.addConstr(h.qsum(arcos) <= D.Wj[j] // D.wmin)
                for k in range(K):
                    if D.dem[j][k] > 0:
                        h.addConstr(h.qsum(self.y[i, j, k] for i in range(m) if (i, j, k) in self.y)
                                    == D.dem[j][k])

        # -- acople por sitio y pieza ------------------------------------------
        if D.ronda == "corte":
            for k in range(K):
                D_k = sum(D.dem[j][k] for j in range(n))
                if D_k > 0:
                    h.addConstr(h.qsum(D.a[p][k] * self.x[i, p] for i in range(m) for p in self.patrones
                                       if D.a[p][k] > 0) >= D_k)
        elif D.ronda == "red":
            for i in range(m):
                for k in range(K):
                    vs = [self.y[i, j, k] for j in range(n) if (i, j, k) in self.y]
                    if vs:
                        h.addConstr(h.qsum(vs) <= D.inv[i][k])
        else:
            for i in range(m):
                for k in range(K):
                    vs = [self.y[i, j, k] for j in range(n) if (i, j, k) in self.y]
                    if vs:
                        h.addConstr(h.qsum(D.a[p][k] * self.x[i, p] for p in self.patrones if D.a[p][k] > 0)
                                    - h.qsum(vs) >= 0)
            # corte agregado valido: la produccion total cubre la demanda total de cada pieza
            for k in range(K):
                D_k = sum(D.dem[j][k] for j in range(n))
                if D_k > 0:
                    h.addConstr(h.qsum(D.a[p][k] * self.x[i, p] for i in range(m) for p in self.patrones
                                       if D.a[p][k] > 0) >= D_k)

        # columnas por sitio y por cliente, para las vecindades del LNS
        self.cols_sitio = {i: [] for i in range(m)}
        self.cols_cliente = {j: [] for j in range(n)}
        for (i, p), v in self.x.items():
            self.cols_sitio[i].append(v.index)
        for (i, j), v in self.z.items():
            self.cols_sitio[i].append(v.index)
            self.cols_cliente[j].append(v.index)
        for (i, j, k), v in self.y.items():
            self.cols_sitio[i].append(v.index)
            self.cols_cliente[j].append(v.index)
        self.cols_x = [v.index for v in self.x.values()]
        lp = h.getLp()
        self.lb0, self.ub0 = list(lp.col_lower_), list(lp.col_upper_)

        print(f"modelo: {h.getNumCol()} variables, {h.getNumRow()} restricciones"
              + (f", {len(self.patrones)}/{D.P} patrones no dominados" if D.usa_prod else ""))

    # -- traduccion entre vector de HiGHS y JSON de solucion ---------------------
    def a_json(self, vals) -> dict:
        D, sol = self.D, {}
        if D.usa_prod:
            sol["produccion"] = [{"sitio": i, "patron": p, "veces": int(round(vals[v.index]))}
                                 for (i, p), v in sorted(self.x.items()) if round(vals[v.index]) >= 1]
        if D.usa_env:
            env = []
            for (i, j) in sorted(self.z):
                vec = [0] * D.K
                for k in range(D.K):
                    if (i, j, k) in self.y:
                        vec[k] = int(round(vals[self.y[i, j, k].index]))
                if any(vec):
                    env.append({"sitio": i, "cliente": j, "piezas": vec})
            sol["envios"] = env
        return sol

    def desde_json(self, sol: dict) -> list[float] | None:
        """Vector completo de columnas a partir de una solucion valida (para el arranque)."""
        D = self.D
        vals = [0.0] * self.h.getNumCol()
        if D.usa_prod:
            for r in sol["produccion"]:
                p = self.dom.get(r["patron"], r["patron"])      # patron dominado -> el que lo domina
                vals[self.x[r["sitio"], p].index] += r["veces"]
        if D.usa_env:
            for r in sol["envios"]:
                i, j = r["sitio"], r["cliente"]
                if (i, j) not in self.z:
                    return None
                vals[self.z[i, j].index] = 1
                for k, q in enumerate(r["piezas"]):
                    if q:
                        vals[self.y[i, j, k].index] = q
        return vals


# ---------------------------------------------------------------------------
# Escritura de incumbentes
# ---------------------------------------------------------------------------

class Guardian:
    """Valida y escribe cada solucion mejor que la anterior."""

    def __init__(self, inst, equipo, salida: Path, etiqueta: str):
        self.inst, self.equipo, self.salida, self.etiqueta = inst, equipo, salida, etiqueta
        self.mejor = math.inf
        self.vals = None                                 # vector de columnas de la mejor solucion
        self.lock = threading.Lock()
        self.t0 = time.time()

    def ofrecer(self, cuerpo: dict, origen: str, vals=None) -> bool:
        sol = {"meta": {"equipo": self.equipo, "instancia_id": self.inst["meta"]["id"],
                        "version_esquema": "1.0", "solver": self.etiqueta}, **cuerpo}
        res = validar(self.inst, sol)
        if not res["valida"]:
            print(f"[{origen}] solucion INVALIDA descartada: {res['errores'][:3]}", flush=True)
            return False
        with self.lock:
            if res["objetivo"] >= self.mejor - 1e-6:
                return False
            self.mejor = res["objetivo"]
            self.vals = list(vals) if vals is not None else None
            sol["meta"]["objetivo_reportado"] = res["objetivo"]
            tmp = self.salida.with_suffix(".tmp")
            tmp.write_text(json.dumps(sol, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.salida)                 # atomico: nunca queda un archivo a medias
        print(f">>> [{time.time() - self.t0:7.1f}s] {origen}: objetivo {res['objetivo']:,.3f} "
              f"VALIDA -> {self.salida.name}", flush=True)
        return True


def lns(M: Modelo, G: Guardian, limite: float, sub_t: float, semilla: int = 1):
    """Fija la mejor solucion salvo una vecindad y reoptimiza; repite hasta el limite.

    Vecindades: (a) dos o tres sitios completos (produccion y envios); (b) en la
    ronda integrada, un grupo de clientes cercanos con toda la produccion libre.
    El tamano se adapta: si una vecindad se resuelve al optimo sin mejorar, crece.
    """
    import numpy as np
    import random
    D, h = M.D, M.h
    rng = random.Random(semilla)
    ncol = h.getNumCol()
    h.setOptionValue("output_flag", False)
    coords = [(c["x"], c["y"]) for c in D.inst["clientes"]]
    tam_cli = max(4, D.n // 5)
    tam_sit = 2
    it = mejoras = 0
    while time.time() < limite - 1 and G.vals is not None:
        it += 1
        libres = set()
        if D.ronda == "integrado" and rng.random() < 0.6:
            j0 = rng.randrange(D.n)
            cerca = sorted(range(D.n), key=lambda j: (coords[j][0] - coords[j0][0]) ** 2
                                                    + (coords[j][1] - coords[j0][1]) ** 2)[:tam_cli]
            for j in cerca:
                libres.update(M.cols_cliente[j])
            libres.update(M.cols_x)
            desc = f"{len(cerca)} clientes cerca de C{j0:02d} + produccion"
        else:
            sitios = rng.sample(range(D.m), min(tam_sit, D.m))
            for i in sitios:
                libres.update(M.cols_sitio[i])
            desc = f"sitios {sorted(sitios)}"
        base = G.vals
        lb = [M.lb0[c] if c in libres else round(base[c]) for c in range(ncol)]
        ub = [M.ub0[c] if c in libres else round(base[c]) for c in range(ncol)]
        idx = np.arange(ncol, dtype=np.int32)
        h.changeColsBounds(ncol, idx, np.array(lb, dtype=float), np.array(ub, dtype=float))
        s = highspy.HighsSolution()
        s.col_value = [float(round(v)) for v in base]
        s.value_valid = True
        h.setSolution(s)
        h.setOptionValue("time_limit", max(1.0, min(sub_t, limite - time.time())))
        antes = G.mejor
        try:
            h.run()
        except KeyboardInterrupt:
            break
        info = h.getInfo()
        if info.primal_solution_status == 2:
            v = list(h.getSolution().col_value)
            G.ofrecer(M.a_json(v), f"LNS {desc}", v)
        optimo = h.getModelStatus() == highspy.HighsModelStatus.kOptimal
        if G.mejor < antes - 1e-6:
            mejoras += 1
        elif optimo:                                     # vecindad agotada: agrandarla
            tam_cli = min(D.n, tam_cli + 2)
            if rng.random() < 0.3:
                tam_sit = min(D.m, tam_sit + 1)
        h.clearSolver()
    h.changeColsBounds(ncol, np.arange(ncol, dtype=np.int32), np.array(M.lb0, dtype=float),
                       np.array(M.ub0, dtype=float))
    print(f"LNS: {it} vecindades, {mejoras} con mejora")


def arranque_equipo00(inst: dict, segundos: float) -> dict | None:
    spec = importlib.util.spec_from_file_location("solve00", RAIZ / "equipo00" / "solve.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        return mod.resolver(inst, segundos, 1)
    except SystemExit as e:
        print(f"equipo00 no encontro solucion: {e}")
        return None


# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--instancia", required=True)
    ap.add_argument("--equipo", required=True, help="equipoNN (dos digitos); el archivo se llama igual")
    ap.add_argument("--salida", help="por defecto <equipo>.json en la carpeta actual")
    ap.add_argument("--tiempo", type=float, default=600, help="segundos totales (arranque + MIP)")
    ap.add_argument("--arranque", type=float, default=20, help="segundos para la heuristica de equipo00 (0 = sin ella)")
    ap.add_argument("--hilos", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--inicial", help="JSON de una solucion previa para arranque en caliente (p.ej. una entrega anterior)")
    ap.add_argument("--lns", choices=["auto", "si", "no"], default="auto",
                    help="busqueda de vecindad grande despues del MIP completo (auto: corte e integrado)")
    ap.add_argument("--fase-mip", type=float, default=0.35, help="fraccion del tiempo para el MIP completo antes del LNS")
    ap.add_argument("--sub-t", type=float, default=30, help="segundos por subproblema del LNS")
    a = ap.parse_args()

    if not (len(a.equipo) == 8 and a.equipo.startswith("equipo") and a.equipo[6:].isdigit()):
        print("--equipo debe tener la forma equipoNN, p.ej. equipo07")
        return 2
    t0 = time.time()
    inst = json.loads(Path(a.instancia).read_text(encoding="utf-8"))
    salida = Path(a.salida or f"{a.equipo}.json")
    D = Datos(inst)
    print(f"instancia {inst['meta']['id']}  ronda {D.ronda}  sitios {D.m} clientes {D.n} "
          f"piezas {D.K} patrones {D.P}  Wmin {D.wmin / 1000:g} kg")
    G = Guardian(inst, a.equipo, salida, f"PLEM HiGHS {highspy.Highs().version()}")

    M = Modelo(D, a.hilos)
    iniciales = []
    if a.inicial:
        prev = json.loads(Path(a.inicial).read_text(encoding="utf-8"))
        if prev.get("meta", {}).get("instancia_id") == inst["meta"]["id"]:
            iniciales.append(("inicial", {k: v for k, v in prev.items() if k != "meta"}))
    if a.arranque > 0:
        print(f"arranque: equipo00 durante {a.arranque:g} s ...")
        s0 = arranque_equipo00(inst, a.arranque)
        if s0:
            iniciales.append(("equipo00", s0))
    for nombre, cuerpo in iniciales:
        G.ofrecer(cuerpo, nombre, M.desde_json(cuerpo))
    if G.vals is not None:
        s = highspy.HighsSolution()
        s.col_value = G.vals
        s.value_valid = True
        print("arranque en caliente:", M.h.setSolution(s))

    def al_mejorar(e):
        try:
            v = list(e.data_out.mip_solution)
            G.ofrecer(M.a_json(v), "HiGHS", v)
        except Exception as ex:                          # nunca tumbar el solver desde el callback
            print("error en callback:", ex, flush=True)

    M.h.cbMipImprovingSolution.subscribe(al_mejorar)
    limite = t0 + a.tiempo
    restante = max(5.0, limite - time.time())
    usar_lns = a.lns == "si" or (a.lns == "auto" and D.ronda != "red")
    fase1 = max(min(restante, 60.0), a.fase_mip * restante) if usar_lns else restante
    M.h.setOptionValue("time_limit", fase1)
    print(f"MIP completo: hasta {fase1:.0f} s con {a.hilos} hilos"
          + (f"; luego LNS hasta completar {restante:.0f} s" if usar_lns else ""))
    interrumpido = False
    try:
        M.h.run()
    except KeyboardInterrupt:
        interrumpido = True
        print("interrumpido por el usuario")

    # la solucion final (por si el callback no la vio)
    st = M.h.getModelStatus()
    info = M.h.getInfo()
    if info.primal_solution_status == 2:
        v = list(M.h.getSolution().col_value)
        G.ofrecer(M.a_json(v), "HiGHS final", v)
    cota = info.mip_dual_bound                           # cota global: solo del MIP completo
    print(f"\nestado MIP completo: {M.h.modelStatusToString(st)}")
    if usar_lns and not interrumpido and st != highspy.HighsModelStatus.kOptimal and time.time() < limite - 5:
        M.h.clearSolver()
        print(f"LNS: {limite - time.time():.0f} s, subproblemas de hasta {a.sub_t:g} s")
        lns(M, G, limite, a.sub_t)
    if G.mejor < math.inf:
        gap = (G.mejor - cota) / G.mejor * 100 if cota and cota > -1e30 else float("nan")
        print(f"mejor objetivo: {G.mejor:,.3f}   cota inferior: {cota:,.3f}   gap: {gap:.3f} %")
        print(f"archivo: {salida.resolve()}")
        return 0
    print("no se encontro solucion valida")
    return 1


if __name__ == "__main__":
    sys.exit(main())
