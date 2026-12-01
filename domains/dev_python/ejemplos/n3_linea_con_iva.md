# Total de una línea con IVA

Necesito dos funciones en Python para una tienda. El IVA es del 21 %.

## Precio con IVA

- Recibe el precio sin IVA, en euros, y devuelve el precio con IVA en euros, redondeado a 2 decimales.
- Si el precio es negativo, debe lanzar un `ValueError`.
- Ejemplos: 100 euros da 121.0; 10.50 euros da 12.71.

## Total de una línea

- Recibe el precio unitario sin IVA (euros) y la cantidad de unidades (entero).
- Devuelve el total de la línea con IVA en euros: el precio con IVA de (precio unitario × cantidad), usando la función de precio con IVA.
- Si la cantidad es menor que 1, debe lanzar un `ValueError`.
- Ejemplos: precio 10 y cantidad 3 da 36.3; precio 2.50 y cantidad 4 da 12.1.

## Reglas de negocio

- Ningún precio puede ser negativo.
- La cantidad de una línea es como mínimo 1.
