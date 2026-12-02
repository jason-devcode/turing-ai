# Programa de mostrador para el inventario de una tienda de muebles

## El problema

Tengo una tienda pequeña de muebles. Ya tengo funciones en Python para llevar el inventario y guardarlo en un fichero, pero **mis dependientes no saben programar**: necesitan usarlo desde el mostrador escribiendo órdenes sencillas en la terminal, sin tocar código.

Necesito un programa de línea de órdenes que trabaje siempre sobre el fichero `tienda.json` de la carpeta en la que se ejecuta: cada orden carga el inventario, hace lo que se pide y, si cambia algo, lo guarda. Solo biblioteca estándar de Python.

El sistema tiene tres módulos:

- `inventario`: las operaciones sobre el inventario en memoria;
- `almacen`: guardar y cargar el inventario en un fichero JSON;
- `cli`: la función `main(argv)`, que interpreta la orden.

## Los datos

Cada **producto** es un diccionario con las claves `codigo` (texto, único), `nombre` (texto), `precio` (euros, decimal) y `stock` (unidades, entero). El **inventario** es una lista de productos.

## Módulo `inventario`

### Dar de alta un producto

- Con el inventario y un producto nuevo, devuelve un inventario **nuevo** con el producto añadido al final; el inventario recibido no cambia.
- Si ya hay un producto con ese código, o si el precio o el stock son negativos, lanza un `ValueError`.

### Valor del almacén

- Devuelve la suma de precio × stock de todos los productos, en euros, redondeada a 2 decimales; si no hay productos, 0.0.

### Productos agotados

- Devuelve la lista de códigos de los productos con stock 0, en el orden del inventario.

## Módulo `almacen`

### Guardar el inventario

- Recibe la ruta de un fichero y el inventario, y lo escribe como JSON (UTF-8, con sangría). Si el fichero existe, lo sustituye.

### Cargar el inventario

- Recibe la ruta de un fichero y devuelve el inventario guardado. Si el fichero no existe, devuelve `[]`. Si no es un JSON válido o no es una lista, lanza un `ValueError`.

## Módulo `cli`

### La función `main(argv)`

- Recibe la lista de palabras de la orden (sin el nombre del programa) y devuelve el código de salida: **0** si todo va bien y **1** si hay un error. Escribe los mensajes por la salida estándar con `print`.
- Trabaja sobre el fichero `tienda.json` de la carpeta actual, usando las funciones de `almacen` para cargarlo y guardarlo, y las de `inventario` para operar.
- Órdenes:
  - `alta CODIGO NOMBRE PRECIO STOCK`: da de alta el producto (el precio es decimal y el stock, entero), guarda el inventario y escribe `Producto A1 dado de alta` (con el código que corresponda). Si el alta no es posible (código repetido o valores negativos), no guarda nada, escribe `Error: no se pudo dar de alta A1` y devuelve 1.
  - `valor`: escribe el valor del almacén siempre con 2 decimales, por ejemplo `Valor del almacén: 150.00 €`.
  - `agotados`: escribe `Agotados: C3` con los códigos separados por comas y un espacio, o `Agotados: ninguno` si no hay ninguno.
  - Cualquier otra orden, o una orden sin los datos que necesita: escribe `Orden no válida` y devuelve 1.

## Un día normal en la tienda (escenario de uso)

1. Al abrir, todavía no hay fichero `tienda.json`. El dependiente escribe `valor` y ve `Valor del almacén: 0.00 €`.
2. Da de alta una mesa con `alta A1 Mesa 50 3`: ve `Producto A1 dado de alta`.
3. Da de alta una lámpara sin unidades con `alta C3 Lampara 20 0`: ve `Producto C3 dado de alta`.
4. Escribe `valor` y ve `Valor del almacén: 150.00 €`; escribe `agotados` y ve `Agotados: C3`.
5. Por error, intenta dar de alta otra vez la mesa con `alta A1 Mesa 50 3`: ve `Error: no se pudo dar de alta A1`, la orden devuelve 1 y el almacén sigue valiendo `Valor del almacén: 150.00 €`.
6. Escribe una orden que no existe, `vender A1 1`: ve `Orden no válida` y la orden devuelve 1.

## Reglas de negocio

- El código de producto es único en el inventario.
- Ni el precio ni el stock pueden ser negativos.
- Una orden que falla no cambia el fichero de datos.
