# Inventario de productos

Necesito un pequeño sistema en Python para llevar el inventario de una tienda, con un solo módulo `inventario`.

Un **producto** es un diccionario con estas claves:

- `codigo`: texto, único en el inventario (por ejemplo `"A1"`);
- `nombre`: texto;
- `precio`: precio unitario en euros (número decimal);
- `stock`: unidades disponibles (entero).

El **inventario** es una lista de productos.

## Módulo `inventario`

### Añadir un producto

- Recibe el inventario y un producto nuevo, y devuelve un inventario **nuevo** con el producto añadido al final. El inventario recibido no se modifica.
- Si ya hay un producto con el mismo código, debe lanzar un `ValueError`.
- Si el precio o el stock son negativos, debe lanzar un `ValueError`.
- Ejemplo: añadir `{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}` a `[]` da `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}]`.

### Buscar un producto

- Recibe el inventario y un código, y devuelve el producto con ese código, o `None` si no existe.
- Ejemplo: buscar `"A1"` en el inventario del ejemplo anterior da el producto de la mesa; buscar `"Z9"` da `None`.

### Valor del inventario

- Recibe el inventario y devuelve la suma de precio × stock de todos los productos, en euros, redondeada a 2 decimales.
- Si el inventario está vacío, devuelve 0.0.
- Ejemplos: `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}, {"codigo": "B2", "nombre": "Silla", "precio": 12.5, "stock": 4}]` da 200.0; `[]` da 0.0.

### Productos agotados

- Recibe el inventario y devuelve la lista de códigos de los productos con stock 0, en el mismo orden que en el inventario.
- Ejemplo: `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 0}, {"codigo": "B2", "nombre": "Silla", "precio": 12.5, "stock": 4}]` da `["A1"]`.

## Reglas de negocio

- El código de producto es único en el inventario.
- Ni el precio ni el stock pueden ser negativos.
