# Guía de la fase eliminatoria: Corte y Despacho

Esta guía explica, paso a paso, cómo funciona la fase eliminatoria y qué
deben entregar los equipos, con ejemplos tomados de las instancias de
práctica de este paquete. Las reglas formales están en
`ESQUEMA.md`; si algo aquí parece contradecirlo, manda el esquema.

## 1. La historia del problema

Una empresa vende piezas de madera cortadas a la medida. Todas salen del
mismo tablero estándar de **2440 × 1220 mm**. La empresa tiene **5 plantas de
corte** y **40 clientes** repartidos en un mapa de 300 × 300 km. Cada cliente
pide una cantidad exacta de algunos de los **14 tipos de pieza**.

Cada planta tiene sus propios precios: lo que le cuesta una lámina, lo que
cobra por cada corte de sierra y cuántas láminas puede cortar como máximo.
Las láminas solo se pueden cortar de alguna de las **80 formas (patrones)**
que trae la instancia; nadie puede inventar patrones nuevos.

Después las piezas viajan de la planta al cliente. El flete se cobra **por
kilogramo** y la tarifa depende del par planta–cliente. Todas las piezas son
del mismo material, así que el peso de un envío depende de la **mezcla de
piezas** que lleve. La transportadora pone una condición: **si una planta le
manda algo a un cliente, ese envío debe pesar al menos `W_min`**. Un cliente
puede recibir de varias plantas, pero cada arco que se use debe superar ese
mínimo.

## 2. Las tres rondas

| Ronda | Qué decide el equipo | Qué se minimiza | Bloques de la solución |
|---|---|---|---|
| 1 `corte` | cuántas láminas corta cada planta con cada patrón | costo de láminas + cortes | solo `produccion` |
| 2 `red` | qué piezas manda cada planta a cada cliente, desde un inventario ya cortado | costo de envío | solo `envios` |
| 3 `integrado` | las dos cosas a la vez | producción + envío | ambos |

**Pasan a la siguiente fase los 10 equipos con mayor puntaje sumando las
tres rondas.**

## 3. Cómo transcurre una ronda

1. **Se publica la instancia.** El organizador la genera con una semilla
   secreta y la sube a la carpeta compartida. Nadie la conoce antes. Es la
   misma para todos los equipos.
2. **Corre el reloj.** Cada equipo trabaja en sus propias máquinas con el
   método que quiera: un modelo de programación lineal entera mixta con
   Gurobi, HiGHS o CBC, heurísticas propias o una combinación. El organizador
   no ejecuta código de nadie. Las instancias son grandes a propósito: un
   solver exacto no demuestra el óptimo en el tiempo de la ronda.
3. **Se entrega un archivo.** El equipo sube `equipoNN.json` a la carpeta de
   la ronda. Puede subirlo cuantas veces quiera: **vale la última versión
   antes del cierre.** Lo que llegue después anula la entrega.
4. **El tablero se actualiza en vivo.** Un programa revisa la carpeta cada
   pocos segundos, valida cada archivo con el mismo validador que tienen los
   equipos, calcula el puntaje y lo proyecta.
5. **Al cierre, la revelación.** El visor muestra la red de despacho de cada
   equipo, de peor a mejor, y revela el ranking fila por fila.
6. **Al final de las tres rondas, la clasificación.** Se suman los puntajes y
   se revela la tabla de abajo hacia arriba hasta la línea de los 10 que
   pasan.

## 4. El formato de la instancia

Fragmento real de `instancias_practica/E3-S0303-M5N40.json`:

```json
{
  "meta": { "id": "E3-S0303-M5N40", "version_esquema": "1.0", "semilla": 303,
            "ronda": "integrado", "fase": "eliminatoria", "tiempo_limite_s": 2700, "hilos": 4 },
  "parametros": { "lamina": {"ancho": 2440, "alto": 1220}, "densidad_g_m2": 11500,
                  "peso_minimo_g": 80000 },
  "piezas": [
    {"id": 0, "nombre": "T00", "familia": 0, "ancho": 970, "alto": 200, "peso_g": 2231},
    {"id": 1, "nombre": "T01", "familia": 1, "ancho": 450, "alto": 200, "peso_g": 1035},
    ...
  ],
  "patrones": [
    ...
    {"id": 31, "piezas": [0,0,0,0,0,0,0,3,0,0,0,1,0,1], "num_cortes": 8, "aprovechamiento": 0.8301,
     "colocacion": [{"pieza": 11, "x": 0, "y": 0, "ancho": 920, "alto": 550}, ...],
     "cortes": [[0, 550, 2440, 550], [920, 0, 920, 550], ...]},
    ...
  ],
  "sitios": [
    {"id": 0, "nombre": "Planta A", "x": 259, "y": 178, "costo_lamina": 150000, "costo_corte": 400,  "capacidad_laminas": 70},
    {"id": 1, "nombre": "Planta B", "x": 196, "y": 99,  "costo_lamina": 159000, "costo_corte": 2400, "capacidad_laminas": 81},
    ...
  ],
  "clientes": [
    {"id": 0, "nombre": "C00", "cumulo": 0, "x": 153, "y": 178, "demanda": [0,72,0,0,0,4,0,0,0,0,0,0,0,0]},
    {"id": 1, "nombre": "C01", "cumulo": 1, "x": 71,  "y": 181, "demanda": [0,0,0,0,0,20,20,0,0,0,15,0,24,27]},
    ...
  ],
  "tarifas": [[2006, 3580, 4513, ...], [2077, 2811, 4183, ...], ...]
}
```

