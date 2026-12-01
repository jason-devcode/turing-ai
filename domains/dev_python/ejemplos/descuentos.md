# Calculadora de precios de una tienda online

Necesito un pequeño sistema en Python que calcule el precio final de un pedido.

## Líneas del pedido

- Cada línea tiene un precio unitario (euros, mayor que 0) y una cantidad (entero entre 1 y 100).
- El subtotal de una línea es precio unitario × cantidad.
- El subtotal del pedido es la suma de los subtotales de sus líneas.

## Descuentos

- Descuento por volumen según el total de unidades del pedido: desde 10 unidades un 5 %, desde 50 unidades un 10 %.
- Cupones: `VERANO10` da un 10 % y `BIENVENIDA5` un 5 %. Un cupón desconocido no da descuento.
- Los porcentajes de volumen y cupón se suman, pero el descuento total nunca supera el 30 %.

## Impuestos y redondeo

- El IVA es del 21 % y se aplica sobre el subtotal ya descontado.
- Todos los importes finales se redondean a 2 decimales.

## Reglas de negocio

- El importe mínimo de un pedido (subtotal antes de descuentos) es de 10 euros.
- Ninguna línea puede superar las 100 unidades.
- El descuento total nunca supera el 30 %.
