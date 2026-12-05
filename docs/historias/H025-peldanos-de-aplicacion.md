# H025 — Peldaños con forma de aplicación y lista de modelos para probarlos después

- **Estado:** En curso
- **Fecha:** 2026-12-01
- **Nace de:** [H024](H024-modelos-de-4b.md) (combinación A al 100 % en los peldaños 1–4) y de la capa 4 de la propuesta de [H022](H022-parches-frente-a-soluciones.md)

## Dictado

> que otros modelos que estne por debajode los 7B podemos probar

> Bien has una lista completa de esos modelos para probarlos luego, primero seguiremos con la combinacion que encontramos que es la mejor para crear mas casos peldaño más complejos para construir aplicaciones completas, una vez tengamos suficientes correremos pruebas con todas las combinaciones de modelos por debajo de 7B pero que no sean los que ya probamos que comprobamos que son los peores

> Para una aplicacion completa debe poder tambien usar una API http como fastapi o flask, y crear una aplicacion sencilla sirviendo HTML, CSS y Javascript a traves de esta API

> Y que tenga sentido la aplicacion

> Con que tenga sentido me refiero a que tenga sentido de tener proposito de resolver problemas de negocio reales

> Entonces en si esta mal el lenguaje de negocio deberia ser mas explicito en ese sentido

## Interpretación

Dos cosas, en este orden:

1. **Lista de modelos para después:** una lista completa de modelos de Ollama por debajo de 7B para cada rol, sin repetir los ya descartados (`qwen2.5:3b` y `gemma3:4b` como planificadores, `qwen3:4b` como modelo de código). Está en [docs/modelos-candidatos.md](../modelos-candidatos.md), con el método de prueba por fases, porque probar todas las parejas es inviable.
2. **Ahora:** con la combinación A (`qwen3:4b` + `qwen2.5-coder:3b`), seguir subiendo la escalera de H021 con peldaños que se parezcan cada vez más a **aplicaciones completas**, no solo a cálculos. Cuando haya suficientes, se usarán como banco de pruebas para comparar modelos.

**Una aplicación con propósito: resolver problemas reales de negocio.** La escalera no mide casos sueltos, sino que construye por partes una aplicación que resuelve los problemas reales de **una tienda pequeña** (por ejemplo, una tienda de muebles con un almacén y un mostrador). Hoy esa tienda lleva el stock en una hoja de cálculo o de memoria, y eso le cuesta dinero. Cada peldaño:

- parte de un **problema de negocio concreto** y dice **a quién le duele** (el dueño, el dependiente, el gestor);
- añade la funcionalidad que lo resuelve sobre la misma aplicación, cuyo contexto amplía el del peldaño anterior;
- mide una sola dimensión técnica nueva, para saber qué rompe la red.

Los peldaños 1–4 de H021 (precio con IVA, total de una línea y total del pedido) ya son su núcleo de cálculo.

| Peldaño | Problema de negocio que resuelve | Funcionalidad | Dimensión técnica nueva |
|---|---|---|---|
| 1–4 | El dependiente calcula a mano el IVA y el total de cada pedido, y se equivoca (hechos). | Precio con IVA, total de línea y total del pedido | Cálculo, funciones que se usan entre sí y varios módulos |
| 5 | El dueño no sabe qué tiene ni cuánto dinero tiene parado en el almacén, ni qué se ha agotado. | Inventario: alta de productos, búsqueda, valor del stock y agotados | Estructuras de datos (listas de diccionarios) y errores de dominio |
| 6 | Si se apaga el ordenador, se pierde el inventario. | El inventario se guarda y se carga de un fichero JSON | Entrada y salida a disco, sin estado global |
| 7 | Se venden productos que ya no hay, y el stock no se actualiza al vender. | Ventas por código de producto: comprueba y descuenta el stock y calcula el total con IVA usando el núcleo 1–4 | Dos entidades relacionadas y reglas que cruzan módulos |
| 8 | El dependiente necesita usar el inventario en el mostrador, sin tocar código. | CLI del inventario: `alta`, `valor` y `agotados` sobre `tienda.json`; los escenarios del contexto se comprueban solos ([ADR 0033](../adr/0033-escenarios-del-usuario-como-aceptacion.md)) | Interfaz `main(argv) -> int`, salida por consola, códigos de salida y escenarios del usuario como tests de aceptación |
| 9 | El dueño no sabe qué se vende más, cuánto ha facturado ni qué debe pedir al proveedor antes de quedarse sin nada. | Ventas desde la CLI e informes: ventas por producto, total facturado con IVA y productos por debajo del stock mínimo, para reponer | Aplicación completa en varios módulos (modelo, almacén, ventas, informes y CLI) |
| 10 | Otros programas (la web o un TPV) necesitan consultar y vender sobre los mismos datos. | API HTTP (FastAPI o Flask) con las mismas operaciones | Framework externo, dependencias del proyecto y rutas JSON |
| 11 | El personal no técnico necesita usarla desde el navegador. | Web de la tienda: la API sirve una página HTML con su CSS y su JavaScript (productos, alta, venta, totales y avisos de reposición) | Ficheros que no son Python y un cliente que consume la API |

