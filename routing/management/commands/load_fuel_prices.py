from django.core.management.base import BaseCommand
import csv, json, os
from pathlib import Path

US = {'AL','AK','AZ','AR','CA','CO','CT','DE','DC','FL','GA','HI','ID','IL','IN','IA','KS','KY','LA','ME','MD','MA','MI','MN','MS','MO','MT','NE','NV','NH','NJ','NM','NY','NC','ND','OH','OK','OR','PA','RI','SC','SD','TN','TX','UT','VT','VA','WA','WV','WI','WY'}

# ponytail: station coords are precomputed once from city/state; runtime never geocodes stations.
# This command rebuilds routing/data/stations.json from the CSV + a local city->lat/lng source.
class Command(BaseCommand):
    help = 'Build routing/data/stations.json from fuel-prices CSV (requires geocode cache or us_cities.csv)'

    def add_arguments(self, parser):
        parser.add_argument('--csv', default='data/fuel-prices-for-be-assessment.csv')
        parser.add_argument('--cities-csv', default='routing/data/us_cities.csv')
        parser.add_argument('--out', default='routing/data/stations.json')

    def handle(self, *args, **opts):
        rows = list(csv.DictReader(open(opts['csv'], newline='', encoding='utf-8-sig')))
        byid = {}
        for r in rows:
            st = r['State'].strip()
            if st not in US or not r['City'].strip():
                continue
            try:
                price = float(r['Retail Price'])
            except Exception:
                continue
            k = r['OPIS Truckstop ID'].strip()
            if k not in byid or price < float(byid[k]['Retail Price']):
                byid[k] = r
        stations = [{'id': k, 'name': r['Truckstop Name'].strip(), 'city': r['City'].strip(),
                     'state': r['State'].strip(), 'price': round(float(r['Retail Price']), 6)}
                    for k, r in byid.items()]

        lookup = {}
        with open(opts['cities_csv'], newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                lookup.setdefault((row['CITY'].strip().lower(), row['STATE_CODE'].strip()),
                                  (float(row['LATITUDE']), float(row['LONGITUDE'])))
        fixes = {
            ('port wentworth','GA'):(32.1491,-81.1632), ('elizabethport','NJ'):(40.6480,-74.1882),
            ('brookpark','OH'):(41.3984,-81.8046), ('evergreen','AL'):(31.4335,-86.9569),
            ('henrico','VA'):(37.5538,-77.3664), ('university park','IL'):(41.4425,-87.6834),
            ('mc cook','NE'):(40.2019,-100.6257), ('mc lean','IL'):(40.3142,-89.1723),
        }
        lookup.update(fixes)
        out, miss = [], 0
        for s in stations:
            c = lookup.get((s['city'].lower().replace('.',''), s['state']))
            if c:
                out.append({**s, 'lat': c[0], 'lng': c[1]})
            else:
                miss += 1
        Path(opts['out']).parent.mkdir(parents=True, exist_ok=True)
        json.dump(out, open(opts['out'], 'w'))
        self.stdout.write(f'stations={len(out)} missed={miss}')
