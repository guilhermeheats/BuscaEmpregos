"""Pacote de conectores de vagas."""

from busca_empregos.connectors.registry import (
    CONNECTOR_CLASSES,
    list_connector_metadata,
    run_search_sync,
    search_all_connectors,
)

__all__ = [
    "CONNECTOR_CLASSES",
    "list_connector_metadata",
    "run_search_sync",
    "search_all_connectors",
]
