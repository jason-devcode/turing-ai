"""Herramientas propias del dominio soporte_cliente.

El motor carga este módulo y llama a register(registry). Cada herramienta recibe el
ToolContext como primer argumento y el resto como argumentos con nombre.
"""

from braincontext.tools import ToolContext, ToolError, ToolRegistry

# Tabla de negocio: días de plazo de devolución por categoría de producto.
PLAZO_DEVOLUCION_DIAS = {
    "sofas": 14,
    "colchones": 30,
    "decoracion": 30,
    "a_medida": 0,
}


def plazo_devolucion(ctx: ToolContext, categoria: str) -> int:
    """Días de plazo de devolución para una categoría de producto."""
    if categoria not in PLAZO_DEVOLUCION_DIAS:
        raise ToolError(f"categoría sin política de devolución: {categoria}")
    return PLAZO_DEVOLUCION_DIAS[categoria]


def register(registry: ToolRegistry) -> None:
    registry.register("plazo_devolucion", plazo_devolucion)