**Escenarios de uso como prueba de que tiene sentido.** Cada contexto incluye, en lenguaje de negocio, uno o dos recorridos completos de un usuario, por ejemplo: «doy de alta una mesa de 50 € con 3 unidades, vendo 2, el stock queda en 1, la venta cuesta 121,0 € con IVA y el inventario vale 50,0 €». Esos escenarios:

- se comprueban con la aplicación generada de verdad (desde el peldaño 8, ejecutando la CLI; en el 10 y el 11, con el servidor arrancado);
- son la fuente de verdad del usuario, no del LLM. Es la solución de fondo pendiente de H022/H023: los tests del LLM pueden equivocarse, pero los escenarios del contexto no los reescribe nadie.

**Criterio de éxito de cada peldaño:** el mismo que en H021 (3 repeticiones, 100 % de tests en verde). Desde el peldaño 7 se añade una **prueba de humo de la aplicación**: ejecutarla de verdad (`python -m paquete …`) y comprobar su salida, no solo los tests que escribe el LLM.

**Lo que exigen los peldaños 10 y 11** (añadido al dictado de la API HTTP):

- **Dependencias externas por proyecto:** el proyecto generado tiene su propio entorno virtual y su `requirements.txt` con versiones fijadas, con el mismo criterio que BrainContext ([H023](H023-validadores-estandar.md)). La red debe poder crearlo e instalarlo (una herramienta con efecto `exec`).
- **Ficheros que no son Python:** HTML, CSS y JavaScript. Hoy la red solo planifica funciones Python. Hace falta que el plan incluya recursos estáticos y que haya validación estándar para ellos, igual que ruff para Python (por ejemplo, comprobar que el HTML enlaza los ficheros que existen y que el JavaScript solo llama a rutas que la API define).
- **Tests de la API** con el cliente de pruebas del framework (`TestClient` en FastAPI, `test_client()` en Flask), sin levantar un servidor.
- **Prueba de humo real:** arrancar el servidor, pedir `/` y las rutas JSON, comprobar las respuestas y pararlo.
- **Arquetipo «API web»:** aquí es donde la capa 3 de H022 deja de ser opcional. El motor genera de forma determinista el esqueleto (aplicación, registro de rutas, servir estáticos y punto de entrada), y el LLM solo rellena los manejadores de cada ruta, que llaman al núcleo ya probado, y el contenido de la página.
- **FastAPI o Flask:** se decidirá al llegar al peldaño 10, midiendo cuál escriben mejor los modelos pequeños. Flask tiene menos piezas; FastAPI encaja con las firmas con tipos del plan y valida las entradas sola.

**Suposiciones:**

- La tienda es el hilo conductor porque sus problemas son reales y comunes (control de stock, ventas sin existencias, IVA y reposición), porque reutiliza lo ya superado (IVA y pedidos) y porque sus reglas se verifican bien con escenarios. Más adelante se pueden añadir otros negocios con el mismo patrón (por ejemplo, reservas de un taller o facturación de un autónomo).
- Cada contexto de peldaño empieza por el problema de negocio («qué duele y a quién»), no por las funciones. Así el planificador recibe el contexto como lo daría un usuario real.
- **Los contextos deben ser explícitos y coherentes consigo mismos** (dictado del peldaño 8). El contexto del peldaño 8 decía que el valor del almacén va «redondeado a 2 decimales» y, en el escenario, que se ve `150.0 €`: dos fuentes de verdad dentro del propio contexto. El modelo eligió la lectura natural (`150.00 €`) y el escenario le exigía la otra. Se corrige el contexto, igual que un analista aclararía el requisito con el dueño: el valor se muestra con 2 decimales (`150.00 €`). **Pendiente:** que la red detecte este tipo de contradicción entre el contrato de una función y un escenario y la pregunte, en lugar de atascarse en la corrección.
- Se mantiene el diseño **funcional**: datos como diccionarios y listas, y funciones que reciben y devuelven datos. Las clases y los arquetipos de aplicación (capa 3 de H022) se añadirán cuando un peldaño demuestre que hacen falta.
- La red de planificación pide hoy «funciones pequeñas y puras». La persistencia y la CLI no son puras. Si eso rompe el peldaño 6 o el 7, se cambia la regla de diseño (separar núcleo puro y bordes de entrada y salida), no se añade un parche.
- Los peldaños se crean de uno en uno: el siguiente solo después de superar el anterior, como en H021.

