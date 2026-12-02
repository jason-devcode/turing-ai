# Ventas en una tienda de muebles

## El problema

Tengo una tienda pequeña de muebles. Ya llevo el inventario con un pequeño sistema en Python, pero las ventas las apunto a mano y eso me causa dos problemas:

- **vendo muebles que ya no tengo**: el dependiente cobra una venta y después resulta que no hay stock;
- **el stock no se actualiza al vender**: tengo que acordarme de restar las unidades, y a veces se me olvida.

Además, el dependiente calcula el IVA a mano en el mostrador y se equivoca.

Necesito que vender compruebe que hay stock, descuente las unidades vendidas y calcule el total con IVA, todo de una vez. Si algo de la venta no es posible, la venta entera se rechaza y el inventario no cambia: no quiero ventas a medias. Solo biblioteca estándar de Python.

El sistema tiene tres módulos:

- `impuestos`: el cálculo del IVA;
- `inventario`: la consulta de productos;
- `ventas`: el cálculo de cada línea y la venta.

## Los datos

Cada **producto** es un diccionario con estas claves:

- `codigo`: texto, único en el inventario (por ejemplo `"A1"`);
- `nombre`: texto;
- `precio`: precio unitario sin IVA, en euros (número decimal);
- `stock`: unidades disponibles en el almacén (entero).

El **inventario** es una lista de productos. Una **línea de venta** es una tupla `(codigo, cantidad)`.

## Módulo `impuestos`

### Precio con IVA

- El IVA es del 21 %. Recibe un precio sin IVA en euros y devuelve el precio con IVA en euros, redondeado a 2 decimales.
- Si el precio es negativo, debe lanzar un `ValueError`.
- Ejemplos: 100 euros da 121.0; 10 euros da 12.1.

## Módulo `inventario`

### Consultar un producto por su código

- Recibe el inventario y un código, y devuelve el producto con ese código, o `None` si no existe.
- Ejemplo: buscar `"A1"` en `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}]` da ese producto; buscar `"Z9"` da `None`.

## Módulo `ventas`

### Total de una línea

- Recibe el precio unitario sin IVA (euros) y la cantidad (entero), y devuelve el precio con IVA de (precio unitario × cantidad), usando la función de precio con IVA del módulo `impuestos`.
- Si la cantidad es menor que 1, debe lanzar un `ValueError`.
- Ejemplos: precio 50 y cantidad 2 da 121.0; precio 10 y cantidad 1 da 12.1.

### Vender

- Recibe el inventario y una lista de líneas de venta `(codigo, cantidad)`.
- Para cada línea busca el producto con la función de consulta del módulo `inventario`. Si un código no existe, o si no hay stock suficiente para la cantidad pedida, debe lanzar un `ValueError` y **no cambiar nada**.
- Si todo es posible, devuelve un diccionario con dos claves:
  - `inventario`: un inventario **nuevo** con el stock de cada producto vendido reducido en la cantidad vendida (el inventario recibido no se modifica);
  - `total`: la suma de los totales de cada línea (usando la función de total de una línea con el precio del producto), redondeada a 2 decimales.
- Ejemplo: con el inventario `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}, {"codigo": "B2", "nombre": "Silla", "precio": 10.0, "stock": 4}]`, vender `[("A1", 2), ("B2", 1)]` da `{"inventario": [{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 1}, {"codigo": "B2", "nombre": "Silla", "precio": 10.0, "stock": 3}], "total": 133.1}`.
- Ejemplo: con ese mismo inventario, vender `[("A1", 5)]` lanza `ValueError`, porque solo hay 3 mesas.

## Un día normal en la tienda (escenario de uso)

1. Tengo 3 mesas (`A1`, 50.0 €) y 4 sillas (`B2`, 10.0 €).
2. Un cliente compra 2 mesas y 1 silla: cobro 133.1 € con IVA, y me quedan 1 mesa y 3 sillas.
3. Otro cliente pide 2 mesas: el sistema rechaza la venta porque solo queda 1, y el stock sigue igual (1 mesa y 3 sillas).

## Reglas de negocio

- Nunca se vende más de lo que hay en stock.
- Una venta se hace entera o no se hace: si una línea no es posible, no cambia nada.
- Ningún precio puede ser negativo y la cantidad de una línea es como mínimo 1.