Cómo leerlo:

- **`peso_minimo_g: 80000`** es `W_min` = 80 kg. Todos los pesos están en
  gramos enteros.
- **Piezas.** T01 mide 450 × 200 mm y pesa **1035 g**. Ese número es la
  fuente de verdad: no lo recalculen con la densidad, porque viene
  redondeado al gramo. No se permite rotar piezas (por la veta de la madera).
- **Patrones.** El patrón 31 da, por cada lámina, 3 piezas T07, 1 T11 y
  1 T13 (las posiciones 7, 11 y 13 de su vector `piezas`). Necesita
  **8 cortes**. Así se cuentan:

  ```
  ┌──────────────────────────────────────────────┐  y = 1220
  │ desperdicio                                  │
  ├──────────────────────┬─────────────────────┬─┤  y = 1100  corte 1
  │        T07           │        T07          │ │            cortes 2 y 3 (x = 1150, x = 2300)
  ├──────────────┬───────┴───────────┬───────┬─┴─┤  y = 550   corte 4
  │     T11      │       T07         │ (des.)│   │            corte 5 (recorte de T13 en y = 250)
  │              │                   ├───────┤   │
  │              │                   │  T13  │   │            cortes 6, 7 y 8 (x = 920, 2070, 2340)
  └──────────────┴───────────────────┴───────┴───┘  y = 0
  ```

  Es un corte en guillotina de dos etapas: primero se separan tiras
  horizontales y luego cada tira se trocea. Cada pasada recta de la sierra es
  un corte, incluida la que separa el desperdicio. `colocacion` y `cortes`
  traen la geometría exacta; el simulador la dibuja.
- **Costo de una lámina con un patrón.** En la planta A, una lámina cortada
  con el patrón 31 cuesta `150000 + 400 × 8 = 153 200` COP. En la planta B,
  `159000 + 2400 × 8 = 178 200`.
- **Capacidad.** La planta A corta como máximo 70 láminas.
- **Clientes.** C00 pide 72 piezas T01 y 4 T05. C01 pide 20 T05, 20 T06,
  15 T10, 24 T12 y 27 T13.
- **Tarifas.** `tarifas[0][1] = 3580` significa que mandar un kilogramo de la
  planta A (sitio 0) al cliente C01 cuesta 3580 COP. La matriz es la única
  fuente de tarifas; las coordenadas solo sirven para dibujar.
- **`tiempo_limite_s` y `hilos`** son informativos.

En la ronda `red` las plantas no traen costos ni capacidad. En su lugar traen
`inventario`: cuántas piezas de cada tipo tienen ya cortadas.

## 5. El formato de la solución, ronda por ronda

### Ronda 1: corte

Solo se declara la producción. Cada registro dice "la planta `sitio` corta
`veces` láminas con el patrón `patron`". Lo que no aparece vale 0.

```json
{
  "meta": {
    "equipo": "equipo01",
    "instancia_id": "E1-S0301-M5N40",
    "version_esquema": "1.0",
    "solver": "equipo00 solve.py --tiempo 25",
    "objetivo_reportado": 40707000
  },
  "produccion": [
    {"sitio": 1, "patron": 0,  "veces": 14},
    {"sitio": 1, "patron": 10, "veces": 1},
    {"sitio": 1, "patron": 23, "veces": 2},
    ...
  ]
}
```

(Es la entrega de prueba `equipo01` sobre la instancia de práctica E1: 23
registros, 276 láminas, objetivo 40 707 000 COP.)

Reglas que el validador comprueba:

- Ninguna planta pasa de su `capacidad_laminas`.
- Para cada tipo de pieza, lo producido **entre todas las plantas** alcanza
  para la demanda **sumada de todos los clientes**. En esta ronda no hay
  envío, así que da igual dónde se corte.
