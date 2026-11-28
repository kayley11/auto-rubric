"""Small pinned-version adapter, separate from the installed open-source package."""
from django.apps import AppConfig


class ReviewBridgeConfig(AppConfig):
    name = 'review_bridge'

    def ready(self):
        from .policy import install
        install()
