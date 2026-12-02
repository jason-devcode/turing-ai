# Inventario de una tienda de muebles, guardado en disco

## El problema

Tengo una tienda pequeña de muebles con un almacén. Ya llevo el inventario con un pequeño sistema en Python (dar de alta, consultar, valor del almacén y agotados), pero vive solo en memoria: **si se apaga el ordenador, pierdo todo el inventario** y tengo que volver a apuntarlo a mano.

Necesito que el inventario se guarde en un fichero y que pueda recuperarlo al día siguiente. Quiero un fichero JSON legible, para poder abrirlo y revisarlo si hace falta. Solo biblioteca estándar de Python.

El sistema tiene dos módulos:

- `inventario`: las operaciones sobre el inventario en memoria;
- `almacen`: guardar y cargar el inventario en un fichero.

## Los datos

Cada **producto** es un diccionario con estas claves:

- `codigo`: texto, único en el inventario (por ejemplo `"A1"`);
- `nombre`: texto;
- `precio`: precio unitario en euros (número decimal);
- `stock`: unidades disponibles en el almacén (entero).

El **inventario** es una lista de productos.

## Módulo `inventario`

### Dar de alta un producto

- Con el inventario y un producto nuevo, obtengo un inventario **nuevo** con el producto añadido al final; el inventario anterior no cambia.
- Si ya hay un producto con ese código, el alta debe fallar con un `ValueError`.
- Si el precio o el stock son negativos, el alta debe fallar con un `ValueError`.
- Ejemplo: dar de alta `{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}` en `[]` da `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}]`.

### Saber cuánto dinero tengo en el almacén

- Es la suma de precio × stock de todos los productos, en euros, redondeada a 2 decimales; si no hay productos, 0.0.
- Ejemplos: `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}, {"codigo": "B2", "nombre": "Silla", "precio": 12.5, "stock": 4}]` da 200.0; `[]` da 0.0.

## Módulo `almacen`

### Guardar el inventario

- Recibe la ruta de un fichero y el inventario, y escribe el inventario en ese fichero como JSON (UTF-8, con sangría para que sea legible). Si el fichero ya existe, lo sustituye.
- No devuelve nada.

### Cargar el inventario

- Recibe la ruta de un fichero y devuelve el inventario guardado en él.
- **Si el fichero no existe** (el primer día), devuelve un inventario vacío `[]`, sin error.
- Si el fichero existe pero su contenido no es un JSON válido, o no es una lista, debe lanzar un `ValueError`, para que no trabaje con datos corruptos sin darme cuenta.
- Ejemplo: guardar `[{"codigo": "A1", "nombre": "Mesa", "precio": 50.0, "stock": 3}]` en un fichero y cargarlo de nuevo devuelve exactamente ese mismo inventario.

## Un día normal en la tienda (escenario de uso)

1. El primer día cargo el inventario de `tienda.json`, que aún no existe: obtengo `[]`.
2. Doy de alta una mesa (`A1`, 50.0 €, 3 unidades) y una silla (`B2`, 12.5 €, 4 unidades), y guardo el inventario en `tienda.json`.
3. Al día siguiente cargo `tienda.json`: tengo los mismos 2 productos y el almacén vale 200.0 €.

## Reglas de negocio

- El código de producto es único en el inventario.
- Ni el precio ni el stock pueden ser negativos.
- Nunca se trabaja con un inventario corrupto: si el fichero no se puede leer como una lista, se avisa con un error.
