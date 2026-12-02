# Inventario de una tienda de muebles

## El problema

Tengo una tienda pequeña de muebles con un almacén. Llevo el stock de memoria y en papel, y eso me cuesta dinero:

- no sé cuánto dinero tengo parado en el almacén;
- a veces un cliente pide un mueble que creía tener y está agotado;
- se me cuelan productos repetidos con el mismo código, o con precios o unidades negativas por errores al apuntar.

Necesito un pequeño sistema en Python, con un solo módulo `inventario`, que me resuelva esto. Más adelante lo ampliaré con ventas, informes y una web, así que quiero que sea sencillo y sin dependencias externas.

## Los datos

Cada **producto** se guarda como un diccionario con estas claves:

- `codigo`: texto, único en el inventario (por ejemplo `"A1"`);
- `nombre`: texto;
- `precio`: precio unitario en euros (número decimal);
- `stock`: unidades disponibles en el almacén (entero).

El **inventario** es una lista de productos.

## Qué necesito poder hacer

### Dar de alta un producto

- Con el inventario y un producto nuevo, obtengo un inventario **nuevo** con el producto añadido al final; el inventario anterior no cambia.
- Si ya hay un producto con ese código, el alta debe fallar con un `ValueError`, para no tener duplicados.
- Si el precio o el stock son negativos, el alta debe fallar con un `ValueError`.
- Ejemplo: dar de alta `{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}` en `[]` da `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}]`.

### Consultar un producto por su código

- Cuando un cliente pregunta por un mueble, busco su código y obtengo el producto, o `None` si no lo tengo.
- Ejemplo: buscar `"A1"` en el inventario anterior da el producto de la mesa; buscar `"Z9"` da `None`.

### Saber cuánto dinero tengo en el almacén

- Es la suma de precio × stock de todos los productos, en euros, redondeada a 2 decimales; si no hay productos, 0.0.
- Ejemplos: `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}, {"codigo": "B2", "nombre": "Silla", "precio": 12.5, "stock": 4}]` da 200.0; `[]` da 0.0.

### Saber qué está agotado

- Obtengo la lista de códigos de los productos con stock 0, en el mismo orden que en el inventario, para no ofrecerlos y pedirlos al proveedor.
- Ejemplo: `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 0}, {"codigo": "B2", "nombre": "Silla", "precio": 12.5, "stock": 4}]` da `["A1"]`.

## Un día normal en la tienda (escenario de uso)

1. Empiezo con el inventario vacío.
2. Doy de alta una mesa (`A1`, 50.0 €, 3 unidades) y una silla (`B2`, 12.5 €, 4 unidades).
3. Tengo 200.0 € en el almacén y no hay nada agotado.
4. Intento dar de alta otra vez el código `A1`: el sistema lo rechaza y el inventario sigue con 2 productos.
5. Doy de alta una lámpara (`C3`, 20.0 €, 0 unidades): el almacén sigue valiendo 200.0 € y lo agotado es `["C3"]`.

## Reglas de negocio

- El código de producto es único en el inventario.
- Ni el precio ni el stock pueden ser negativos.
