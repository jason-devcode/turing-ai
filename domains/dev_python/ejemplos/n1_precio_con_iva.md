# Precio con IVA

Necesito una función en Python que calcule el precio final de un producto con IVA.

- Recibe el precio sin IVA, en euros.
- El IVA es del 21 %.
- El resultado es el precio con IVA en euros, redondeado a 2 decimales.
- Si el precio es negativo, debe lanzar un `ValueError`.

Ejemplos: un precio de 100 euros da 121.0; un precio de 10.50 euros da 12.71; un precio de 0 da 0.0.

## Reglas de negocio

- El precio sin IVA nunca puede ser negativo.
