# Precio con IVA y sin IVA

Necesito dos funciones en Python para trabajar con el IVA de una tienda. El IVA es del 21 %.

## Precio con IVA

- Recibe el precio sin IVA, en euros, y devuelve el precio con IVA en euros, redondeado a 2 decimales.
- Si el precio es negativo, debe lanzar un `ValueError`.
- Ejemplos: 100 euros da 121.0; 10.50 euros da 12.71; 0 da 0.0.

## Precio sin IVA

- Recibe el precio con IVA, en euros, y devuelve el precio sin IVA en euros, redondeado a 2 decimales.
- Si el precio es negativo, debe lanzar un `ValueError`.
- Ejemplos: 121 euros da 100.0; 12.10 euros da 10.0; 0 da 0.0.

## Reglas de negocio

- Ningún precio puede ser negativo.
