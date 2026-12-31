from django.apps import AppConfig


class ConvertorConfig(AppConfig):
    name = 'convertor'

    def ready(self):
        from django.contrib.auth.signals import user_logged_out
        from utility.temp_files import clear_session

        user_logged_out.connect(clear_session, dispatch_uid='studio.clear_downloads')
