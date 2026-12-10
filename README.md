# Fase eliminatoria — Corte y Despacho

Concurso Taller 4 · Optimización · UNAL 2026-2

Una empresa corta tableros estándar de madera (2440 × 1220 mm) en piezas
rectangulares y las despacha a sus clientes. Tiene **varias plantas de
corte**, cada una con su propio costo por lámina, costo por corte y
capacidad. Cada cliente pide una cantidad **exacta** de cada tipo de pieza y
puede recibir de varias plantas. La transportadora solo acepta un envío
planta → cliente si pesa **al menos `W_min`**, y el peso depende de la mezcla
de piezas que lleve el arco.

Ustedes deciden **cuántas láminas corta cada planta con cada patrón** y
**qué piezas manda cada planta a cada cliente**, al menor costo total.

**Pasan a la siguiente fase los 10 equipos con mayor puntaje acumulado.**

## Rondas

| Ronda | Instancia | Ustedes entregan | Objetivo (COP, minimizar) |
|---|---|---|---|
| 1 · `corte` | `E1-…` | `produccion` | costo de láminas + cortes para cubrir la demanda total |
| 2 · `red` | `E2-…` | `envios` | costo de envío, con piezas ya cortadas en inventario |
| 3 · `integrado` | `E3-…` | `produccion` y `envios` | producción + envío |

Todos los equipos reciben la misma instancia en cada ronda. Las instancias
son grandes a propósito: un solver exacto **no** demuestra optimalidad en el
tiempo de la ronda. Gana quien modele bien y use bien el tiempo
(arranques en caliente, cotas, heurísticas, descomposición, lo que quieran).

## Reglas clave (detalle exacto en `ESQUEMA.md`)

- **Patrones fijos.** Solo se pueden usar los patrones de la instancia. Cada
  patrón dice cuántas piezas de cada tipo salen de una lámina y cuántos
  cortes requiere (partir la tabla en dos es un corte).
- Costo de una lámina cortada con el patrón `p` en la planta `i`:
  `costo_lamina_i + costo_corte_i × num_cortes_p`.
- **Capacidad:** láminas por planta ≤ `capacidad_laminas`.
- **Demanda exacta:** cada cliente recibe exactamente lo que pide, sumando
  todas las plantas.
- **Producción ≥ envío** en cada planta y tipo de pieza (ronda integrada).
- **Peso mínimo:** todo arco que declaren debe pesar ≥ `peso_minimo_g`. El
  peso de cada pieza (`peso_g`) viene en la instancia; no lo recalculen.
- Envío: `tarifas[i][j]` (COP/kg) × peso del arco en kg.

## Entrega

Un archivo `equipoNN.json` (su número de equipo, dos dígitos) en la carpeta
compartida que indique el organizador. Pueden entregar varias veces:
**cuenta la última versión antes del cierre**. Una solución inválida, tardía
o con `instancia_id` equivocado vale 0.

```json
{
  "meta": {"equipo": "equipo07", "instancia_id": "E3-S0303-M5N40", "version_esquema": "1.0",
           "solver": "Pyomo + HiGHS 40 min", "objetivo_reportado": 64123456.789},
  "produccion": [{"sitio": 0, "patron": 12, "veces": 9}, {"sitio": 3, "patron": 40, "veces": 21}],
  "envios": [{"sitio": 0, "cliente": 5, "piezas": [0, 12, 0, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]}]
}
```

**Puntaje de ronda** = `100 × (referencia / su_costo)²`. Superar la referencia
del organizador da más de 100. El puntaje de la eliminatoria es la suma de
las tres rondas. Desempate: mayor puntaje en la ronda integrada, luego en la
ronda red, luego la hora más temprana de la última entrega válida.

## Herramientas

| Archivo | Para qué |
|---|---|
| `FASE_ELIMINATORIA.pdf` | Resumen de las reglas en dos páginas. |
| `GUIA_CONCURSO.md` | **Empiecen aquí.** Explicación paso a paso con ejemplos reales de las instancias de práctica. |
| `ESQUEMA.md` | Formato exacto de instancia y solución, y las reglas que aplica el validador. |
| `validador.py` | **El validador oficial.** Si pasa aquí, pasa en el concurso. `python validador.py instancia.json equipoNN.json` |
| `simulador.html` | Abran en el navegador, carguen instancia y solución: mapa de envíos (arcos bajo el mínimo en rojo), patrones dibujados con sus cortes, capacidad por planta, sobrantes y costos. |
| `visor.html` | El tablero que se proyecta durante el concurso. Pueden cargar varias soluciones suyas para compararlas. |
| `generador.py` | Genera instancias nuevas para practicar: `python generador.py --semilla 77 --ronda integrado --salida mia.json` |
| `equipo00/solve.py` | Solver de ejemplo (voraz + recocido simulado, sin librerías). Muestra el formato; un buen modelo PLEM le gana con holgura. |
| `instancias_practica/` | Una instancia por ronda, del mismo tamaño que las del concurso. |
| `prueba_simulador/` | Instancia + una solución válida + una inválida, para probar las páginas. |

El validador también se usa como módulo:

```python
from validador import validar
res = validar(instancia, solucion)   # res["valida"], res["errores"], res["objetivo"], ...
```

## Sugerencias

- Empiecen por una solución factible cualquiera (por ejemplo, la de
  `equipo00`) y entréguenla temprano. Luego mejoren y vuelvan a entregar.
- Validen **siempre** antes de entregar.
