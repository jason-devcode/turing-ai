# ADR 0010 — Construcción guiada por tests

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [PRD 0002](../prd/0002-constructor-de-sistemas-con-llms-pequenos.md), [H004](../historias/H004-red-que-escribe-codigo-python.md), [H005](../historias/H005-contexto-retroalimentado-y-bloques-anclados.md)

## Contexto

Un LLM pequeño necesita un criterio objetivo para saber si ha terminado, y una forma de saber qué modificar. Además, cada corrección puede romper algo que funcionaba.

## Decisión

El dominio `dev_python` construye siguiendo estas fases, cada una con su célula o sub-red:

1. **Plan** (LLM, en `loop` hasta que el plan sea válido): paquete, módulos pequeños, funciones con firma, descripción y ejemplos, y reglas de negocio. Una herramienta valida el plan de forma determinista (identificadores, firmas que compilan, nombres únicos) y devuelve los errores como entrada para el siguiente intento.
2. **Estructura** (determinista): carpetas, `__init__.py`, módulos con **stubs** de cada función (firma, docstring y `raise NotImplementedError`) y ficheros de test con una clase `unittest.TestCase` vacía por módulo. Los stubs son los **anclajes** que se rellenarán después.
3. **Tests primero** (LLM, `foreach` función → `loop` hasta que el test compile): el LLM escribe un método de test a partir de la firma, la descripción, los ejemplos y las reglas de negocio, y se inserta en la clase de test del módulo.
4. **Implementación** (LLM, `foreach` función → `loop` hasta que el bloque compile): el LLM recibe el stub, sus tests (buscados por nombre en el fichero de tests) y el índice del módulo, y devuelve la función completa y los imports que necesita. Se sustituye el stub con `replace_block` y el hash esperado.
5. **Corrección** (`loop` hasta que pasen los tests, con `max_iter` y detección de atasco por la firma de los fallos):
   - Se ejecutan los tests (estado **antes** de modificar).
   - Si la vuelta anterior hizo un cambio y ahora hay tests que **pasaban y fallan** (regresión), se revierte ese cambio con su `previous_content`.
   - Se toma el primer fallo. El motor localiza el bloque de implementación desde la traza y el bloque del test por su nombre.
   - El LLM decide si corrige la **implementación** o el **test** (salida enumerada) y devuelve el bloque corregido. Se aplica con el hash esperado.
6. **Red de negocio** (ver [ADR 0011](0011-generacion-de-redes-de-celulas.md)).
7. **Informe**: tests que pasan, fallos restantes, si hubo atasco y dónde está la red generada.

## Alternativas consideradas

- **Implementar primero y escribir tests después:** el LLM tiende a escribir tests que confirman su propia implementación, aunque sea incorrecta.
- **Que el LLM elija qué fichero tocar:** con la traza, el motor lo sabe de forma determinista.
- **Corregir todos los fallos a la vez:** demasiado contexto para un modelo pequeño; se corrige uno por vuelta.

## Consecuencias

- Los ficheros son granulares por diseño: módulos pequeños y una función por bloque.
- Un test mal escrito puede bloquear el avance; por eso el LLM puede elegir corregir el test, y la detección de atasco garantiza que termina.
- El número de llamadas al LLM crece con el número de funciones (aproximadamente dos por función, más las correcciones).
