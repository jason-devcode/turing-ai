# ADR 0017 — Contrato de retorno explícito en el plan

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Relacionado con:** [H012](../historias/H012-datos-en-codigo-y-contrato-de-retorno.md), [ADR 0010](0010-construccion-guiada-por-tests.md)

## Contexto

En la ejecución de H011, 8 de los 10 fallos restantes se debían a que los tests y la implementación de una misma función entendían de forma distinta qué devuelve. Por ejemplo, `calcular_descuento_linea` devolvía un porcentaje (`0.3`) en un caso y un importe (`30.0`) en el otro. Los dos se escribieron por separado a partir de una descripción vaga («Calcula el descuento de una línea»), y un modelo pequeño rellena la ambigüedad a su manera cada vez.

## Decisión

1. Cada función del plan incluye un campo **`devuelve`**: qué devuelve y en qué unidades o escala. Ejemplos: *"importe del descuento en euros, redondeado a 2 decimales"*, *"porcentaje de descuento entre 0 y 30"*, *"True si la línea es válida"*.
2. `validar_plan` lo comprueba de forma determinista:
   - es obligatorio y tiene al menos 10 caracteres;
   - si la anotación de retorno de la firma es numérica (`int`, `float`, `Decimal`), `devuelve` debe mencionar una unidad o escala reconocible (euros, €, porcentaje, %, fracción, proporción, entre 0 y 1, unidades, cantidad, días, horas, minutos, segundos, número de…). Si no, el error explica qué falta y da un ejemplo.
3. El contrato se propaga: forma parte del docstring del stub (`Devuelve: …`) que ve la implementación, de las entradas de `escribir_test` y del contexto de `reparar`. Tests, implementación y correcciones comparten así la misma referencia.

## Alternativas consideradas

- **Tipos más ricos en la firma (`Euros = float`):** ayuda poco a un modelo pequeño y complica la validación de las firmas.
- **Pedir al LLM que deduzca las unidades de los ejemplos:** es justo lo que falla con descripciones vagas.

## Consecuencias

- El plan es algo más largo; el modelo general (rol `lenguaje`) es el que lo escribe.
- La lista de unidades reconocibles es heurística y orientada a dominios de negocio; se puede ampliar.
