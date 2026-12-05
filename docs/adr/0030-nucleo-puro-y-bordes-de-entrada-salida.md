# ADR 0030 — Núcleo puro y bordes de entrada y salida en el plan

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H025](../historias/H025-peldanos-de-aplicacion.md) (peldaño 6), [ADR 0017](0017-contrato-de-retorno-en-el-plan.md) («devuelve»), [ADR 0014](0014-normalizacion-determinista-antes-que-reintento.md) (tests sin imports), [ADR 0029](0029-validacion-con-herramientas-estandar.md)

## Contexto

El peldaño 6 (guardar y cargar el inventario en JSON) no llega a tener plan: falla en las 3 vueltas de planificación de cada repetición. El planificador propone bien `guardar_inventario(ruta, inventario) -> None`, pero `validar_plan` lo rechaza porque exige un «devuelve» con unidades. Es lógico: la función no devuelve nada, lo que hace es **escribir un fichero**.

No es un fallo aislado, sino una suposición de diseño que venía de los peldaños de cálculo y que una aplicación rompe. Hay tres sitios donde la red da por hecho que **toda función es pura**, es decir, que calcula y devuelve:

1. `planificar` pide «funciones pequeñas, puras y fáciles de probar».
2. `validar_plan` exige que cada función tenga un «devuelve» con su unidad.
3. `escribir_test` e `insertar_test` exigen tests «sin imports» y los quitan. Los tests de una función que lee o escribe ficheros necesitan `tempfile`, `os` o `json`, así que no se podrían escribir.

Arreglar solo el punto 2 (por ejemplo, aceptar «None») sería otro parche: el siguiente fallo saldría en el punto 3, y luego en la CLI (peldaño 8, salida por consola) y en la API (peldaño 10).

## Decisión

El plan distingue dos tipos de función, siguiendo el patrón habitual de «núcleo funcional, capa imperativa»:

1. **`calculo`** (núcleo puro): recibe datos y devuelve un resultado, sin tocar el exterior. Es lo que hay hoy: «devuelve» con unidades, fórmula y ejemplos `llamada -> resultado`.
2. **`entrada_salida`** (borde): lee o escribe en el exterior (ficheros, consola, red y, más adelante, HTTP). En lugar de exigir un «devuelve» numérico, exige **`efecto`**: qué lee o escribe y dónde. «devuelve» puede ser «nada». Sus ejemplos describen el efecto observable, como «guardar X y cargarlo da X».

Consecuencias en la red:

- **`planificar`:** pide separar el núcleo puro de los bordes. Los bordes deben ser finos y delegar los cálculos en el núcleo.
- **`validar_plan`:** valida cada tipo con su contrato. Para `calculo`, sigue exigiendo «devuelve» con unidades; para `entrada_salida`, exige `efecto` y permite que no devuelva nada. La exigencia de unidades (ADR 0017) es solo del núcleo: el `int` de una CLI es un código de salida, no una magnitud.
- **Tests con imports de la biblioteca estándar:** se retira la regla «sin imports» de ADR 0014. Desde ADR 0029, ruff y la comprobación de importación ya validan los imports de forma estándar (F401, F821 e imports imposibles). Los imports que escriba el LLM se mueven a la cabecera del fichero de tests con `ensure_imports`, en vez de quitarlos. Los imports de funciones del plan siguen como hasta ahora.
- **Tests de bordes:** el prompt de `escribir_test` indica que se usen ficheros y directorios temporales (`tempfile`) y no rutas fijas.

## Alternativas consideradas

- **Aceptar «None» en «devuelve»:** arregla el peldaño 6 a medias (después fallarían los tests sin imports) y no le da al planificador el concepto de efecto. Es un parche.
- **Clases y objetos con estado:** no hace falta todavía. El diseño funcional, con bordes finos, encaja con la persistencia, la CLI y la API, y es más fácil para modelos pequeños.

## Consecuencias

- La red podrá planificar los peldaños 6 a 11, que se basan todos en entrada y salida.
- Los peldaños 1 a 5 no deberían cambiar, porque solo tienen funciones de cálculo. Se comprueba volviendo a medirlos.
- Desaparece otra normalización a medida (quitar los imports de los tests); su trabajo lo hace la validación estándar.

## Ampliación (2026-12-04): el motor comprueba que los bordes no se duplican

En el peldaño 8 (r2), `orden_valor` abría `tienda.json` por su cuenta en lugar de llamar a `cargar_inventario`, aunque la especificación dice «usando las funciones de `almacen`»; las correcciones acabaron imprimiendo literalmente el texto del error para que coincidiera con la salida. Una instrucción más no lo arregla: la regla ya estaba en lo que recibe el modelo.

Por eso la regla de diseño pasa a ser una comprobación del motor: si el plan tiene funciones de `entrada_salida` cuyo efecto es leer o escribir ficheros, ninguna función de otro módulo puede llamar a `open()`; se rechaza con el error «usa cargar_inventario(...), guardar_inventario(...) en lugar de open()».
