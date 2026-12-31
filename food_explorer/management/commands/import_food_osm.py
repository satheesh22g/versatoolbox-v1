import json
from pathlib import Path
from collections import Counter

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from food_explorer.models import Restaurant
from food_explorer.sources import osm_listings


class Command(BaseCommand):
    help='Inspect or explicitly import the separate ODbL Anantapur pilot extract.'

    def add_arguments(self,parser):
        parser.add_argument('--file',type=Path,default=Path(__file__).resolve().parents[2]/'data'/'anantapur-osm.json')
        parser.add_argument('--apply',action='store_true')

    def handle(self,*args,**options):
        path=options['file']
        try:
            if path.stat().st_size>1_000_000:
                raise ValueError('Extract exceeds 1 MB.')
            payload=json.loads(path.read_text(encoding='utf-8-sig'))
            listings=osm_listings(payload)
        except (OSError, ValueError, AttributeError) as error:
            raise CommandError(str(error)) from error
        counts=Counter(row['category'] for row in listings.values())
        if options['apply']:
            from django.conf import settings
            if Path(settings.DATABASES['default']['NAME']).resolve()==(settings.BASE_DIR/'db.sqlite3').resolve():
                raise CommandError('Use a separate SQLite database for the pilot import.')
            with transaction.atomic():
                for identity,defaults in listings.items():
                    item,created=Restaurant.objects.get_or_create(source='osm',external_id=identity,
                        defaults={**defaults,'status':'active'})
                    if not created:
                        # Keep staff closure and merge decisions intact.
                        for key,value in defaults.items():
                            setattr(item,key,value)
                        item.save(update_fields=(*defaults,'updated_at'))
        self.stdout.write(f'{len(listings)} named OSM listings: {dict(counts)}. '+
                          ('Imported into separate source records.' if options['apply'] else 'Preview only.'))
