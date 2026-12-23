from django.apps import AppConfig


class SkillflowConfig(AppConfig):
    name = 'skillflow'

    def ready(self):
        from . import signals  # noqa: F401
