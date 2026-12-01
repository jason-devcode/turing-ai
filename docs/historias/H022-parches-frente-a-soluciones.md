# H022 — Más parches que soluciones: revisar el enfoque

- **Estado:** En curso
- **Fecha:** 2026-12-01
- **Nace de:** el peldaño 4 de [H021](H021-empezar-por-una-funcion.md)

## Dictado

> Siento que estas colocando mas parches que realmente solventando los problemas

## Interpretación

La observación es correcta. Desde H009 se han añadido unas 20 correcciones puntuales, cada una tras ver un fallo concreto en una ejecución:

- **Normalizaciones de la salida del LLM:** tildes en identificadores y en nombres dentro del código, `datos.fn.X`, imports de `datos`, `||`/`&&`, claves sin entidad, firmas con otro nombre, funciones y módulos duplicados, variantes `_negativo`, fórmulas con `->`, decimales en `assertEqual`, `import` de funciones integradas…
- **Heurísticas del ciclo de corrección:** rotación por grupos, avisos de corrección sin efecto, objetivo obligado, reimplementación, progreso con el objetivo, detección de regresiones por tests desaparecidos…

Cada una es razonable por separado, pero en conjunto muestran un problema de fondo: **el LLM genera código Python libre y la red intenta arreglarlo después**. Un espacio de salida tan abierto produce una variedad de errores que no se acaba, y cada modelo y cada peldaño traen errores nuevos.

**Causas de fondo identificadas:**

1. **Salida demasiado abierta.** El modelo de 3B escribe Python libre (imports, nombres, estructura y lógica). Casi todas las normalizaciones existen para recomponer esa libertad.
2. **Dos fuentes de verdad sin árbitro.** Los tests y la implementación los escribe el LLM por separado y pueden contradecirse. Las heurísticas de corrección intentan adivinar cuál de los dos tiene razón.
3. **La semántica se decide tarde.** Lo que hace cada función (qué entra, qué se valida, qué fórmula se aplica) se decide de forma implícita al escribir el código, no en un sitio verificable.

**Propuesta de cambio estructural** (pendiente de decisión del usuario):

El LLM no escribe Python: escribe una **especificación ejecutable** de cada función, y el motor genera el código, los imports y los tests de forma determinista.

- **Especificación por función:** parámetros con tipo; validaciones (`condición → excepción`); resultado como expresión del lenguaje seguro de BrainContext, que puede llamar a otras funciones del sistema; y ejemplos.
- **El motor:**
  - comprueba que la especificación es coherente (nombres, tipos y dependencias sin ciclos);
  - **comprueba los ejemplos contra la propia fórmula** (si no cuadran, el error vuelve al planificador, que es el único sitio donde se decide la semántica);
  - genera el módulo Python, los imports y los tests.
- **El LLM solo interviene donde hace falta lenguaje:** traducir el contexto de negocio a la especificación. El modelo de código solo entra, como excepción, para funciones que no se pueden expresar así.

Con este enfoque desaparecen, por construcción y no por parche, la mayoría de los fallos vistos: sintaxis, imports, nombres, `datos.`, ciclos de import y contradicciones entre test e implementación. Lo que queda es un único tipo de error, el semántico, en un único sitio, el plan, y se puede verificar.

### Aclaración posterior

> el tema es saber si esto servira para crear aplicaciones python completas porque no e solo comprobar unos numeritos y ya esta

**Respuesta:** la especificación ejecutable por sí sola **no basta** para aplicaciones completas. Cubre el núcleo de cálculo y de reglas, pero no el estado, las estructuras de datos, el control de flujo complejo, la entrada y salida (ficheros, bases de datos, HTTP, CLI), las librerías externas ni la arquitectura. Ampliarla para cubrir todo eso sería reinventar Python.

Al revisar los parches aparece otro patrón: muchos reimplementaban a mano lo que hacen las **herramientas estándar** de Python. Imports no usados o inexistentes y nombres sin definir los detecta un analizador estático (pyflakes/ruff); los ciclos de import, la comprobación de importación de cada módulo; las firmas y los tipos, un comprobador de tipos (mypy/pyright); y los tests que desaparecen, un runner que cuente los tests definidos.

**Propuesta revisada, por capas:**

1. **Núcleo de dominio:** especificación ejecutable verificada (cálculos, reglas y validaciones).
2. **Resto de la aplicación:** el LLM escribe código, pero validado con herramientas estándar (análisis estático, importación y tipos), cuyos errores precisos y genéricos se devuelven al LLM en lugar de usar normalizadores a medida.
3. **Arquetipos de aplicación** (librería, CLI, API, con persistencia): el motor genera de forma determinista el esqueleto, la estructura y las interfaces, y el LLM rellena piezas pequeñas.
4. **Peldaños con forma de aplicación** (por ejemplo, una CLI de tareas con persistencia en JSON), para medir con aplicaciones reales y no con cálculos sueltos.

## Historias de usuario

- Pendientes de definir según la decisión del usuario.

## Trazabilidad

- [H021](H021-empezar-por-una-funcion.md) (peldaños 1–4), [ADR 0014](../adr/0014-normalizacion-determinista-antes-que-reintento.md), [ADR 0028](../adr/0028-formula-en-el-plan.md).
