# Esquema de instancia y solución — Fase eliminatoria: Corte y Despacho

Versión 1.0 — Concurso Taller 4, Optimización (UNAL 2026-2).

Problema de **corte de láminas 2D con patrones dados** acoplado a una **red de
abastecimiento de dos etapas** (sitio de corte → cliente) con **peso mínimo
por arco usado**. Este documento define la instancia, la solución y las
reglas exactas que aplica el validador. `validador.py` es la implementación
oficial; `simulador.html` y `visor.html` replican la sección 3 en JavaScript.

Convenciones:

- JSON en UTF-8. Todos los identificadores son enteros que empiezan en `0`
  y coinciden con la posición en su lista.
- Longitudes en mm, pesos en **gramos enteros**, costos en COP, tarifas en
  COP por kg.
- Los datos derivados (peso de cada pieza, cortes de cada patrón, tarifas)
  vienen **explícitos** en la instancia y son la única fuente de verdad. El
  validador nunca los recalcula a partir de dimensiones, densidad o
  coordenadas.

---

## 1. Instancia

```json
{
  "meta": { "id": "E3-S0303-M5N40", "version_esquema": "1.0", "semilla": 303,
            "ronda": "integrado", "fase": "eliminatoria", "tiempo_limite_s": 2700, "hilos": 4 },
  "parametros": { "lamina": {"ancho": 2440, "alto": 1220}, "densidad_g_m2": 11500,
                  "peso_minimo_g": 80000, "unidades": {"...": "..."} },
  "piezas":   [ {"id": 0, "nombre": "T00", "familia": 0, "ancho": 290, "alto": 250, "peso_g": 834}, "..." ],
  "patrones": [ {"id": 0, "piezas": [0, 4, 0, "..."], "num_cortes": 17, "aprovechamiento": 0.8069,
                 "colocacion": [{"pieza": 1, "x": 0, "y": 0, "ancho": 1210, "alto": 300}, "..."],
                 "cortes": [[0, 300, 2440, 300], "..."]}, "..." ],
  "sitios":   [ {"id": 0, "nombre": "Planta A", "x": 120, "y": 64,
                 "costo_lamina": 150000, "costo_corte": 1200, "capacidad_laminas": 66}, "..." ],
  "clientes": [ {"id": 0, "nombre": "C00", "cumulo": 0, "x": 210, "y": 33,
                 "demanda": [0, 12, 0, 7, "..."]}, "..." ],
  "tarifas":  [ [1316, 583, "..."], "..." ]
}
```

### 1.1 `meta`

| Campo | Significado |
|---|---|
| `id` | `E{1,2,3}-S{semilla}-M{sitios}N{clientes}`. La solución debe repetirlo. |
| `ronda` | `"corte"`, `"red"` o `"integrado"`. Define qué se exige y el objetivo (3.4). |
| `tiempo_limite_s`, `hilos` | Informativos. No se verifican. |

### 1.2 `parametros`

| Campo | Significado |
|---|---|
| `lamina` | Tablero estándar, igual en todos los sitios. |
| `densidad_g_m2` | Densidad superficial del material. Solo explica de dónde salen los `peso_g`; **no** se usa para validar. |
| `peso_minimo_g` | `W_min`: si un sitio envía algo a un cliente, el envío completo de ese arco debe pesar al menos esto. Lo fija la transportadora y es global. |

### 1.3 `piezas`

`K` tipos de corte rectangulares. `peso_g` es el peso de **una** pieza
(= densidad × área, redondeado al gramo). No se permite rotar piezas (veta
de la madera). `familia` agrupa tipos de altura parecida.

### 1.4 `patrones`

Lista **fija y conocida** de `P` formas de cortar una lámina. Ningún equipo
puede inventar patrones nuevos.

- `piezas[k]`: cuántas piezas de tipo `k` salen de una lámina cortada así.
- `num_cortes`: número de cortes rectos de guillotina que requiere el
  patrón. Partir una tabla en dos es un corte. Es igual a `len(cortes)`.
- `colocacion` y `cortes`: geometría del patrón (guillotina de 2 etapas:
  tiras horizontales y luego piezas dentro de cada tira). Sirven para
  dibujar y para auditar `num_cortes`; el validador no los usa.
- `aprovechamiento`: fracción del área de la lámina que queda en piezas.

### 1.5 `sitios`

`m` plantas de corte.

| Campo | Rondas | Significado |
|---|---|---|
| `costo_lamina` | corte, integrado | COP por lámina usada. |
| `costo_corte` | corte, integrado | COP por cada corte. |
| `capacidad_laminas` | corte, integrado | Máximo de láminas que el sitio puede cortar. |
| `inventario` | red | Lista de `K` enteros: piezas ya cortadas disponibles en el sitio. |

### 1.6 `clientes`

`n` clientes. `demanda[k]` son las piezas de tipo `k` que pide; se entrega
**exacta**. Un cliente puede recibir de varios sitios. `cumulo` indica el
grupo geográfico del cliente. Todo cliente pide en total al menos `W_min`.

### 1.7 `tarifas`

Matriz `m × n` de enteros: COP por kg enviado del sitio `i` al cliente `j`.

Toda instancia publicada tiene al menos una solución válida.

---

## 2. Solución

