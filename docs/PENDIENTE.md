# Pendiente

Estado del trabajo y lo que queda por hacer, para retomarlo. Última actualización: 2026-12-01.

## Dónde estamos

- **Modelos:** `qwen3:4b` (lenguaje) + `qwen2.5-coder:3b` (código), por defecto ([H024](historias/H024-modelos-de-4b.md)).
- **Escalera de la tienda** ([H025](historias/H025-peldanos-de-aplicacion.md)), 3 repeticiones por peldaño:

| Peldaño | Estado |
|---|---|
| 1–4. Cálculo (IVA, línea, pedido, dos módulos) | 100 % |
| 5. Inventario (estructuras de datos) | 100 % |
| 6. Inventario en JSON (entrada y salida) | 100 % |
| 7. Ventas que descuentan stock con IVA | 100 %, y el escenario del usuario comprobado a mano |
| **8. CLI del inventario (en curso)** | 78,9–89,5 %, con el escenario del usuario **sin cumplir** en la última medición completa (antes de los últimos cambios) |
| 9–11. Ventas e informes en la CLI, API HTTP, web | Sin empezar |

> **2026-12-04, escalera completa 1–8:** 24 de 24 ejecuciones al 100 %; el peldaño 8 cumple el escenario en 3 de 3 ([medición](mediciones/2026-12-04-escalera-1-8.md)). Las filas de arriba son anteriores a esta medición.
>
> **Calidad pendiente (sin tocar por ahora, decisión del usuario):** en el peldaño 5 el implementador copia sus métodos de test dentro de la función (código muerto que no se detecta).

## Peldaño 8: en qué punto está

Lo que ya funciona:

- **El arquetipo CLI** ([ADR 0034](adr/0034-arquetipo-cli.md)) fija `cli.main(argv: list[str]) -> int` y el significado de `argv`.
- **El escenario del dependiente se traduce bien**, al primer intento y con las 3 semillas, en 7 pasos `{orden, salida, codigo_salida}` anclados al contexto ([ADR 0033](adr/0033-escenarios-del-usuario-como-aceptacion.md)).
- **Los tests de `main` salen solo de los escenarios**, y sus fallos dicen qué orden se ejecutó, qué se esperaba y qué escribió el programa.
- **En el último caso concreto** (implementar y corregir `main` con el plan real de la repetición 1), el escenario ya pasa `valor`, las dos altas y `agotados`. Falla en el paso 6: el alta repetida escribe `Error: el código del producto ya existe` en vez de `Error: no se pudo dar de alta A1`.

Siguiente paso:

1. Terminar el caso concreto de las repeticiones 2 y 3 (`workspace/scripts_caso/main_completo_caso.py`).
2. Medir el peldaño 8 completo con los últimos cambios.
3. **Volver a medir los peldaños 1–7.** Todavía no se ha hecho desde los ADR 0033 y 0034, que cambian el plan (arquetipo, tipo de función según el efecto, unidades solo en el cálculo), los imports de las funciones del plan y los tests que recibe quien implementa.

## Problemas abiertos (sin solución aplicada)

1. **Tests del modelo que contradicen el contrato de su propia función.** Por ejemplo, un test de `cargar_inventario` espera `FileNotFoundError` cuando el contrato dice que, si el fichero no existe, devuelve `[]`. El ciclo de corrección pierde vueltas alternando entre corregir el test y corregir la implementación. Es otra vez el problema de las dos fuentes de verdad: hace falta un árbitro basado en el contrato o en los ejemplos del plan, no otra heurística de rotación.
2. **El detalle «difieren en» de los fallos de salida** solo es útil cuando los dos textos se parecen; si son muy distintos, sale una lista de fragmentos sin sentido. Mostrarlo solo por encima de una similitud mínima.
3. **Contradicciones dentro del contexto del usuario.** Por ejemplo, «redondeado a 2 decimales» frente a `150.0 €` en el escenario. Se corrigió el contexto, pero la red debería detectar la contradicción entre el contrato de una función y un escenario y preguntarla, en lugar de atascarse.
4. **Indicar a la corrección la línea que produce una salida** (propuesta no aplicada). Cuando falla un test de salida, localizar en la implementación la línea que escribe un texto parecido al esperado y dársela al modelo, igual que ya se hace con la línea de las excepciones.
5. **Contratos desde el código (docstrings)** (propuesta evaluada, no aplicada):
   - leer firma y docstring con `ast` como fuente de los contratos, en lugar de los datos del plan;
   - que las herramientas conserven el docstring del stub aunque el modelo lo reescriba;
   - cuando haya muchas funciones, consulta en dos pasos (elegir con `enum_from` y recibir el contrato completo).
6. **Escenarios a nivel de funciones** (aplicaciones que no son CLI, como el peldaño 7). Se intentó traducirlos a llamadas a cualquier función y, con modelos de 4B, no fue fiable; quedaron aplazados ([ADR 0033](adr/0033-escenarios-del-usuario-como-aceptacion.md)).
7. **Restos en el código generado** (revisión del peldaño 6):
   - `from typing import *` fuera del bloque editado (ruff solo rechaza los errores del bloque);
   - imports sin usar en los tests;
   - tests duplicados o que no cubren todos los ejemplos.
8. **Rendimiento.** El peldaño 8 tarda de 4 a 5 minutos por repetición. Conviene medir cuánto tiempo se va en cargar y descargar los dos modelos en la GPU de 6 GB.

## Siguientes peldaños y trabajo planificado

- **Peldaño 9:** ventas desde la CLI e informes (ventas por producto, total facturado y reposición), con la aplicación completa en varios módulos.
- **Peldaños 10–11:** API HTTP (FastAPI o Flask) y web con HTML, CSS y JavaScript servidos por la API. Necesitan:
  - un arquetipo «API web», con el mismo patrón que el de la CLI;
  - un entorno virtual y un `requirements.txt` por proyecto;
  - validación de ficheros que no son Python;
  - para la web, un catálogo de componentes Material 3 con Tailwind, con fichas y reglas de UX comprobadas ([H028](historias/H028-web-con-catalogo-de-componentes.md), [ADR 0042](adr/0042-catalogo-de-componentes-web.md), propuesto).
- **Comparación de modelos** por debajo de 7B sobre la escalera ([docs/modelos-candidatos.md](modelos-candidatos.md), H025.4).
- **[H022](historias/H022-parches-frente-a-soluciones.md) sigue abierta:** propuesta por capas (núcleo verificado, validación estándar, arquetipos y peldaños con forma de aplicación).

## Cómo retomar

```bash
env/bin/python -m unittest                 # 188 tests
env/bin/python -m braincontext domains/dev_python --validate
```

Medir un peldaño (en la Terminal, con el log en directo):

```bash
env/bin/python -u scripts/medir_estrategias.py --context domains/dev_python/ejemplos/n8_cli_inventario.md --comparar-revision --revision no --repeticiones 3 --set limites.funciones=6 --out workspace/m8 --trace 2>&1 | tee workspace/m8.log
```
