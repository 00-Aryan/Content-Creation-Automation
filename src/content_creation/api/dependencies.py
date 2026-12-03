"""Dependency injection providers for Content Creation Automation API."""

from typing import Optional

from content_creation.ui.services.client import ServiceClient

_service_client_instance: Optional[ServiceClient] = None


def get_service_client() -> ServiceClient:
    """Return default or configured ServiceClient instance."""
    global _service_client_instance
    if _service_client_instance is None:
        _service_client_instance = ServiceClient()
    return _service_client_instance


def set_service_client(client: Optional[ServiceClient]) -> None:
    """Set custom ServiceClient instance (useful for testing)."""
    global _service_client_instance
    _service_client_instance = client
