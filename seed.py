import csv
import os
from models import get_db
from datetime import date, timedelta

CSV_PATH = os.path.join(os.path.dirname(__file__), 'parts.csv')


def load_parts_from_csv():
    parts = []
    with open(CSV_PATH, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            name      = row['part_name'].strip()
            part_num  = row['part_number'].strip()
            unit_cost = float(row['unit_cost'].replace('$', '').replace(',', '').strip())
            parts.append((name, part_num, unit_cost, 'each'))
    return parts


def seed_data():
    with get_db() as conn:
        # ── Parts: always refresh from CSV ──────────────────────────────────
        parts = load_parts_from_csv()
        for name, part_number, unit_cost, unit in parts:
            conn.execute("""
                INSERT INTO parts (name, part_number, unit_cost, unit, active)
                VALUES (?, ?, ?, ?, 1)
                ON CONFLICT(part_number) DO UPDATE SET
                    name=excluded.name, unit_cost=excluded.unit_cost,
                    unit=excluded.unit, active=1
            """, (name, part_number, unit_cost, unit))
        csv_nums = [p[1] for p in parts]
        conn.execute(
            f"UPDATE parts SET active=0 WHERE part_number NOT IN "
            f"({','.join('?'*len(csv_nums))})", csv_nums)
        conn.commit()
        print(f'✓ {len(parts)} parts upserted from parts.csv')

        # ── Only seed once ───────────────────────────────────────────────────
        if conn.execute("SELECT COUNT(*) FROM regions").fetchone()[0] > 0:
            return

        # ── Regions ──────────────────────────────────────────────────────────

        # ── Regions ──────────────────────────────────────────────────────────
        regions = [
            ('North Metro',    'Monday'),
            ('South Metro',    'Tuesday'),
            ('East Metro',     'Wednesday'),
            ('West Metro',     'Thursday'),
            ('Regional / Rural','Friday'),
        ]
        conn.executemany(
            "INSERT INTO regions (name, visit_day) VALUES (?, ?)", regions)

        # ── Suburbs (mapped to regions) ──────────────────────────────────────
        def rid(name):
            return conn.execute(
                "SELECT id FROM regions WHERE name=?", (name,)).fetchone()['id']

        suburbs = [
            (rid('North Metro'),     'Coburg'),
            (rid('North Metro'),     'Brunswick'),
            (rid('North Metro'),     'Fitzroy'),
            (rid('North Metro'),     'Northcote'),
            (rid('South Metro'),     'Cranbourne'),
            (rid('South Metro'),     'Frankston'),
            (rid('South Metro'),     'Dandenong'),
            (rid('East Metro'),      'Ringwood'),
            (rid('East Metro'),      'Box Hill'),
            (rid('East Metro'),      'Doncaster'),
            (rid('West Metro'),      'Sunshine'),
            (rid('West Metro'),      'Footscray'),
            (rid('West Metro'),      'Williamstown'),
            (rid('Regional / Rural'),'Ballarat'),
            (rid('Regional / Rural'),'Geelong'),
            (rid('Regional / Rural'),'Bendigo'),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO suburbs (region_id, name) VALUES (?, ?)", suburbs)

        # ── Region dates ─────────────────────────────────────────────────────
        from datetime import date, timedelta
        today  = date.today()
        monday = today - timedelta(days=today.weekday())
        region_dates = []
        day_map = {
            'North Metro':    0,   # Monday
            'South Metro':    1,   # Tuesday
            'East Metro':     2,   # Wednesday
            'West Metro':     3,   # Thursday
            'Regional / Rural': 4, # Friday
        }
        statuses = ['open', 'open', 'pending', 'open', 'closed']
        for rname, weekday in day_map.items():
            r_id = rid(rname)
            for week in range(4):
                d = monday + timedelta(days=weekday + week * 7)
                st = statuses[week % len(statuses)]
                region_dates.append((r_id, d.isoformat(), st))
        conn.executemany(
            "INSERT OR IGNORE INTO region_dates (region_id, date, status) VALUES (?, ?, ?)",
            region_dates)

        # ── Customers ────────────────────────────────────────────────────────
        # email, name, phone, suburb, address
        customers = [
            ('james@hartley.com.au',
             'James Hartley',   '0412 111 222', 'Coburg',
             '12 Builders Way, Coburg VIC 3058'),
            ('sophie.m@gmail.com',
             'Sophie Meredith', '0413 555 123', 'Cranbourne',
             '8 Acacia Court, Cranbourne VIC 3977'),
            ('tnguyen@outlook.com',
             'Tom Nguyen',      '0421 987 654', 'Ringwood',
             '34 Nursery Rd, Ringwood VIC 3134'),
            ('claire.w@westernlogistics.com.au',
             'Claire Watson',   '0438 765 432', 'Sunshine',
             '1 Freight Drive, Sunshine VIC 3020'),
            ('mbell@ballaratrural.com.au',
             'Marcus Bell',     '0428 901 234', 'Ballarat',
             '99 Paddock Lane, Ballarat VIC 3350'),
        ]
        conn.executemany("""
            INSERT INTO customers (email, name, phone, suburb, address)
            VALUES (?, ?, ?, ?, ?)
        """, customers)

        today  = date.today()
        monday = today - timedelta(days=today.weekday())

        # ── Jobs ─────────────────────────────────────────────────────────────
        def cust_id(email):
            return conn.execute(
                "SELECT id FROM customers WHERE email=?", (email,)).fetchone()['id']

        # cust_id, reference, job_type, name, email, phone,
        # suburb, address, description, region_id, tax_inclusive,
        # scheduled_date, scheduled_time, status
        jobs_data = [
            (cust_id('james@hartley.com.au'),
             'FB-0001', 'booking', 'James Hartley', 'james@hartley.com.au', '0412 111 222',
             'Coburg', '12 Builders Way, Coburg VIC 3058',
             'Full service on road bike — brake pads worn, gears slipping',
             1, 1, monday.isoformat(), '09:00', 'complete'),
            (cust_id('sophie.m@gmail.com'),
             'FB-0002', 'booking', 'Sophie Meredith', 'sophie.m@gmail.com', '0413 555 123',
             'Cranbourne', '8 Acacia Court, Cranbourne VIC 3977',
             'Front tyre flat, also needs a general tune-up',
             2, 1, (monday + timedelta(days=1)).isoformat(), '11:00', 'scheduled'),
            (cust_id('tnguyen@outlook.com'),
             'FB-0003', 'booking', 'Tom Nguyen', 'tnguyen@outlook.com', '0421 987 654',
             'Ringwood', '34 Nursery Rd, Ringwood VIC 3134',
             'Chain keeps jumping off — mountain bike, ridden daily',
             3, 1, (monday + timedelta(days=2)).isoformat(), '14:00', 'scheduled'),
            (cust_id('claire.w@westernlogistics.com.au'),
             'PB-0001', 'workshop', 'Claire Watson', 'claire.w@westernlogistics.com.au', '0438 765 432',
             'Sunshine', '1 Freight Drive, Sunshine VIC 3020',
             'Walk-in: replace brake cables and full inspection',
             4, 0, (monday + timedelta(days=3)).isoformat(), None, 'invoiced'),
            (cust_id('mbell@ballaratrural.com.au'),
             'PB-0002', 'workshop', 'Marcus Bell', 'mbell@ballaratrural.com.au', '0428 901 234',
             'Ballarat', '99 Paddock Lane, Ballarat VIC 3350',
             'Walk-in: squeaky brakes and wobbly rear wheel',
             5, 1, (monday + timedelta(days=4)).isoformat(), None, 'pending'),
        ]
        for j in jobs_data:
            conn.execute("""
                INSERT INTO jobs (customer_id, reference, job_type, customer_name,
                    customer_email, customer_phone, suburb, address, description,
                    region_id, tax_inclusive, scheduled_date, scheduled_time, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, j)

        # Sample parts
        def job_id(ref):
            return conn.execute(
                "SELECT id FROM jobs WHERE reference=?", (ref,)).fetchone()['id']

        for part_num, qty in [('GBS',1),('BS1',1),('Cable Gear - i',2),('Chain - 9x',1)]:
            p = conn.execute(
                "SELECT * FROM parts WHERE part_number=?", (part_num,)).fetchone()
            if p:
                conn.execute("""
                    INSERT INTO job_parts
                        (job_id, part_id, description, part_number, quantity, unit_cost)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (job_id('FB-0001'), p['id'], p['name'],
                      p['part_number'], qty, p['unit_cost']))

        for part_num, qty in [('GBS',1),('Chain - 9x',1),('Tube',2),
                               ('Fitting Tube',2),('Wheel - True',1)]:
            p = conn.execute(
                "SELECT * FROM parts WHERE part_number=?", (part_num,)).fetchone()
            if p:
                conn.execute("""
                    INSERT INTO job_parts
                        (job_id, part_id, description, part_number, quantity, unit_cost)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (job_id('PB-0001'), p['id'], p['name'],
                      p['part_number'], qty, p['unit_cost']))

        conn.commit()
        print('✓ Seed regions, customers, and jobs loaded.')
