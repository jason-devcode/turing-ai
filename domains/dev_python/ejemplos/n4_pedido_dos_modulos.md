# Total de un pedido con IVA, en dos módulos

Necesito un pequeño sistema en Python con dos módulos. El IVA es del 21 %.

## Módulo `impuestos`

### Precio con IVA

- Recibe el precio sin IVA, en euros, y devuelve el precio con IVA en euros, redondeado a 2 decimales.
- Si el precio es negativo, debe lanzar un `ValueError`.
- Ejemplos: 100 euros da 121.0; 10.50 euros da 12.71.

## Módulo `pedidos`

### Total de una línea

- Recibe el precio unitario sin IVA (euros) y la cantidad de unidades (entero).
- Devuelve el precio con IVA de (precio unitario × cantidad), usando la función de precio con IVA del módulo `impuestos`.
- Si la cantidad es menor que 1, debe lanzar un `ValueError`.
- Ejemplos: precio 10 y cantidad 3 da 36.3; precio 2.50 y cantidad 4 da 12.1.

### Total del pedido

- Recibe una lista de líneas; cada línea es una tupla (precio unitario sin IVA, cantidad).
- Devuelve la suma de los totales de cada línea (usando la función de total de una línea), redondeada a 2 decimales.
- Si la lista está vacía, devuelve 0.0.
- Ejemplos: [(10, 3), (2.50, 4)] da 48.4; [] da 0.0.

## Reglas de negocio

- Ningún precio puede ser negativo.
- La cantidad de una línea es como mínimo 1.