```json
{
  "meta": { "equipo": "equipo07", "instancia_id": "E3-S0303-M5N40", "version_esquema": "1.0",
            "solver": "Pyomo + HiGHS", "objetivo_reportado": 60684683.515 },
  "produccion": [ {"sitio": 0, "patron": 12, "veces": 9}, {"sitio": 3, "patron": 40, "veces": 21} ],
  "envios":     [ {"sitio": 0, "cliente": 5, "piezas": [0, 12, 0, 7, 0, "..."]} ]
}
```

| Bloque | Rondas | Significado |
|---|---|---|
| `meta.equipo` | todas | `equipoNN`, igual al nombre del archivo `equipoNN.json`. |
| `meta.instancia_id` | todas | Debe coincidir con `meta.id` de la instancia. |
| `meta.objetivo_reportado` | opcional | Solo se muestra si no coincide con el calculado. |
| `produccion` | corte, integrado | `veces` ≥ 1: láminas del sitio `sitio` cortadas con el patrón `patron`. Los pares que no aparecen valen 0. |
| `envios` | red, integrado | Un registro por arco usado; `piezas` = vector de `K` enteros con lo que va de `sitio` a `cliente`. Los arcos que no aparecen no se usan. |

La solución **no declara** costos ni qué arcos se usan: el validador los
deduce. En la ronda `corte` se ignora `envios`; en `red` se ignora
`produccion`.

---

## 3. Reglas de validación y cálculo

### 3.1 Estructura

1. `meta.equipo`, `meta.instancia_id` y `meta.version_esquema` existen;
   `instancia_id` coincide y `version_esquema == "1.0"`.
2. `produccion` (si aplica) es una lista no vacía. Cada registro tiene
   `sitio` en `0..m-1`, `patron` en `0..P-1` y `veces` entero ≥ 1. El par
   `(sitio, patron)` no se repite.
3. `envios` (si aplica) es una lista no vacía. Cada registro tiene `sitio`
   en `0..m-1`, `cliente` en `0..n-1` y `piezas` con `K` enteros ≥ 0. El par
   `(sitio, cliente)` no se repite y el envío no está vacío.

### 3.2 Factibilidad

Notación: `L_i` = láminas que corta el sitio `i`; `Prod_ik` = piezas de tipo
`k` que produce el sitio `i`; `Sale_ik` = piezas de tipo `k` que envía el
sitio `i` a todos los clientes; `Peso_ij` = peso en gramos del envío de `i`
a `j`.

| Regla | Rondas |
|---|---|
| **Capacidad:** `L_i ≤ capacidad_laminas_i` para todo `i`. | corte, integrado |
| **Demanda agregada:** lo producido entre todos los sitios cubre la demanda sumada de todos los clientes, para cada tipo `k`. | corte |
| **Demanda exacta:** cada cliente recibe, sumando todos los sitios, exactamente su `demanda[k]` de cada tipo. | red, integrado |
| **Peso mínimo:** `Peso_ij ≥ peso_minimo_g` para todo arco declarado. | red, integrado |
| **Inventario:** `Sale_ik ≤ inventario_ik`. | red |
| **Producción cubre envíos:** `Sale_ik ≤ Prod_ik`. | integrado |

El validador reporta **todas** las violaciones que encuentra (hasta 25),
no solo la primera.

### 3.3 Costos e indicadores

```
costo_produccion = Σ sobre registros de produccion:  veces · (costo_lamina_sitio + costo_corte_sitio · num_cortes_patron)   (entero)
costo_envio      = Σ sobre registros de envios:      tarifas[sitio][cliente] · Peso / 1000                                  (múltiplo de 0,001)
```

El validador acumula `tarifas · peso_g` en enteros y divide al final, así
que el resultado es exacto (sin errores de punto flotante).

| Indicador | Definición |
|---|---|
| `valida`, `errores` | Resultado de 3.1 y 3.2. |
| `objetivo` | Según la ronda (3.4). |
| `costo_produccion`, `costo_envio` | Ver arriba (`null` si la ronda no los usa). |
| `laminas`, `laminas_por_sitio`, `cortes` | Totales de producción. |
| `aprovechamiento` | Área total demandada / área de las láminas usadas. |
| `num_envios`, `peso_total_kg` | Arcos usados y peso despachado. |
| `sobrante` | Ronda integrada: `Prod_ik − Sale_ik` por sitio y pieza. |
| `detalle_produccion`, `detalle_envios` | Por registro: cortes, costo, peso, tarifa (para el simulador). |

### 3.4 Objetivo por ronda (a minimizar, en COP)

| Ronda | Objetivo | Qué se exige |
|---|---|---|
| `corte` | `costo_produccion` | Solo `produccion`. La demanda se suma entre clientes; no hay envío. |
| `red` | `costo_envio` | Solo `envios`. Las piezas ya están cortadas (`inventario`). |
| `integrado` | `costo_produccion + costo_envio` | Ambos bloques. |

---

## 4. Puntaje y clasificación

- Puntaje de ronda = `100 · (referencia / objetivo)²`. Inválida, tardía o con
  `instancia_id` distinto = 0. Superar la referencia da más de 100.
- Puntaje de la eliminatoria = suma de las tres rondas.
- **Clasifican los 10 primeros** a la siguiente fase. Desempate: mayor
  puntaje en la ronda `integrado`, luego en `red`, luego la hora de la
  última entrega válida.
