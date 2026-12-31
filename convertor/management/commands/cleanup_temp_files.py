from django.core.management.base import BaseCommand

from utility.temp_files import cleanup


class Command(BaseCommand):
    help = 'Remove expired Studio temporary files. Active downloads and jobs are preserved.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        expired, removed = cleanup(dry_run=options['dry_run'])
        self.stdout.write(f'Expired directories: {expired}. Removed: {removed}.')
