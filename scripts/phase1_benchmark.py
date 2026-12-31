"""Compare populated SQLite request and process metrics from the repository root."""
import ctypes, json, os, sys, time, tempfile, statistics
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from datetime import date

def rss():
    if sys.platform=='win32':
        class Counters(ctypes.Structure):
            _fields_=[('cb',ctypes.c_ulong),('faults',ctypes.c_ulong)]+[(n,ctypes.c_size_t)
                for n in ('peak','working','a','b','c','d','e','f')]
        counters=Counters()
        counters.cb=ctypes.sizeof(counters)
        ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(counters),counters.cb)
        return round(counters.peak/1048576,1)
    import resource
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)

root=Path.cwd()
with tempfile.TemporaryDirectory() as folder:
    os.environ['DJANGO_SETTINGS_MODULE']='utility.demo_settings'
    os.environ['VERSATOOLBOX_SQLITE_PATH']=str(Path(folder)/'bench.sqlite3')
    tick=time.perf_counter()
    import django
    django.setup()
    from django.urls import get_resolver
    list(get_resolver().reverse_dict)
    startup=(time.perf_counter()-tick)*1000
    from django.core.management import call_command
    from django.db import connections, connection
    from django.test import Client
    from django.contrib.auth import get_user_model
    from django.core.files.uploadedfile import SimpleUploadedFile
    from calories_tracker.models import Consume, Food
    from expense_tracker.models import Expense
    from PIL import Image
    try:
        import pymupdf as fitz
    except ModuleNotFoundError:
        import fitz  # PyMuPDF 1.23 uses the legacy import name.
    try:
        call_command('migrate',verbosity=0)
        user=get_user_model().objects.create_user('bench',email='bench@example.invalid')
        call_command('seed_subscriptions_demo',user='bench',verbosity=0)
        call_command('seed_trips_demo',user='bench',verbosity=0)
        call_command('seed_food_explorer_demo',verbosity=0)
        call_command('import_food_osm',apply=True,verbosity=0)
        foods=list(Food.objects.all())
        Consume.objects.bulk_create([Consume(user=user,food_consumed=foods[i%len(foods)],quantity=2) for i in range(35)])
        Expense.objects.bulk_create([Expense(user=user,amount=20,date='2025-01-10',category='Sample',description='Sample') for _ in range(50)])
        client=Client(HTTP_HOST='localhost')
        client.force_login(user)
        auth_cookie=client.cookies.copy()
        def result(response):
            if response.status_code!=200:
                raise RuntimeError(f'{response.status_code}')
            if response.streaming:
                for _ in response.streaming_content:
                    pass
            response.close()
        with Image.effect_noise((1600,1000),55).convert('RGB') as im, BytesIO() as b:
            im.save(b,'JPEG',quality=90)
            jpg=b.getvalue()
        with fitz.open() as doc:
            for _ in range(6):
                doc.new_page().insert_text((72,72),'Benchmark PDF')
            pdf=doc.tobytes()
        def image(c):
            result(c.post('/images/resize/',{'files':SimpleUploadedFile('sample.jpg',jpg),'width':800,'height':600,'format':'JPEG'}))
        def pages(c):
            result(c.post('/pdftojpg/',{'files':SimpleUploadedFile('sample.pdf',pdf)}))
        trips=user.trip_set.get(demo_key='goa')
        routes={'home':'/','money':'/expenses/?month=2025-01','nutrition':'/calories/','subscriptions':'/subscriptions/',
                'trip':f'/trips/{trips.pk}/overview/','food':'/food/?dataset=demo',
                'panchangam':'/panchangam/?date=2025-01-14&view=month'}
        loads={k:(lambda c,url=v:result(c.get(url))) for k,v in routes.items()}
        loads.update(image=image,pdf=pages)
        out={'python':sys.version.split()[0],'django':django.get_version(),'startup_ms':round(startup,2),'workloads':{}}
        for name,work in loads.items():
            def measure():
                tick=time.perf_counter()
                work(client)
                return (time.perf_counter()-tick)*1000
            def query(execute,sql,params,many,context):
                counter[0]+=1
                return execute(sql,params,many,context)
            counter=[0]
            with connection.execute_wrapper(query):
                cold=measure()
            cold_queries=counter[0]
            for _ in range(3): measure()
            counter=[0]
            cpu=time.process_time()
            with connection.execute_wrapper(query):
                durations=sorted(measure() for _ in range(20))
            out['workloads'][name]={'cold':round(cold,2),'cold_queries':cold_queries,
              'p50':round(statistics.median(durations),2),'p95':round(durations[18],2),'p99':round(durations[19],2),
              'queries':counter[0]/20,'cpu_ms':round(1000*(time.process_time()-cpu),2),'peak_mib':rss()}
        def mixed(entry):
            c=Client(HTTP_HOST='localhost'); c.cookies=auth_cookie.copy()
            tick=time.perf_counter()
            try:
                entry(c)
                return (time.perf_counter()-tick)*1000
            finally: connections.close_all()
        with ThreadPoolExecutor(max_workers=4) as pool:
            tick=time.perf_counter(); cpu=time.process_time()
            values=sorted(pool.map(mixed,[image,pages,loads['nutrition'],loads['panchangam']]*3))
            out['mixed']={'peak_mib':rss(),'cpu_ms':round((time.process_time()-cpu)*1000,2),
                          'wall_ms':round((time.perf_counter()-tick)*1000,2),'p50':round(statistics.median(values),2)}
        print(json.dumps(out,indent=2))
    finally:
        connections.close_all()
