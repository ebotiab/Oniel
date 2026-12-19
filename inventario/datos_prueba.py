"""Entradas de horarios compartidas solo durante la suite del inventario."""

from copy import deepcopy
from functools import cache

from horarios import inputs


@cache
def _ediciones():
    # Una sola lectura de cada ZIP y de su huella en este proceso de pruebas.
    return tuple(inputs())


def horarios_de_prueba():
    """Cada prueba recibe contenedores propios. Train y Call son inmutables."""
    for fuente, (trenes, paradas, avisos) in _ediciones():
        yield fuente, (list(trenes), deepcopy(paradas), avisos.copy())
