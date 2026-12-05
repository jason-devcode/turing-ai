# ADR 0038 — Varios candidatos elegidos por los tests, y exploración en los reintentos

- **Estado:** Aceptado
- **Fecha:** 2026-12-04
- **Relacionado con:** [ADR 0005](0005-llm-con-salida-por-esquema-y-cache.md) (temperatura 0, caché), [H026](../historias/H026-diagnostico-peldano-8.md)

## Contexto

Con `temperature=0`, un reintento con casi la misma entrada devuelve la misma respuesta: lo hemos visto en el plan (la misma fórmula 3 veces), en los tests (el mismo código que no compila 3 veces) y en la corrección. La semilla no cambia nada a temperatura 0. Los reintentos no exploran: repiten.

## Decisión

1. **Exploración en los reintentos (motor).** Una célula `llm` puede declarar `"explorar": <temperatura>`. La primera vez que se dispara en una ejecución usa temperatura 0; cada vez que se vuelve a disparar (un reintento de un bucle o una nueva vuelta de corrección) usa esa temperatura y otra semilla (la base más el número de disparo). La ejecución sigue siendo reproducible (mismas semillas) y la caché distingue cada variante.
2. **Varios candidatos (motor).** Una célula `llm` puede declarar `"candidatos": n`: el motor pide n respuestas (la primera a temperatura 0, las demás con la temperatura de exploración y semillas distintas) y las deja en `<célula>.candidatos`.
3. **Los tests eligen (dominio).** En la implementación y en la corrección, una herramienta aplica cada candidato válido, ejecuta los tests y se queda con el que más tests pasa (sin regresiones); deshace los demás. Así la elección es objetiva.

## Consecuencias

- Más llamadas por paso (n candidatos), a cambio de no quedarse atascado en la respuesta más probable del modelo.
- Es la técnica de «muestrear y filtrar por tests», la que más rinde con modelos pequeños.
