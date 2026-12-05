# ADR 0041 — El motor decide por el contenido, no por las etiquetas, y extrae lo que corresponde

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Relacionado con:** [ADR 0031](0031-codigo-fuera-del-json.md), [ADR 0035](0035-correcciones-como-ediciones.md), [ADR 0029](0029-validacion-con-herramientas-estandar.md), [H026](../historias/H026-diagnostico-peldano-8.md)

## Contexto

En la repetición 3 del peldaño 8, una corrección correcta se rechazó: el modelo no escribió la línea `objetivo:` y devolvió la función completa; como el motor había fijado el objetivo en «implementación» y la etiqueta no coincidía, la regla del [ADR 0035](0035-correcciones-como-ediciones.md) rechazó un bloque que era justo la implementación.

Revisando todos los rechazos de las trazas guardadas (peldaños 6 y 8), el caso de la etiqueta es una parte de una clase mayor: **el motor rechaza bloques enteros por lo que les sobra o por cómo están etiquetados, aunque contengan lo que hacía falta**.

| Veces | Célula | Qué devolvió el modelo además de lo pedido |
|---|---|---|
| 13 | implementar | un módulo entero: la función, sus propios tests (`class Test…`) y `if __name__ == "__main__"` |
| 21 | implementar / reimplementar | otras funciones: auxiliares nuevas o copias de funciones que ya existen en el plan |
| 12 | reparar / escribir_test | la clase de test completa, cuando se pedía un método |
| 7 | reparar | «no se localizó la implementación», al tomar la etiqueta en lugar del contenido |
| 1 | peldaño 8, r2 | `valor_almacén(...)` con tilde, cuando el plan normalizó el nombre a `valor_almacen` |

## Decisión

**Principio:** las etiquetas que escribe el modelo son orientativas; el motor decide por el contenido y extrae del bloque lo que corresponde a su objetivo, descartando lo demás de forma explícita y registrada. Solo se rechaza lo que no se puede interpretar.

1. **Objetivo de una corrección, por el contenido:**
   - un bloque que define la función que se corrige es de la implementación; uno que define el método de test, del test;
   - las ediciones se aplican al bloque donde aparece su texto `BUSCAR`;
   - si el motor fijó el objetivo, el contenido tiene que ser de ese bloque (si no, el error dice cuál toca);
   - la etiqueta solo desempata cuando el contenido no lo deja claro.
2. **Lo que sobra en un bloque de implementación:**
   - las clases de test y el `if __name__ == "__main__"` se descartan (los tests ya están en su fichero);
   - las copias de funciones del plan se descartan (el motor las importa de su módulo);
   - las funciones auxiliares nuevas pasan a estar definidas dentro de la función, para no tocar el resto del módulo;
   - cada descarte queda en las normalizaciones del resultado.
3. **Metadatos del modo texto** ([ADR 0031](0031-codigo-fuera-del-json.md)): las líneas `campo: valor` se reconocen sin distinguir mayúsculas ni tildes, y los valores de un `enum` se comparan normalizados (`Implementación` → `implementacion`).
4. **Nombres del plan con tildes:** el motor normaliza los identificadores del plan a ASCII ([ADR 0014](0014-normalizacion-determinista-antes-que-reintento.md)); por coherencia, traduce en el código las referencias que solo difieren en las tildes (`valor_almacén` → `valor_almacen`). Revisa el [ADR 0029](0029-validacion-con-herramientas-estandar.md), que dejaba este caso a ruff (F821): ahora que cada función recibe el texto del usuario ([ADR 0040](0040-seccion-del-contexto-por-funcion.md)), el modelo reproduce las tildes en cada intento y el error de ruff no lo corrige.

## Consecuencias

- Una buena respuesta no se pierde por un formato o una etiqueta imperfectos.
- Los descartes quedan registrados, así que se puede ver qué añadía el modelo.
- Sigue habiendo rechazos con motivo concreto para lo que no se puede interpretar.