- Sobreproducir está permitido.
- No se repite un mismo par `(sitio, patron)`: junten las láminas en un solo
  registro.

Objetivo: `Σ veces × (costo_lamina + costo_corte × num_cortes)`.

### Ronda 2: red

Las piezas ya están cortadas. Solo se declara qué manda cada planta a cada
cliente: un registro por arco usado, con un vector de 14 cantidades.

```json
{
  "meta": {"equipo": "equipo02", "instancia_id": "E2-S0302-M5N40", "version_esquema": "1.0"},
  "envios": [
    ...
    {"sitio": 0, "cliente": 8, "piezas": [0, 0, 5, 10, 0, 30, 11, 0, 0, 0, 1, 0, 0, 0]},
    {"sitio": 2, "cliente": 8, "piezas": [0, 0, 4, 10, 0, 0, 11, 0, 0, 0, 25, 0, 0, 0]},
    ...
  ]
}
```

El cliente C08 pide `[0, 0, 9, 20, 0, 30, 22, 0, 0, 0, 26, 0, 0, 0]` y lo
recibe de dos plantas: la A (sitio 0) le manda 188,240 kg y la C (sitio 2)
132,474 kg. Las dos sumas dan exactamente la demanda y los dos arcos superan
el mínimo de esa instancia (90 kg). A → C08 cuesta 242 COP/kg y C → C08,
1152 COP/kg.

Reglas que el validador comprueba:

- **Demanda exacta.** Sumando todas las plantas, cada cliente recibe
  exactamente lo que pidió de cada tipo, ni una pieza más ni una menos.
- **Inventario.** Ninguna planta envía más piezas de un tipo de las que
  tiene.
- **Peso mínimo.** Cada arco declarado pesa al menos `W_min`.
- No se repite un par `(sitio, cliente)` y no hay envíos vacíos.

Objetivo: `Σ tarifas[i][j] × peso_del_arco_en_kg`.

### Ronda 3: integrado

Se entregan los dos bloques. Ahora lo que sale de una planta debe haberse
cortado **en esa misma planta**. Ejemplo real
(`prueba_simulador/solucion_valida.json`, sobre `E3-S0303-M5N40`):

```json
{
  "meta": {"equipo": "equipo00", "instancia_id": "E3-S0303-M5N40", "version_esquema": "1.0",
           "solver": "voraz + busqueda local (equipo00)", "objetivo_reportado": 66562279.954},
  "produccion": [
    {"sitio": 0, "patron": 21, "veces": 12},
    {"sitio": 0, "patron": 63, "veces": 17},
    ...
  ],
  "envios": [
    {"sitio": 0, "cliente": 0, "piezas": [0, 72, 0, 0, 0, 4, 0, 0, 0, 0, 0, 0, 0, 0]},
    {"sitio": 0, "cliente": 1, "piezas": [0, 0, 0, 0, 0, 20, 1, 0, 0, 0, 15, 0, 24, 27]},
    {"sitio": 4, "cliente": 1, "piezas": [0, 0, 0, 0, 0, 0, 19, 0, 0, 0, 0, 0, 0, 0]},
    ...
  ]
}
```

Así lo evalúa el validador para estos registros:

1. **Arco A → C00.** Lleva 72 × T01 + 4 × T05 =
   `72 × 1035 + 4 × 1426 = 80 224 g`. Supera el mínimo de 80 000 g por solo
   224 g. Con tarifa 2006 COP/kg cuesta `2006 × 80,224 = 160 929,344` COP.
2. **Cliente C01 recibe de dos plantas.** Pidió 20 piezas T06: recibe 1 de A
   y 19 de E. Las demás piezas vienen todas de A. Los dos arcos superan
   el mínimo: A → C01 pesa 149,480 kg y E → C01 pesa `19 × 5382 = 102 258 g`.
   La demanda queda exacta.
3. **Producción ≥ envío en cada planta.** La planta A usa sus 70 láminas
   (justo su capacidad) y, para cada tipo de pieza, produce al menos lo que
   envía a todos sus clientes juntos.
4. **Costos.** Producción: 285 láminas y 3581 cortes = 49 557 000 COP.
   Envío: 57 arcos, 7774 kg = 17 005 279,954 COP. **Objetivo:
   66 562 279,954.**

`prueba_simulador/solucion_invalida.json` parte de esta solución y manda una
pieza T01 a C00 desde la planta B en vez de A. El arco A → C00 baja a
79,189 kg y el arco nuevo B → C00 pesa 1 kg: los dos quedan bajo el mínimo y
la solución entera es inválida.

## 6. Validar antes de entregar

```
python validador.py prueba_simulador/instancia.json prueba_simulador/solucion_valida.json
```

