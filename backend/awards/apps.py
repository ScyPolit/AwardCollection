from django.apps import AppConfig


class AwardsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "awards"

    def ready(self):
        from django.contrib.auth import get_user_model
        from django.db.models.signals import post_save
        from .initial_assets import on_superuser_created
        post_save.connect(on_superuser_created, sender=get_user_model(),
                          dispatch_uid='awards.initial_assets.superuser', weak=False)
