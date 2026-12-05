# H026 — Diagnóstico real de por qué falla el peldaño 8

- **Estado:** En curso
- **Fecha:** 2026-12-04
- **Nace de:** [H025](H025-peldanos-de-aplicacion.md) (peldaño 8: CLI del inventario)

## Dictado

> verifica de forma real porque esta fallando tanto el modelo en el peldaño 8 si es un problema de lenguaje de negocio de las celulas, un problema de la arquitectura o de los flujos o que no se esta iterando correctamente en el peldaño 8 o algo le falta al modelo si mas contexto o algo que mejore su rendimiento

> tambien debemos de aprovechar al maximo la ventana de contexto, ya que aunque sea un contexto pequeño y el sistema de redes de nodos de contexto sea para solucionar el problema de contextos gigantescos podemos de igual forma aprovechar la ventana de contexto del modelo al maximo posible

## Interpretación

Antes de seguir añadiendo mecanismos, hay que saber con datos dónde está el fallo. Las hipótesis que hay que separar son:

1. **Iteración:** el ciclo de corrección no converge (gira en vacío, gasta vueltas en tests equivocados o se rechazan sus cambios).
2. **Contexto:** al modelo le falta información (por ejemplo, la especificación de la CLI en lenguaje de negocio) o la recibe mal presentada (los escenarios enterrados en el código de un test).
3. **Lenguaje de las células:** las instrucciones que ve el modelo son ambiguas o se contradicen.
4. **Capacidad del modelo:** con la información correcta y bien presentada, el modelo de código de 3B no llega.

**Método** (todo con el plan real de las ejecuciones del peldaño 8 y en la Terminal):

- **Traza:** una herramienta (`scripts/diagnostico.py`) reconstruye de cada ejecución las llamadas al modelo, los rechazos con su motivo y, en cada vuelta de corrección, qué test se eligió, sobre qué se actuó, si se aplicó y qué efecto tuvo.
- **Experimento controlado:** sobre la pieza que falla (implementar `main`), con 3 semillas, cambiando un solo factor cada vez. Se mide cuántos de los 7 pasos del escenario cumple `main` recién implementada, sin corrección:
  - E0: lo que recibe hoy;
  - E1: E0 más la sección de la CLI del contexto del usuario;
  - E2: E0 con los escenarios como tabla «orden → salida esperada»;
  - E3: E2 con otro modelo de código.
- **Revisión de las instrucciones** de las células implicadas, tal como las ve el modelo.

**Ventana de contexto** (segundo dictado). Ollama usa por defecto una ventana de 4096 tokens aunque los modelos admiten unos 32 000, y si un prompt no cabe lo recorta sin avisar, empezando por las instrucciones. Se hará así:

1. Registrar en la traza los tokens de cada llamada (los del prompt y los generados) y avisar si una llamada puede no caber.
2. Fijar en el dominio la ventana de cada rol: la mayor que quepa en la GPU (6 GB), midiendo la memoria que ocupa.
3. Usar ese espacio para darle al modelo información útil (por ejemplo, la especificación en lenguaje de negocio, según el experimento E1), sin perder el principio de la red: cada célula recibe solo lo que necesita.

## Resultados

Pendientes.

## Trazabilidad

- [H025](H025-peldanos-de-aplicacion.md), [ADR 0033](../adr/0033-escenarios-del-usuario-como-aceptacion.md), [ADR 0034](../adr/0034-arquetipo-cli.md), [ADR 0035](../adr/0035-correcciones-como-ediciones.md).