## Historias de usuario

### H025.1 — Lista de modelos candidatos

- [x] [docs/modelos-candidatos.md](../modelos-candidatos.md): modelos por debajo de 7B para cada rol, con las etiquetas de Ollama comprobadas, los ya descartados y el método de prueba.

### H025.2 — Combinación A por defecto

- [x] `domain.json` de `dev_python` usa `qwen3:4b` para `lenguaje` y `qwen2.5-coder:3b` para `codigo` (peldaños 1–4 al 100 %).

### H025.3 — Peldaños con forma de aplicación

Todos los peldaños forman la misma aplicación de tienda; cada contexto amplía el anterior.

- [x] Peldaño 5: inventario (`ejemplos/n5_inventario.md`).

#### Resultado del peldaño 5 (2026-12-01, `qwen3:4b` + `qwen2.5-coder:3b`, 3 repeticiones, `limites.funciones=4`)

| Contexto | Tests en verde | Intentos de plan | Tiempo medio |
|---|---|---|---|
| Escrito por funciones («Añadir un producto…») | **100 %** (12/12 en las 3) | 1 | 96 s |
| Escrito desde el problema de negocio, con escenario de uso | **100 %** (12/12 en las 3) | 1 | 95 s |

- Las estructuras de datos (listas de diccionarios), la inmutabilidad («devuelve un inventario nuevo») y los errores de dominio no han roto la red.
- Con el contexto de negocio, el planificador toma los nombres del vocabulario del dueño (`calcular_dinero_en_almacen`, `obtener_productos_agotados`): entiende igual de bien un contexto escrito como lo contaría un usuario real.
- El escenario de uso todavía no se comprueba de forma automática; los tests siguen siendo los que escribe el LLM por función. Comprobar los escenarios es trabajo de los peldaños siguientes (desde el 8, ejecutando la aplicación).
- [x] Peldaño 6: persistencia del inventario en JSON (`ejemplos/n6_inventario_persistente.md`).

#### Primer intento del peldaño 6 (2026-12-01): no hay plan

Las repeticiones 1 y 2 terminan sin plan válido tras 3 intentos cada una (la 3 se paró). `validar_plan` rechaza `guardar_inventario(...) -> None` porque exige un «devuelve» con unidades, y la función no devuelve nada: escribe un fichero. La causa de fondo es que la red da por hecho que **toda función es pura**: el prompt del plan, el contrato «devuelve» y los tests «sin imports». Solución estructural: [ADR 0030](../adr/0030-nucleo-puro-y-bordes-de-entrada-salida.md) (núcleo puro y bordes de entrada y salida).
#### Cómo se superó el peldaño 6 (2026-12-01)

Cada fallo se reprodujo primero como caso concreto (con el plan y la semilla de las ejecuciones reales) y se buscó la causa de fondo antes de medir. Se descartaron por el camino los intentos que resultaron ser parches (volver a escapar las cadenas, variar la semilla o añadir más reglas al prompt).

| Cambio | Clase de fallo que elimina |
|---|---|
| [ADR 0030](../adr/0030-nucleo-puro-y-bordes-de-entrada-salida.md): funciones de `calculo` y de `entrada_salida` en el plan | La red daba por hecho que toda función es pura (el plan rechazaba `guardar(...) -> None`) |
| Tests en un directorio de trabajo temporal aislado | Un test con una ruta fija podía sobrescribir los datos reales del proyecto |
| Funciones sin tests registradas y contadas en la medición | La métrica daba 100 % con funciones sin probar |
| [ADR 0031](../adr/0031-codigo-fuera-del-json.md): el código viaja como texto, con etiquetas en lenguaje natural | Doble escape del código dentro de JSON, ficheros envueltos en JSON, `datos.fn.X` / `fn.X` copiados de las claves internas |
| El contrato de la función como única fuente de verdad de su test | Tests que exigían requisitos de otras funciones (que `guardar` validara precios) |
| [ADR 0032](../adr/0032-formulas-verificadas-contra-ejemplos.md): las fórmulas del plan se verifican contra sus ejemplos | Plan que se contradice (fórmula frente a ejemplo); había hecho bajar el peldaño 4 al 71,4 % |

