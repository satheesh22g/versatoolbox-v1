from datetime import timedelta
from pathlib import Path
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from food_explorer.models import Rating, Restaurant

DATA=(
    ('lantern','Copper Lantern Kitchen','restaurant',14.691,77.605,18,4,4,4,160,1),
    ('tiffin','Paper Kite Tiffins','tiffin',14.685,77.603,16,4,4,5,75,0),
    ('banyan','Banyan Clock Café','cafe',14.676,77.618,14,5,4,3,280,-1),
    ('spoon','Silver Spoon Courtyard','restaurant',14.701,77.60,18,5,4,3,480,0),
    ('comet','Little Comet Mess','mess',14.678,77.593,5,3,5,4,105,0),
    ('mango','Mango Dial Dhaba','dhaba',14.665,77.585,2,5,2,4,125,0),
    ('owl','Night Owl Pop-up','street_food',14.683,77.609,0,3,3,3,0,0),
    ('lotus','Tin Lotus Food Court','food_court',14.684,77.618,17,4,2,5,115,0),
)


class Command(BaseCommand):
    help='Create fictional Food Explorer reviews in an isolated SQLite database.'

    def add_arguments(self,parser):
        parser.add_argument('--dry-run',action='store_true')
        parser.add_argument('--replace-demo',action='store_true')
        parser.add_argument('--confirm',action='store_true')

    def handle(self,*args,**options):
        db=settings.DATABASES['default']
        if db['ENGINE']!='django.db.backends.sqlite3' or Path(db['NAME']).resolve()==(settings.BASE_DIR/'db.sqlite3').resolve():
            raise CommandError('Use a separate local SQLite database.')
        if options['replace_demo'] and not options['confirm']:
            raise CommandError('Replacement requires --confirm.')
        if options['dry_run']:
            self.stdout.write(f'Would create {len(DATA)} fictional listings and synthetic ratings.')
            return
        with transaction.atomic():
            if options['replace_demo']:
                Restaurant.objects.filter(source='demo',external_id__in=[row[0] for row in DATA]).delete()
            people=[]
            for index in range(18):
                users=get_user_model().objects
                handle=f'food-explorer-demo-{index+1:02d}'
                email=f'{handle}@example.invalid'
                user,created=users.get_or_create(username=handle,defaults={'email':email})
                if not created and (user.email!=email or user.has_usable_password()):
                    raise CommandError('A synthetic reviewer username is already used by a real account.')
                if created:
                    user.set_unusable_password()
                    user.save(update_fields=['password'])
                people.append(user)
            for identity,name,kind,lat,lon,count,q,h,v,price,trend in DATA:
                item,created=Restaurant.objects.get_or_create(source='demo',external_id=identity,defaults={
                    'name':name,'category':kind,'latitude':lat,'longitude':lon,'status':'active',
                    'address':'Fictional pilot location','attribution':'Synthetic demo data'})
                if not created:
                    continue
                for index,user in enumerate(people[:count]):
                    recent=index<count//2
                    ratings=[q,h,v]
                    if index%4==0:
                        ratings[index%3]-=1
                    if trend and recent:
                        ratings[0]+=trend
                    row=Rating.objects.create(restaurant=item,user=user,quality=max(1,min(5,ratings[0])),
                        hygiene=max(1,min(5,ratings[1])),value=max(1,min(5,ratings[2])),
                        spending=max(1,price+(index%5-2)*15))
                    Rating.objects.filter(pk=row.pk).update(updated_at=timezone.now()-timedelta(days=5+index if recent else 100+index))
        self.stdout.write('Fictional Food Explorer data ready at /food/?dataset=demo.')
