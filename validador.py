"""
Validador oficial de la fase eliminatoria: Corte y Despacho.

Implementa literalmente la seccion 3 de ESQUEMA.md.  Es el mismo
codigo que usa el organizador el dia del concurso: si una solucion pasa aqui,
pasa alla.

Uso:
    python validador.py instancia.json solucion.json          # resumen legible
    python validador.py instancia.json solucion.json --json   # indicadores completos en JSON

Como modulo:
    from validador import validar
    resultado = validar(instancia_dict, solucion_dict)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RONDAS = ("corte", "red", "integrado")
MAX_ERRORES = 25


def _es_entero(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


# ---------------------------------------------------------------------------
# 3.1 Comprobaciones
# ---------------------------------------------------------------------------

def _comprobar(inst: dict, sol: dict) -> tuple[list[str], dict]:
    """Devuelve (errores, datos agregados).  No se detiene en el primer error."""
    E: list[str] = []
    ronda = inst["meta"]["ronda"]
    K, P = len(inst["piezas"]), len(inst["patrones"])
    m, n = len(inst["sitios"]), len(inst["clientes"])
    peso = [p["peso_g"] for p in inst["piezas"]]
    wmin = inst["parametros"]["peso_minimo_g"]

    meta = sol.get("meta")
    if not isinstance(meta, dict):
        return ["la solucion no tiene bloque 'meta'"], {}
    for campo in ("equipo", "instancia_id", "version_esquema"):
        if campo not in meta:
            E.append(f"meta.{campo} es obligatorio")
    if meta.get("instancia_id") != inst["meta"]["id"]:
        E.append(f"meta.instancia_id={meta.get('instancia_id')!r} no coincide con la instancia {inst['meta']['id']!r}")
    if meta.get("version_esquema") != "1.0":
        E.append("meta.version_esquema debe ser '1.0'")
    if E:
        return E, {}

    usa_prod = ronda in ("corte", "integrado")
    usa_env = ronda in ("red", "integrado")
    prod_ik = [[0] * K for _ in range(m)]
    lam_i = [0] * m
    env_ik = [[0] * K for _ in range(m)]
    rec_jk = [[0] * K for _ in range(n)]

    # -- produccion -----------------------------------------------------------
    if usa_prod:
        prod = sol.get("produccion")
        if not isinstance(prod, list) or not prod:
            E.append("produccion debe ser una lista no vacia")
            prod = []
        vistos = set()
        for t, r in enumerate(prod):
            i, p, z = (r.get("sitio"), r.get("patron"), r.get("veces")) if isinstance(r, dict) else (None,) * 3
            if not (_es_entero(i) and 0 <= i < m):
                E.append(f"produccion[{t}]: sitio={i!r} fuera de rango 0..{m - 1}")
                continue
            if not (_es_entero(p) and 0 <= p < P):
                E.append(f"produccion[{t}]: patron={p!r} fuera de rango 0..{P - 1}")
                continue
            if not (_es_entero(z) and z >= 1):
                E.append(f"produccion[{t}]: veces={z!r} debe ser un entero >= 1")
                continue
            if (i, p) in vistos:
                E.append(f"produccion[{t}]: el par (sitio {i}, patron {p}) esta repetido")
                continue
            vistos.add((i, p))
            lam_i[i] += z
            for k, a in enumerate(inst["patrones"][p]["piezas"]):
                prod_ik[i][k] += a * z
        for i, s in enumerate(inst["sitios"]):
            if lam_i[i] > s["capacidad_laminas"]:
                E.append(f"sitio {i}: usa {lam_i[i]} laminas y su capacidad es {s['capacidad_laminas']}")

    # -- envios ---------------------------------------------------------------
    if usa_env:
        env = sol.get("envios")
        if not isinstance(env, list) or not env:
            E.append("envios debe ser una lista no vacia")
            env = []
        vistos = set()
        for t, r in enumerate(env):
            i, j, x = (r.get("sitio"), r.get("cliente"), r.get("piezas")) if isinstance(r, dict) else (None,) * 3
            if not (_es_entero(i) and 0 <= i < m):
                E.append(f"envios[{t}]: sitio={i!r} fuera de rango 0..{m - 1}")
                continue
            if not (_es_entero(j) and 0 <= j < n):
                E.append(f"envios[{t}]: cliente={j!r} fuera de rango 0..{n - 1}")
                continue
            if not (isinstance(x, list) and len(x) == K and all(_es_entero(q) and q >= 0 for q in x)):
                E.append(f"envios[{t}] ({i}->{j}): piezas debe ser una lista de {K} enteros >= 0")
                continue
            if (i, j) in vistos:
                E.append(f"envios[{t}]: el arco (sitio {i}, cliente {j}) esta repetido")
                continue
            vistos.add((i, j))
            w = sum(q * peso[k] for k, q in enumerate(x))
            if w == 0:
                E.append(f"envios[{t}] ({i}->{j}): envio vacio")
                continue
            if w < wmin:
                E.append(f"envios[{t}] ({i}->{j}): pesa {w / 1000:g} kg, menos que el minimo {wmin / 1000:g} kg")
            for k, q in enumerate(x):
                env_ik[i][k] += q
                rec_jk[j][k] += q

        for j, c in enumerate(inst["clientes"]):
            for k in range(K):
                if rec_jk[j][k] != c["demanda"][k]:
                    E.append(f"cliente {j}, pieza {k}: recibe {rec_jk[j][k]} y pide {c['demanda'][k]} (demanda exacta)")

        for i, s in enumerate(inst["sitios"]):
            disponible = prod_ik[i] if ronda == "integrado" else s["inventario"]
            fuente = "produce" if ronda == "integrado" else "tiene en inventario"
            for k in range(K):
                if env_ik[i][k] > disponible[k]:
                    E.append(f"sitio {i}, pieza {k}: envia {env_ik[i][k]} y {fuente} {disponible[k]}")

    # -- ronda corte: demanda agregada ------------------------------------------
    if ronda == "corte":
        for k in range(K):
            D = sum(c["demanda"][k] for c in inst["clientes"])
            P_k = sum(prod_ik[i][k] for i in range(m))
            if P_k < D:
                E.append(f"pieza {k}: se producen {P_k} y la demanda total es {D}")

    return E, {"prod_ik": prod_ik, "lam_i": lam_i, "env_ik": env_ik}


# ---------------------------------------------------------------------------
# 3.2 Costos
# ---------------------------------------------------------------------------

def costos(inst: dict, sol: dict) -> dict:
    ronda = inst["meta"]["ronda"]
    peso = [p["peso_g"] for p in inst["piezas"]]
    L, H = inst["parametros"]["lamina"]["ancho"], inst["parametros"]["lamina"]["alto"]
    area = [p["ancho"] * p["alto"] for p in inst["piezas"]]

    cp = 0
    cortes = 0
    laminas = 0
    detalle_prod = []
    if ronda in ("corte", "integrado"):
        for r in sol["produccion"]:
            s, p, z = inst["sitios"][r["sitio"]], inst["patrones"][r["patron"]], r["veces"]
            c = z * (s["costo_lamina"] + s["costo_corte"] * p["num_cortes"])
            cp += c
            cortes += z * p["num_cortes"]
            laminas += z
            detalle_prod.append({"sitio": r["sitio"], "patron": r["patron"], "veces": z,
                                 "cortes": z * p["num_cortes"], "costo": c})

    ce_mili = 0
    peso_total = 0
    detalle_env = []
    if ronda in ("red", "integrado"):
        for r in sol["envios"]:
            w = sum(q * peso[k] for k, q in enumerate(r["piezas"]))
            t = inst["tarifas"][r["sitio"]][r["cliente"]]
            ce_mili += t * w
            peso_total += w
            detalle_env.append({"sitio": r["sitio"], "cliente": r["cliente"], "peso_g": w,
                                "tarifa": t, "costo": t * w / 1000})

    area_dem = sum(area[k] * c["demanda"][k] for c in inst["clientes"] for k in range(len(area)))
    return {
        "costo_produccion": cp,
        "costo_envio": ce_mili / 1000,
        "_ce_mili": ce_mili,
        "laminas": laminas,
        "cortes": cortes,
        "aprovechamiento": round(area_dem / (laminas * L * H), 4) if laminas else None,
        "num_envios": len(detalle_env),
        "peso_total_kg": peso_total / 1000,
        "detalle_produccion": detalle_prod,
        "detalle_envios": detalle_env,
    }


# ---------------------------------------------------------------------------
# Punto de entrada (3.3 y 3.4)
# ---------------------------------------------------------------------------

def validar(inst: dict, sol: dict) -> dict:
    """Devuelve el diccionario de indicadores de la seccion 3.3."""
    ronda = inst["meta"]["ronda"]
    res: dict = {
        "valida": False, "errores": [], "ronda": ronda,
        "equipo": (sol.get("meta") or {}).get("equipo") if isinstance(sol, dict) else None,
        "objetivo": None,
        "objetivo_reportado": (sol.get("meta") or {}).get("objetivo_reportado") if isinstance(sol, dict) else None,
        "costo_produccion": None, "costo_envio": None, "laminas": None, "laminas_por_sitio": None,
        "cortes": None, "aprovechamiento": None, "num_envios": None, "peso_total_kg": None,
        "sobrante": None, "detalle_produccion": None, "detalle_envios": None,
    }
    if ronda not in RONDAS:
        res["errores"].append(f"ronda desconocida en la instancia: {ronda!r}")
        return res
    try:
        errores, agg = _comprobar(inst, sol)
    except (AttributeError, KeyError, TypeError) as e:
        res["errores"].append(f"estructura incorrecta: {e!r}")
        return res
    if errores:
        res["errores"] = errores[:MAX_ERRORES] + ([f"... y {len(errores) - MAX_ERRORES} errores mas"]
                                                 if len(errores) > MAX_ERRORES else [])
        return res

    c = costos(inst, sol)
    for k in ("costo_produccion", "costo_envio", "laminas", "cortes", "aprovechamiento",
              "num_envios", "peso_total_kg", "detalle_produccion", "detalle_envios"):
        res[k] = c[k]
    if ronda != "red":
        res["laminas_por_sitio"] = agg["lam_i"]
    if ronda == "integrado":
        res["sobrante"] = [[agg["prod_ik"][i][k] - agg["env_ik"][i][k] for k in range(len(inst["piezas"]))]
                           for i in range(len(inst["sitios"]))]
    if ronda == "corte":
        res["costo_envio"] = None
        res["objetivo"] = c["costo_produccion"]
    elif ronda == "red":
        res["costo_produccion"] = None
        res["objetivo"] = c["costo_envio"]
    else:
        res["objetivo"] = (c["costo_produccion"] * 1000 + c["_ce_mili"]) / 1000
    res["valida"] = True
    return res


def _fmt(v) -> str:
    return "-" if v is None else f"{v:,.3f}".rstrip("0").rstrip(".")


def _resumen(res: dict) -> str:
    if not res["valida"]:
        return "INVALIDA\n  " + "\n  ".join(res["errores"])
    lineas = [f"VALIDA  (ronda {res['ronda']}, equipo {res['equipo']})",
              f"  objetivo (COP)    : {_fmt(res['objetivo'])}"]
    rep = res["objetivo_reportado"]
    if isinstance(rep, (int, float)) and abs(rep - res["objetivo"]) > 0.0005:
        lineas.append(f"  objetivo reportado: {_fmt(rep)}  <-- no coincide")
    if res["costo_produccion"] is not None:
        lineas.append(f"  costo produccion  : {_fmt(res['costo_produccion'])}")
        lineas.append(f"  laminas           : {res['laminas']}  por sitio {res['laminas_por_sitio']}")
        lineas.append(f"  cortes            : {res['cortes']}")
        lineas.append(f"  aprovechamiento   : {res['aprovechamiento']:.1%}")
    if res["costo_envio"] is not None:
        lineas.append(f"  costo envio       : {_fmt(res['costo_envio'])}")
        lineas.append(f"  envios (arcos)    : {res['num_envios']}  ({res['peso_total_kg']:g} kg)")
    return "\n".join(lineas)


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    inst = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    sol = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    res = validar(inst, sol)
    if "--json" in argv:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(_resumen(res))
    return 0 if res["valida"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
