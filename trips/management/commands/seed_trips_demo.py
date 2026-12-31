from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from trips.models import Activity, Allocation, Booking, Note, Packing, Place, Spending, Trip

DEMO = (
    ('goa','Goa Getaway','Goa',3,5,'Asha, Dev, Mira',25000),
    ('coorg','Coorg Weekend','Madikeri, Coorg',18,3,'Asha, Dev',14000),
    ('hyderabad','Hyderabad Visit','Hyderabad',-25,3,'Asha, Dev',18000),
)
PLANS = {
    'goa': [('Arrive in Goa','Dabolim Airport','transport'),('Hotel check-in','Candolim','accommodation'),
            ('Walk on the beach','Candolim Beach','outdoor'),('Explore Fontainhas','Fontainhas, Panaji','sightseeing'),
            ('Lunch in Panaji','Panjim Market','food'),('Visit the basilica','Basilica of Bom Jesus','sightseeing'),
            ('Sunset at Chapora','Chapora Fort','outdoor'),('Market and departure','Mapusa Market','shopping')],
    'coorg': [('Drive to Madikeri','Madikeri','transport'),('Evening at Raja’s Seat','Raja’s Seat','sightseeing')],
    'hyderabad': [('Old City walk','Charminar','sightseeing'),('Lunch stop','Laad Bazaar','food'),
                  ('Explore Golconda','Golconda Fort','sightseeing')],
}


class Command(BaseCommand):
    help='Seed synthetic private trips in an isolated SQLite database.'

    def add_arguments(self, parser):
        target=parser.add_mutually_exclusive_group(required=True)
        target.add_argument('--user')
        target.add_argument('--demo-user',action='store_true')
        parser.add_argument('--dry-run',action='store_true')
        parser.add_argument('--replace-demo',action='store_true')
        parser.add_argument('--confirm',action='store_true')

    def handle(self,*args,**options):
        db=settings.DATABASES['default']
        if db['ENGINE']!='django.db.backends.sqlite3' or Path(db['NAME']).resolve()==(settings.BASE_DIR/'db.sqlite3').resolve():
            raise CommandError('Use an isolated local SQLite database.')
        user_model=get_user_model()
        username=options['user'] or 'trip-demo'
        user=user_model.objects.filter(username=username).first()
        if not user and not options['demo_user']:
            raise CommandError('Select an existing user or use --demo-user.')
        if options['replace_demo'] and not options['confirm']:
            raise CommandError('Replacing demo trips requires --confirm.')
        if options['dry_run']:
            self.stdout.write(f'Would seed {len(DEMO)} synthetic trips for {username}.')
            return
        with transaction.atomic():
            if not user:
                user=user_model.objects.create_user(username=username,email='trip-demo@example.invalid')
            if options['replace_demo']:
                Trip.objects.filter(owner=user,demo_key__in=[entry[0] for entry in DEMO]).delete()
            today=timezone.localdate()
            for key,name,destination,offset,days,travelers,budget in DEMO:
                start=today+timedelta(days=offset)
                trip,created=Trip.objects.get_or_create(owner=user,demo_key=key,defaults={
                    'name':name,'destination':destination,'start':start,'end':start+timedelta(days=days-1),
                    'travelers':travelers,'budget':budget,'description':'Synthetic itinerary for local review.',
                    'departure_reminder':7 if key=='goa' else None,
                })
                if created:
                    self.populate(trip,key,today)
        self.stdout.write('Demo trips ready.')

    def populate(self,trip,key,today):
        past=key=='hyderabad'
        zone=ZoneInfo(trip.zone)
        for i,(title,location,category) in enumerate(PLANS[key]):
            offset=(0,0,0,1,2,3,3,4)[i] if key=='goa' else i
            Activity.objects.create(trip=trip,title=title,location=location,category=category,
                day=trip.start+timedelta(days=offset),start_time=time((9,14,17)[i%3]),position=i+1,
                completed=past,estimated=350 if category=='food' else 0,
                reminder_days=7 if key=='goa' and i==0 else None)
        options=(('Outbound flight','flight','Dabolim Airport',6200),('Candolim guesthouse','hotel','Candolim',5600),
                 ('Scooter rental','rental','Candolim',1800)) if key=='goa' else (
                 ('Local accommodation','hotel',trip.destination,3800),)
        booking=None
        for i,(title,kind,location,amount) in enumerate(options):
            starts=datetime.combine(trip.start,time(9+i*2),zone)
            mark=Booking.objects.create(trip=trip,title=title,kind=kind,location=location,provider='Demo provider',
                reference=f'DEMO-{key.upper()}-{i+1}',starts=starts,ends=starts+timedelta(hours=2),
                amount=amount,status='completed' if past else 'confirmed',
                payment_status='paid' if past or i==0 else 'unpaid',
                cancellation_deadline=starts-timedelta(days=1) if not past else None,
                reminder_days=7 if key=='goa' else None)
            booking=booking or mark
        for category,title,packed in [('Documents','ID',True),('Electronics','Charger',True),
                                      ('Clothing','Walking shoes',False),('Personal care','Sunscreen',False)]:
            Packing.objects.create(trip=trip,category=category,title=title,packed=packed or past)
        for category,amount in [('transport',8500),('accommodation',7000),('food',4500)]:
            Allocation.objects.create(trip=trip,category=category,amount=amount)
        for title in ('Candolim Beach','Fontainhas','Panjim Market') if key=='goa' else (PLANS[key][0][1],):
            Place.objects.create(trip=trip,title=title,location=title,address=trip.destination,priority='high')
        Note.objects.create(trip=trip,title='Check offline map downloads',body='Save the area for offline access before leaving.',
                            due=today+timedelta(days=2) if key=='goa' else None,reminder_days=3 if key=='goa' else None)
        Spending.objects.create(trip=trip,title='Booking payment',date=min(today,trip.start),category='transport',
                               amount=booking.amount,currency='INR',actual=True,booking=booking)
        Spending.objects.create(trip=trip,title='Shared travel expense',date=min(today,trip.start),category='food',
                               amount=900,currency='INR',actual=True,payer='Asha',
                               shares={name:'300.00' if key=='goa' else '450.00' for name in trip.participants})
        Spending.objects.create(trip=trip,title='Snacks',date=trip.start,category='food',amount=600,
                               currency='INR',actual=past,payer='Dev' if past else '',
                               shares={'Dev':'300.00','Asha':'300.00'} if past else {},settled=past)