#### Resultado de la escalera completa (2026-12-01, `qwen3:4b` + `qwen2.5-coder:3b`, 3 repeticiones por peldaño)

Éxito = % de tests en verde × fracción de funciones con tests.

| Peldaño | Éxito | Tiempo medio |
|---|---|---|
| 1. Una función | **100 %** | 24 s |
| 2. Dos funciones independientes | **100 %** | 37 s |
| 3. Una función usa a otra | **100 %** | 40 s |
| 4. Tres funciones en dos módulos | **100 %** | 58 s |
| 5. Inventario (estructuras de datos) | **100 %** | 110 s |
| 6. Inventario guardado en JSON (entrada y salida) | **100 %** | 127 s |

- [x] Peldaño 7: ventas que descuentan stock y usan el núcleo de IVA (`ejemplos/n7_ventas.md`).

#### Resultado del peldaño 7 (2026-12-01, 3 repeticiones, `limites.funciones=4`)

- **100 % en las 3 repeticiones** (10/10 tests, 4/4 funciones con tests, plan al primer intento, 129–189 s). Tres módulos (`impuestos`, `inventario` y `ventas`); `vender` usa la consulta de `inventario` y el total de línea, que usa el IVA de `impuestos`.
- **Comprobado además con el escenario del usuario**, ejecutado a mano contra el código generado: vender 2 mesas y 1 silla cobra 133,1 € y deja 1 mesa y 3 sillas; no se modifica el inventario recibido; pedir 2 mesas con 1 en stock se rechaza sin cambiar nada; una venta a medias (A1 válido + Z9 inexistente) se rechaza sin cambiar nada. Se cumple todo en las 3 repeticiones.
- **Por qué se comprueba el escenario aparte:** en el peldaño 6, con un 100 % en los tests, `agregar_producto` modificaba el inventario recibido (el contexto pedía uno nuevo) y ningún test del modelo lo detectaba. Los tests del modelo no cubren todo el contrato. A partir del peldaño 8, esta comprobación de escenarios la hará la red de forma automática, con los escenarios del contexto como fuente de verdad.
- **Observación del plan:** en las 3 repeticiones el planificador clasificó `vender` como `entrada_salida` cuando es de cálculo. Esta vez no ha tenido consecuencias (no hay fórmula de una línea posible), pero muestra que el tipo de función también lo decide el modelo y puede equivocarse.
- [ ] Peldaño 8: CLI del inventario y escenarios de uso comprobados por la red (`ejemplos/n8_cli_inventario.md`, [ADR 0033](../adr/0033-escenarios-del-usuario-como-aceptacion.md)). Para no subir de golpe a 5 módulos (el planificador admite 4), la CLI se monta sobre el inventario y el almacén; las ventas pasan al peldaño 9.
- [ ] Peldaño 9: informes; aplicación completa en varios módulos.
- [ ] Peldaño 10: API HTTP (FastAPI o Flask) con su entorno virtual y su `requirements.txt`.
- [ ] Peldaño 11: web de la tienda (HTML, CSS y JavaScript servidos por la API) y escenarios comprobados con el servidor arrancado. Se hará con el catálogo de componentes de [H028](H028-web-con-catalogo-de-componentes.md) ([ADR 0042](../adr/0042-catalogo-de-componentes-web.md)).

### H025.4 — Comparación de modelos sobre la escalera

- [ ] Con los peldaños anteriores, aplicar el método de [docs/modelos-candidatos.md](../modelos-candidatos.md).

## Trazabilidad

- Estado y pendientes: [docs/PENDIENTE.md](../PENDIENTE.md).

- [H021](H021-empezar-por-una-funcion.md) (peldaños 1–4), [H022](H022-parches-frente-a-soluciones.md) (capas 3 y 4), [H024](H024-modelos-de-4b.md).
