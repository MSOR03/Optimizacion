# Solver PLEM — Fase eliminatoria (Corte y Despacho)

`plem.py` resuelve las tres rondas con un modelo de programación lineal entera
mixta en **HiGHS** (vía `highspy`). La ronda se lee de la instancia; no hay
que cambiar nada entre rondas.

## Instalación (una sola vez)

Desde la carpeta del paquete (`fase_eliminatoria_estudiantes/`):

```bash
python3 -m venv .venv
.venv/bin/pip install highspy
```

## Uso el día del concurso

```bash
.venv/bin/python solver_plem/plem.py --instancia RUTA/E3-XXXX.json --equipo equipoNN --tiempo 2400
```

- Escribe `equipoNN.json` en la carpeta actual (o donde diga `--salida`).
- **El archivo se reescribe cada vez que aparece una solución mejor**, y solo
  después de pasar por `validador.py`. La escritura es atómica: pueden subir
  el archivo en cualquier momento sin riesgo de subir uno a medias.
- Primero corre la heurística de `equipo00` (`--arranque`, 20 s por defecto).
  Su solución se escribe de inmediato (para la entrega temprana) y se le pasa
  a HiGHS como arranque en caliente.
- `Ctrl-C` detiene el solver; el archivo conserva la mejor solución.
- `--inicial archivo.json` agrega otra solución de arranque, por ejemplo una
  entrega anterior si hay que reiniciar el solver.
- `--tiempo` es el total en segundos. Dejen margen para subir el archivo
  antes del cierre (para una ronda de 45 min, `--tiempo 2400` está bien).
- Opciones del LNS: `--lns auto|si|no` (auto = corte e integrado),
  `--fase-mip 0.35` (fracción del tiempo para el MIP completo) y
  `--sub-t 30` (segundos por subproblema).

## Estrategia en dos fases

1. **MIP completo** con arranque en caliente, durante el 35 % del tiempo (mínimo
   60 s). Da la cota inferior global (el gap que se imprime al final).
2. **LNS (búsqueda de vecindad grande)** el resto del tiempo: se fija la mejor
   solución salvo una vecindad y HiGHS reoptimiza solo esa parte. Las vecindades
   son (a) 2 o 3 plantas completas, con su producción y sus envíos, o (b) en la
   integrada, un grupo de clientes cercanos con toda la producción libre. Si una
   vecindad se agota sin mejorar, crece.

La ronda `red` no usa LNS: HiGHS la resuelve al óptimo en segundos.

## Resultados de prueba (MacBook, 4-6 hilos)

| Instancia | equipo00 | PLEM | Tiempo | Gap |
|---|---|---|---|---|
| E1 corte (práctica) | 40.707.000 (guía) | 38.743.000 | 120 s | 0,09 % |
| E2 red (práctica) | 13.884.656 | **11.100.814,832 (óptimo)** | 33 s | 0 % |
| E3 integrado (práctica) | 66.381.349 | 63.242.729 (solo MIP) | 300 s | 0,34 % |
| corte, semilla 771 | 44.470.100 | **40.063.700 (óptimo)** | < 90 s | 0 % |
| red, semilla 772 | 20.863.912 | **17.513.084 (óptimo)** | < 90 s | 0 % |
| integrado, semilla 773 | 52.000.955 | 50.174.435 (solo MIP) / **49.754.657 (MIP+LNS)** | 300 s | 1,2 % |

En la integrada, con el mismo tiempo, el LNS mejora el MIP solo en ~0,8 %
(≈ 1,7 puntos de la fórmula).

### Ensayo de 40 min (E3 integrado, `--tiempo 2400`, 6 hilos)

| Momento | MIP + LNS | MIP solo |
|---|---|---|
| 20 s (equipo00) | 66.381.349 | 66.381.349 |
| 1 min | 63.788.338 | 63.788.338 |
| 5 min | 63.242.729 | 63.242.729 |
| 40 min | **63.164.021** (gap 0,20 %) | 63.181.017 (gap 0,21 %) |

Casi toda la mejora llega en los primeros 5 minutos. De ahí en adelante se
gana ~0,1 % (≈ 0,25 puntos). Con LNS, la última mejora llegó al minuto 19.

## Modelo

Índices: sitio `i`, cliente `j`, pieza `k`, patrón `p`.

| Variable | Significado |
|---|---|
| `x_ip ∈ Z+` | láminas que corta el sitio `i` con el patrón `p` |
| `y_ijk ∈ Z+` | piezas `k` que van de `i` a `j` |
| `z_ij ∈ {0,1}` | se usa el arco `i → j` |

- **Corte:** `min Σ c_ip x_ip`, capacidad por sitio y producción total ≥ demanda total.
- **Red:** `min Σ T_ij w_k y_ijk / 1000`, con demanda exacta, inventario y
  `Wmin z_ij ≤ Σ_k w_k y_ijk ≤ W_j z_ij`.
- **Integrado:** las dos cosas, más `Σ_j y_ijk ≤ Σ_p a_pk x_ip` (cada sitio
  envía solo lo que corta).

Refuerzos que ayudan al solver:

- `y_ijk ≤ min(d_jk, inv_ik) · z_ij` (más ajustada que una M grande).
- Se eliminan los arcos que nunca pueden llegar al peso mínimo.
- `Σ_i z_ij ≤ ⌊W_j / Wmin⌋`: como cada arco pesa al menos `Wmin`, un cliente no
  puede recibir de más plantas que eso.
- Se eliminan los patrones dominados (otro patrón da al menos las mismas
  piezas a un costo igual o menor en todas las plantas).
- En la ronda integrada se agrega el corte agregado de demanda total.