Salida si todo está bien:

```
VALIDA  (ronda integrado, equipo equipo00)
  objetivo (COP)    : 66,562,279.954
  costo produccion  : 49,557,000
  laminas           : 285  por sitio [70, 78, 52, 18, 67]
  cortes            : 3581
  aprovechamiento   : 79.7%
  costo envio       : 17,005,279.954
  envios (arcos)    : 57  (7773.55 kg)
```

Salida si algo falla. El validador lista **todas** las violaciones (hasta 25),
no solo la primera:

```
INVALIDA
  sitio 0: usa 71 laminas y su capacidad es 70
  envios[0] (0->0): pesa 79.189 kg, menos que el minimo 80 kg
  envios[57] (1->0): pesa 1.035 kg, menos que el minimo 80 kg
```

Con `--json` devuelve también el detalle de cada registro: costo y cortes de
cada producción; peso, tarifa y costo de cada envío; sobrante por planta.

El **simulador** (`simulador.html`, se abre con doble clic) muestra lo mismo
de forma visual. Se cargan la instancia y la solución, y aparecen:

- el mapa con los arcos coloreados por planta (los que no alcanzan el peso
  mínimo, en rojo punteado);
- las láminas usadas frente a la capacidad de cada planta;
- la tabla de sobrantes;
- cada patrón usado, dibujado con sus líneas de corte.

**Reproducir** anima primero el corte y luego el despacho. Si la solución es
inválida, muestra los errores y aun así dibuja lo que pueda, para encontrar
el problema.

## 7. Puntaje y clasificación

```
puntaje_ronda = 100 · (referencia / objetivo)²
puntaje_fase  = puntaje_corte + puntaje_red + puntaje_integrado
```

La referencia es la mejor solución que conoce el organizador. Si en la ronda
integrada la referencia es 65 451 242 y un equipo logra 66 489 195, obtiene
**96,9**. Con 69 476 660 obtiene 88,7. Con un costo menor que la referencia
saca más de 100. Una solución inválida, tardía o con el `instancia_id` de otra
instancia vale 0. Por eso conviene subir pronto una solución válida y luego
mejorarla.

Por el cuadrado, un 1 % de costo cuesta unos 2 puntos. Las tres rondas pesan
igual. No entregar una ronda deja al equipo con 0 en ella y casi seguro
fuera de los 10.

**Clasifican los 10 primeros.** Desempate: más puntaje en la ronda
integrada, luego en la ronda red, luego la hora más temprana de la última
entrega válida.

## 8. Sugerencias de trabajo

- **Entreguen temprano.** `equipo00/solve.py` da una solución válida en
  segundos; súbanla en el primer minuto y luego mejórenla.
- **Arranque en caliente.** Pasen esa solución como solución inicial al
  solver (en Pyomo, `warmstart=True`; en Gurobi, el atributo `Start`). Así,
  desde el principio, tienen algo que el solver solo puede mejorar.
- **Corten por tiempo.** Pongan un tiempo límite y escriban la mejor
  solución encontrada, no solo la óptima. Mejor aún: guárdenla cada vez que
  el solver encuentre una nueva incumbente.
- **Practiquen con el generador.** `python generador.py --semilla 77 --ronda
  integrado --salida mia.json` crea instancias del mismo tamaño que las del
  concurso.

## 9. Errores frecuentes

- **Un arco liviano.** Mandar "las 3 piezas que faltan" desde otra planta
  casi siempre crea un arco bajo `W_min`. El validador lo detecta y la
  solución vale 0.
- **Recalcular el peso con la densidad.** `densidad × área` no da
  exactamente `peso_g`, porque este viene redondeado. Usen `peso_g`.
- **Demanda "al menos".** La demanda es exacta. Mandar una pieza de más
  también invalida la solución.
- **Enviar lo que se cortó en otra planta.** En la ronda integrada, cada
  planta solo envía lo que ella misma produjo.
- **Repetir un par.** Dos registros con el mismo `(sitio, patron)` o el
  mismo `(sitio, cliente)` invalidan la solución. Súmenlos en uno.
- **Valores no enteros.** `veces` y las cantidades de `piezas` deben ser
  enteros. Si el solver devuelve `11.9999999`, redondeen antes de escribir
  el JSON y validen.
- **Cambiar de instancia y no de `instancia_id`.** Al pasar de la instancia
  de práctica a la del concurso hay que actualizarlo.
- **Nombrar el archivo distinto de `meta.equipo`.** Deben coincidir:
  `equipo07.json` con `"equipo": "equipo07"`.
- **Confiar en `objetivo_reportado`.** El validador lo ignora y recalcula.
  Si no coincide, en pantalla se ve la discrepancia.
