"""Connector registry.

Each ESP-specific package registers itself here. The dashboard calls
``list_available_connectors`` and ``get_connector_class`` to enumerate and
dispatch to the right connector at pull time.
"""
from __future__ import annotations

from typing import Type

from ._base.base import BaseConnector
from .eloqua.connector import EloquaConnector
from .marketo.connector import MarketoConnector
from .mailchimp.connector import MailchimpConnector


_REGISTRY: dict[str, Type[BaseConnector]] = {
    "eloqua": EloquaConnector,
    "marketo": MarketoConnector,
    "mailchimp": MailchimpConnector,
}


def list_available_connectors() -> list[tuple[str, str]]:
    """Return ``[(source_system, human_label), ...]``, sorted by label."""
    items = [(key, cls.LABEL) for key, cls in _REGISTRY.items()]
    return sorted(items, key=lambda pair: pair[1].lower())


def get_connector_class(source_system: str) -> Type[BaseConnector] | None:
    return _REGISTRY.get(source_system)
