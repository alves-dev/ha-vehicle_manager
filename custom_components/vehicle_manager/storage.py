"""SQLite repository. Every mutation is committed atomically."""
from __future__ import annotations

import sqlite3
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .models import clean_text, validate_efficiency, validate_expense, validate_year

SCHEMA_VERSION = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vehicles(id INTEGER PRIMARY KEY AUTOINCREMENT, brand TEXT NOT NULL, model TEXT NOT NULL, plate TEXT NOT NULL, year INTEGER NOT NULL, fipe_code TEXT, city_efficiency_km_l REAL, highway_efficiency_km_l REAL, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vehicle_mileage(id INTEGER PRIMARY KEY AUTOINCREMENT, vehicle_id INTEGER NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE, mileage INTEGER NOT NULL CHECK(mileage >= 0), recorded_at TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS maintenance(id INTEGER PRIMARY KEY AUTOINCREMENT, vehicle_id INTEGER NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE, type TEXT NOT NULL, note TEXT, interval_days INTEGER, interval_mileage INTEGER, last_completed_at TEXT, last_completed_mileage INTEGER, next_due_at TEXT, next_due_mileage INTEGER, percentage REAL, required INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, CHECK(interval_days IS NOT NULL OR interval_mileage IS NOT NULL));
CREATE TABLE IF NOT EXISTS maintenance_history(id INTEGER PRIMARY KEY AUTOINCREMENT, vehicle_id INTEGER NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE, maintenance_id INTEGER REFERENCES maintenance(id) ON DELETE SET NULL, name TEXT NOT NULL, completed_at TEXT NOT NULL, description TEXT, mileage INTEGER, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fuel_prices(id INTEGER PRIMARY KEY AUTOINCREMENT, fuel_type TEXT NOT NULL CHECK(fuel_type IN ('gasoline','ethanol')), price NUMERIC NOT NULL CHECK(price > 0), recorded_at TEXT NOT NULL, source TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tags(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL COLLATE NOCASE UNIQUE, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY AUTOINCREMENT, vehicle_id INTEGER NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE, expense_date TEXT NOT NULL, amount NUMERIC NOT NULL, description TEXT NOT NULL, reference_url TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS expense_tags(expense_id INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE, tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE RESTRICT, PRIMARY KEY(expense_id, tag_id));
CREATE INDEX IF NOT EXISTS idx_mileage_vehicle_time ON vehicle_mileage(vehicle_id, recorded_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_fuel_prices_type_date ON fuel_prices(fuel_type, recorded_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(expense_date DESC, id DESC);
"""

def now(): return datetime.now(UTC).isoformat()

class Repository:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        with self.connect() as db:
            db.executescript(SCHEMA)
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR IGNORE INTO schema_version VALUES (1, ?)", (now(),))
            columns = {row[1] for row in db.execute("PRAGMA table_info(vehicles)")}
            if "city_efficiency_km_l" not in columns:
                db.execute("ALTER TABLE vehicles ADD COLUMN city_efficiency_km_l REAL")
            if "highway_efficiency_km_l" not in columns:
                db.execute("ALTER TABLE vehicles ADD COLUMN highway_efficiency_km_l REAL")
            db.execute(
                "INSERT OR IGNORE INTO schema_version VALUES (?, ?)",
                (2, now()),
            )
            if not db.execute("SELECT 1 FROM schema_version WHERE version=?", (SCHEMA_VERSION,)).fetchone():
                from .models import maintenance_progress
                for row in db.execute("SELECT * FROM maintenance WHERE last_completed_at IS NULL").fetchall():
                    item = dict(row)
                    next_due_at = row['next_due_at']
                    next_due_mileage = row['next_due_mileage']
                    if row['interval_days'] and next_due_at is None:
                        baseline = datetime.fromisoformat(row['created_at']).date()
                        next_due_at = (baseline + timedelta(days=row['interval_days'])).isoformat()
                    if row['interval_mileage'] and next_due_mileage is None and row['last_completed_mileage'] is None:
                        current = self._latest_mileage_from_db(db, row['vehicle_id'])
                        if current:
                            next_due_mileage = current['mileage'] + row['interval_mileage']
                    item['next_due_at'] = next_due_at
                    item['next_due_mileage'] = next_due_mileage
                    current = self._latest_mileage_from_db(db, row['vehicle_id'])
                    percentage, required = maintenance_progress(item, current['mileage'] if current else None)
                    db.execute(
                        "UPDATE maintenance SET next_due_at=?,next_due_mileage=?,percentage=?,required=? WHERE id=?",
                        (next_due_at, next_due_mileage, percentage, int(required), row['id']),
                    )
                db.execute("""INSERT INTO maintenance_history(
                    vehicle_id,maintenance_id,name,completed_at,description,mileage,created_at
                ) SELECT m.vehicle_id,m.id,m.type,substr(m.last_completed_at,1,10),m.note,
                    m.last_completed_mileage,m.updated_at FROM maintenance m
                    WHERE m.last_completed_at IS NOT NULL AND NOT EXISTS (
                        SELECT 1 FROM maintenance_history h WHERE h.maintenance_id=m.id
                            AND h.completed_at=substr(m.last_completed_at,1,10)
                    )""")
                db.execute("INSERT INTO schema_version VALUES (?, ?)", (SCHEMA_VERSION, now()))

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _recorded_at_key(value):
        recorded = datetime.fromisoformat(value)
        if recorded.tzinfo is None:
            recorded = recorded.replace(tzinfo=UTC)
        return recorded.astimezone(UTC)

    @classmethod
    def _latest_mileage_from_db(cls, db, vehicle_id):
        readings = db.execute(
            "SELECT * FROM vehicle_mileage WHERE vehicle_id=?", (vehicle_id,)
        ).fetchall()
        return max(
            readings,
            key=lambda reading: (cls._recorded_at_key(reading['recorded_at']), reading['id']),
            default=None,
        )

    def all(self, sql, params=()):
        with self.connect() as db: return [dict(x) for x in db.execute(sql, params).fetchall()]
    def one(self, sql, params=()):
        rows = self.all(sql, params); return rows[0] if rows else None
    def vehicles(self):
        result = self.all("SELECT * FROM vehicles ORDER BY brand, model, id")
        for vehicle in result:
            latest = self.mileage(vehicle['id'])
            count = self.one("SELECT COUNT(*) reading_count FROM vehicle_mileage WHERE vehicle_id=?", (vehicle['id'],))['reading_count']
            vehicle.update(current_mileage=latest['mileage'] if latest else None, last_recorded_at=latest['recorded_at'] if latest else None, reading_count=count)
        return result
    def mileage(self, vehicle_id):
        with self.connect() as db:
            row = self._latest_mileage_from_db(db, vehicle_id)
            return dict(row) if row else None
    def mileage_readings(self, vehicle_id):
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM vehicles WHERE id=?", (vehicle_id,)).fetchone():
                raise ValueError("Vehicle not found.")
            rows = [dict(row) for row in db.execute(
                "SELECT * FROM vehicle_mileage WHERE vehicle_id=?", (vehicle_id,)
            ).fetchall()]
        rows.sort(key=lambda row: (self._recorded_at_key(row['recorded_at']), row['id']), reverse=True)
        return rows
    def mileage_history(self):
        history = {}
        for row in self.all("SELECT vehicle_id,mileage,recorded_at FROM vehicle_mileage ORDER BY vehicle_id,recorded_at,id"):
            history.setdefault(row['vehicle_id'], []).append({
                'mileage': row['mileage'], 'recorded_at': row['recorded_at']
            })
        return history
    def latest_fuel_prices(self):
        latest = {"gasoline": None, "ethanol": None}
        rows = self.all("""SELECT p.* FROM fuel_prices p WHERE p.id=(
            SELECT q.id FROM fuel_prices q WHERE q.fuel_type=p.fuel_type
            ORDER BY q.recorded_at DESC,q.id DESC LIMIT 1
        )""")
        for row in rows:
            row['price'] = float(row['price'])
            latest[row['fuel_type']] = row
        return latest
    def add_fuel_price(self, data):
        fuel_type = data.get('fuel_type')
        if fuel_type not in ('gasoline', 'ethanol'):
            raise ValueError("Fuel type must be gasoline or ethanol.")
        try:
            price = Decimal(str(data.get('price')))
        except (InvalidOperation, TypeError, ValueError) as err:
            raise ValueError("Enter a valid fuel price.") from err
        if not price.is_finite() or price <= 0:
            raise ValueError("Fuel price must be greater than zero.")
        try:
            price = price.quantize(Decimal('0.001'))
        except InvalidOperation as err:
            raise ValueError("Enter a valid fuel price.") from err
        try:
            recorded_at = date.fromisoformat(str(data.get('recorded_at')))
        except (TypeError, ValueError) as err:
            raise ValueError("Enter a valid fuel price date.") from err
        if recorded_at > date.today():
            raise ValueError("Fuel price date cannot be in the future.")
        source = clean_text(data.get('source'), 'Source', False)
        stamp = now()
        with self.connect() as db:
            cursor = db.execute(
                "INSERT INTO fuel_prices(fuel_type,price,recorded_at,source,created_at) VALUES(?,?,?,?,?)",
                (fuel_type, str(price), recorded_at.isoformat(), source, stamp),
            )
            return cursor.lastrowid
    def add_vehicle(self, data):
        brand=clean_text(data.get('brand'),'Brand'); model=clean_text(data.get('model'),'Model'); plate=clean_text(data.get('plate'),'License plate'); year=validate_year(data.get('year')); fipe=clean_text(data.get('fipe_code'),'FIPE code',False)
        city=validate_efficiency(data.get('city_efficiency_km_l'),'City fuel economy'); highway=validate_efficiency(data.get('highway_efficiency_km_l'),'Highway fuel economy'); stamp=now()
        with self.connect() as db:
            cur=db.execute("INSERT INTO vehicles(brand,model,plate,year,fipe_code,city_efficiency_km_l,highway_efficiency_km_l,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",(brand,model,plate,year,fipe,city,highway,stamp,stamp)); return cur.lastrowid
    def update_vehicle(self, vid, data):
        fields=(clean_text(data.get('brand'),'Brand'),clean_text(data.get('model'),'Model'),clean_text(data.get('plate'),'License plate'),validate_year(data.get('year')),clean_text(data.get('fipe_code'),'FIPE code',False),validate_efficiency(data.get('city_efficiency_km_l'),'City fuel economy'),validate_efficiency(data.get('highway_efficiency_km_l'),'Highway fuel economy'),now(),vid)
        with self.connect() as db:
            if not db.execute("UPDATE vehicles SET brand=?,model=?,plate=?,year=?,fipe_code=?,city_efficiency_km_l=?,highway_efficiency_km_l=?,updated_at=? WHERE id=?",fields).rowcount: raise ValueError("Vehicle not found.")
    def delete_vehicle(self, vid, confirm):
        with self.connect() as db:
            row=db.execute("SELECT brand,model FROM vehicles WHERE id=?",(vid,)).fetchone()
            if not row: raise ValueError("Vehicle not found.")
            if confirm != f"{row['brand']} {row['model']}": raise ValueError("Vehicle confirmation does not match.")
            db.execute("DELETE FROM vehicles WHERE id=?",(vid,))
    def add_mileage(self, vid, mileage):
        if isinstance(mileage, bool) or isinstance(mileage, float) and not mileage.is_integer():
            raise ValueError("Mileage must be a non-negative integer.")
        try: mileage=int(mileage)
        except (ValueError,TypeError) as err: raise ValueError("Mileage must be a non-negative integer.") from err
        if mileage<0: raise ValueError("Mileage must be a non-negative integer.")
        recorded=datetime.now(UTC)
        requested_time=self._recorded_at_key(recorded.isoformat())
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM vehicles WHERE id=?",(vid,)).fetchone(): raise ValueError("Vehicle not found.")
            current=self._latest_mileage_from_db(db,vid)
            if current and requested_time < self._recorded_at_key(current['recorded_at']):
                raise ValueError("Mileage readings must be recorded in chronological order; backdated readings are not allowed.")
            if current and mileage<current['mileage']: raise ValueError(f"Mileage cannot be lower than the current reading ({current['mileage']} km).")
            db.execute("INSERT INTO vehicle_mileage(vehicle_id,mileage,recorded_at,created_at) VALUES(?,?,?,?)",(vid,mileage,recorded.isoformat(),now()))
            self.recalculate(db,vid)
        return mileage
    def delete_latest_mileage(self, vid):
        """Delete the newest odometer record and recalculate dependent state."""
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM vehicles WHERE id=?", (vid,)).fetchone():
                raise ValueError("Vehicle not found.")
            latest = self._latest_mileage_from_db(db, vid)
            if not latest:
                raise ValueError("This vehicle has no mileage readings.")
            deleted = dict(latest)
            db.execute("DELETE FROM vehicle_mileage WHERE id=?", (latest['id'],))
            previous = self._latest_mileage_from_db(db, vid)
            for row in db.execute("SELECT * FROM maintenance WHERE vehicle_id=?", (vid,)).fetchall():
                item = dict(row)
                interval = item['interval_mileage']
                previous_mileage = previous['mileage'] if previous else None
                if interval and item['last_completed_mileage'] == deleted['mileage']:
                    next_due = previous_mileage + interval if previous_mileage is not None else None
                    db.execute(
                        "UPDATE maintenance SET last_completed_mileage=?,next_due_mileage=? WHERE id=?",
                        (previous_mileage, next_due, item['id']),
                    )
                elif (
                    interval
                    and item['last_completed_at'] is None
                    and item['next_due_mileage'] is not None
                    and item['next_due_mileage'] - interval == deleted['mileage']
                ):
                    next_due = previous_mileage + interval if previous_mileage is not None else None
                    db.execute(
                        "UPDATE maintenance SET next_due_mileage=? WHERE id=?",
                        (next_due, item['id']),
                    )
            self.recalculate(db, vid)
        return deleted
    def recalculate(self, db, vid):
        from .models import maintenance_progress
        latest=self._latest_mileage_from_db(db,vid)
        for row in db.execute("SELECT * FROM maintenance WHERE vehicle_id=?",(vid,)).fetchall():
            item=dict(row)
            if item['interval_mileage'] and item['next_due_mileage'] is None and item['last_completed_mileage'] is None and latest:
                item['next_due_mileage']=latest['mileage']+item['interval_mileage']
                db.execute("UPDATE maintenance SET next_due_mileage=? WHERE id=?",(item['next_due_mileage'],item['id']))
            pct,required=maintenance_progress(item,latest['mileage'] if latest else None)
            db.execute("UPDATE maintenance SET percentage=?,required=?,updated_at=? WHERE id=?",(pct,int(required),now(),item['id']))
    def save_maintenance(self, data):
        vid=int(data['vehicle_id']); typ=clean_text(data.get('type'),'Maintenance type'); note=clean_text(data.get('note'),'Note',False)
        days=int(data['interval_days']) if data.get('interval_days') not in (None,'') else None; kms=int(data['interval_mileage']) if data.get('interval_mileage') not in (None,'') else None
        if days is None and kms is None: raise ValueError("Enter an interval in days, kilometers, or both.")
        if days is not None and days<=0 or kms is not None and kms<=0: raise ValueError("Maintenance intervals must be greater than zero.")
        mid=data.get('id'); stamp=now(); today=datetime.now().date()
        with self.connect() as db:
            vehicle=db.execute("SELECT 1 FROM vehicles WHERE id=?",(vid,)).fetchone()
            if not vehicle: raise ValueError("Vehicle not found.")
            current=self._latest_mileage_from_db(db,vid)
            if mid:
                old=db.execute("SELECT * FROM maintenance WHERE id=? AND vehicle_id=?",(mid,vid)).fetchone()
                if not old: raise ValueError("Maintenance record not found.")
                old=dict(old)
                if old['last_completed_at']:
                    baseline_date=datetime.fromisoformat(old['last_completed_at']).date()
                elif old['next_due_at'] and old['interval_days']:
                    baseline_date=date.fromisoformat(old['next_due_at'][:10])-timedelta(days=old['interval_days'])
                else:
                    baseline_date=datetime.fromisoformat(old['created_at']).date()
                if old['last_completed_mileage'] is not None:
                    baseline_mileage=old['last_completed_mileage']
                elif old['next_due_mileage'] is not None and old['interval_mileage']:
                    baseline_mileage=old['next_due_mileage']-old['interval_mileage']
                else:
                    baseline_mileage=current['mileage'] if current else None
                next_due_at=(baseline_date+timedelta(days=days)).isoformat() if days else None
                next_due_mileage=baseline_mileage+kms if baseline_mileage is not None and kms else None
                db.execute("UPDATE maintenance SET type=?,note=?,interval_days=?,interval_mileage=?,next_due_at=?,next_due_mileage=?,updated_at=? WHERE id=? AND vehicle_id=?",(typ,note,days,kms,next_due_at,next_due_mileage,stamp,mid,vid))
            else:
                next_due_at=(today+timedelta(days=days)).isoformat() if days else None
                next_due_mileage=current['mileage']+kms if current and kms else None
                db.execute("INSERT INTO maintenance(vehicle_id,type,note,interval_days,interval_mileage,next_due_at,next_due_mileage,percentage,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(vid,typ,note,days,kms,next_due_at,next_due_mileage,0,stamp,stamp))
            self.recalculate(db,vid)
    def complete_maintenance(self, mid):
        with self.connect() as db:
            row=db.execute("SELECT * FROM maintenance WHERE id=?",(mid,)).fetchone()
            if not row: raise ValueError("Maintenance record not found.")
            mileage=self._latest_mileage_from_db(db,row['vehicle_id']); stamp=now()
            completed_date=datetime.now().date().isoformat()
            db.execute(
                "INSERT INTO maintenance_history(vehicle_id,maintenance_id,name,completed_at,description,mileage,created_at) VALUES(?,?,?,?,?,?,?)",
                (row['vehicle_id'],mid,row['type'],completed_date,row['note'],mileage['mileage'] if mileage else None,stamp),
            )
            date_due=(datetime.now().date()).isoformat() if row['interval_days'] else None
            from datetime import timedelta
            if date_due: date_due=(datetime.now().date()+timedelta(days=row['interval_days'])).isoformat()
            km_due=mileage['mileage']+row['interval_mileage'] if mileage and row['interval_mileage'] else None
            db.execute("UPDATE maintenance SET last_completed_at=?,last_completed_mileage=?,next_due_at=?,next_due_mileage=?,percentage=0,required=0,updated_at=? WHERE id=?",(stamp,mileage['mileage'] if mileage else None,date_due,km_due,stamp,mid))
    def maintenance_history(self):
        return self.all("SELECT h.*,v.brand,v.model,v.plate FROM maintenance_history h JOIN vehicles v ON v.id=h.vehicle_id ORDER BY h.completed_at DESC,h.id DESC")
    def save_maintenance_history(self, data):
        vid=int(data['vehicle_id'])
        name=clean_text(data.get('name'),'Name')
        completed_at=date.fromisoformat(data.get('completed_at','')).isoformat()
        description=clean_text(data.get('description'),'Description',False)
        mileage=data.get('mileage')
        if mileage in (None,''):
            mileage=None
        else:
            if isinstance(mileage,bool) or isinstance(mileage,float) and not mileage.is_integer():
                raise ValueError("Mileage must be a non-negative integer.")
            try:
                mileage=int(mileage)
            except (ValueError,TypeError) as err:
                raise ValueError("Mileage must be a non-negative integer.") from err
            if mileage < 0:
                raise ValueError("Mileage must be a non-negative integer.")
        stamp=now()
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM vehicles WHERE id=?",(vid,)).fetchone():
                raise ValueError("Vehicle not found.")
            db.execute("INSERT INTO maintenance_history(vehicle_id,name,completed_at,description,mileage,created_at) VALUES(?,?,?,?,?,?)",(vid,name,completed_at,description,mileage,stamp))
    def tags(self): return self.all("SELECT t.*, (SELECT COUNT(*) FROM expense_tags et WHERE et.tag_id=t.id) usage_count FROM tags t ORDER BY name")
    def save_tag(self, data):
        name=clean_text(data.get('name'),'Tag name'); stamp=now()
        with self.connect() as db:
            if data.get('id'):
                if not db.execute("UPDATE tags SET name=?,updated_at=? WHERE id=?",(name,stamp,data['id'])).rowcount: raise ValueError("Tag not found.")
            else: db.execute("INSERT INTO tags(name,created_at,updated_at) VALUES(?,?,?)",(name,stamp,stamp))
    def delete_tag(self, tid):
        with self.connect() as db:
            try: db.execute("DELETE FROM tags WHERE id=?",(tid,))
            except sqlite3.IntegrityError as err: raise ValueError("A tag linked to expenses cannot be deleted.") from err
    def expenses(self, year=None, page=1, vehicle_id=None, tag_id=None):
        where=[]; params=[]
        if year: where.append("substr(e.expense_date,1,4)=?"); params.append(str(year))
        if vehicle_id: where.append("e.vehicle_id=?"); params.append(vehicle_id)
        if tag_id == "untagged": where.append("NOT EXISTS(SELECT 1 FROM expense_tags x WHERE x.expense_id=e.id)")
        elif tag_id: where.append("EXISTS(SELECT 1 FROM expense_tags x WHERE x.expense_id=e.id AND x.tag_id=?)"); params.append(tag_id)
        clause=' WHERE '+' AND '.join(where) if where else ''; count=self.one("SELECT COUNT(*) total FROM expenses e"+clause,params)['total']
        rows=self.all("SELECT e.*,v.brand,v.model,v.plate FROM expenses e JOIN vehicles v ON v.id=e.vehicle_id"+clause+" ORDER BY e.expense_date DESC,e.id DESC LIMIT 20 OFFSET ?",params+[(max(1,int(page))-1)*20])
        for row in rows: row['tags']=self.all("SELECT t.id,t.name FROM tags t JOIN expense_tags et ON et.tag_id=t.id WHERE et.expense_id=? ORDER BY t.name",(row['id'],))
        return {'items':rows,'total':count,'page':max(1,int(page)),'pages':(count+19)//20}
    def expense_summary_by_vehicle(self):
        """Return distinct totals and yearly/category breakdowns per vehicle."""
        from decimal import ROUND_HALF_UP
        summaries = {}
        def summary(vehicle_id):
            return summaries.setdefault(vehicle_id, {
                'total': Decimal(0), 'untagged_total': Decimal(0), 'categories': [],
                'expenses_by_year': {}, 'categories_by_year': {},
                'untagged_by_year': {},
            })

        for row in self.all("SELECT vehicle_id,expense_date,amount FROM expenses"):
            year = int(row['expense_date'][:4])
            item = summary(row['vehicle_id'])
            amount = Decimal(str(row['amount']))
            item['total'] += amount
            item['expenses_by_year'][year] = item['expenses_by_year'].get(year, Decimal(0)) + amount
        for row in self.all("""SELECT e.vehicle_id,e.expense_date,t.name,e.amount
            FROM expenses e JOIN expense_tags et ON et.expense_id=e.id
            JOIN tags t ON t.id=et.tag_id ORDER BY e.vehicle_id,t.name,e.expense_date"""):
            item = summary(row['vehicle_id'])
            amount = Decimal(str(row['amount']))
            year = int(row['expense_date'][:4])
            category = next((c for c in item['categories'] if c['tag'] == row['name']), None)
            if category is None:
                category = {'tag': row['name'], 'total': Decimal(0)}
                item['categories'].append(category)
            category['total'] += amount
            yearly = item['categories_by_year'].setdefault(row['name'], {})
            yearly[year] = yearly.get(year, Decimal(0)) + amount
        untagged = self.all("""SELECT e.vehicle_id,substr(e.expense_date,1,4) year,e.amount FROM expenses e
            WHERE NOT EXISTS (SELECT 1 FROM expense_tags et WHERE et.expense_id=e.id)
            ORDER BY e.vehicle_id,e.expense_date""")
        for row in untagged:
            item = summary(row['vehicle_id'])
            amount = Decimal(str(row['amount']))
            year = int(row['year'])
            item['untagged_total'] += amount
            item['untagged_by_year'][year] = item['untagged_by_year'].get(year, Decimal(0)) + amount
        for item in summaries.values():
            item['categories'].sort(key=lambda row: (-row['total'], row['tag']))
            denominator = sum((row['total'] for row in item['categories']), Decimal(0))
            item['tagged_total'] = float(denominator.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
            item['total'] = float(item['total'].quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
            item['untagged_total'] = float(item['untagged_total'].quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
            item['years'] = sorted(item['expenses_by_year'])
            item['expenses_by_year'] = [
                {'year': year, 'total': float(total.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))}
                for year, total in sorted(item['expenses_by_year'].items())
            ]
            item['untagged_by_year'] = [
                {'year': year, 'total': float(total.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))}
                for year, total in sorted(item['untagged_by_year'].items())
            ]
            for row in item['categories']:
                row['percentage'] = float((row['total'] / denominator * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)) if denominator else 0
                row['total'] = float(row['total'].quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
            item['categories_by_year'] = [
                {
                    'tag': tag,
                    'total': float(sum(years.values(), Decimal(0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)),
                    'by_year': {
                        str(year): float(total.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
                        for year, total in sorted(years.items())
                    },
                }
                for tag, years in sorted(item['categories_by_year'].items())
            ]
        return summaries
    def expense_totals_since_by_vehicle(self, start_date):
        """Return distinct expense totals per vehicle from an inclusive date."""
        totals = {}
        for row in self.all("SELECT vehicle_id,amount FROM expenses WHERE expense_date>=?", (start_date,)):
            totals[row['vehicle_id']] = totals.get(row['vehicle_id'], Decimal(0)) + Decimal(str(row['amount']))
        return {vehicle_id: float(total.quantize(Decimal('0.01'))) for vehicle_id, total in totals.items()}
    def save_expense(self,data):
        vid=int(data['vehicle_id']); value,day,desc,url=validate_expense(data.get('amount'),data.get('expense_date'),data.get('description'),data.get('reference_url')); tags=list(dict.fromkeys(int(x) for x in data.get('tag_ids',[]))); stamp=now()
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM vehicles WHERE id=?",(vid,)).fetchone(): raise ValueError("Vehicle not found.")
            existing=db.execute("SELECT id FROM expenses WHERE id=?",(data.get('id'),)).fetchone() if data.get('id') else None
            if data.get('id') and not existing: raise ValueError("Expense not found.")
            for tid in tags:
                if not db.execute("SELECT 1 FROM tags WHERE id=?",(tid,)).fetchone(): raise ValueError("Tag not found.")
            conflict=db.execute(
                "SELECT id FROM expenses WHERE vehicle_id=? AND expense_date=? AND amount=? AND id!=COALESCE(?,0)",
                (vid,day,str(value),data.get('id')),
            ).fetchone()
            if conflict:
                raise ValueError("An expense with the same vehicle, date, and amount already exists.")
            if data.get('id'):
                eid=int(data['id']); db.execute("UPDATE expenses SET vehicle_id=?,expense_date=?,amount=?,description=?,reference_url=?,updated_at=? WHERE id=?",(vid,day,str(value),desc,url,stamp,eid)); db.execute("DELETE FROM expense_tags WHERE expense_id=?",(eid,))
            else:
                eid=db.execute("INSERT INTO expenses(vehicle_id,expense_date,amount,description,reference_url,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",(vid,day,str(value),desc,url,stamp,stamp)).lastrowid
            db.executemany("INSERT INTO expense_tags(expense_id,tag_id) VALUES(?,?)",[(eid,t) for t in tags])
    def delete_expense(self,eid):
        with self.connect() as db: db.execute("DELETE FROM expenses WHERE id=?",(eid,))
    def maintenance(self):
        return self.all("SELECT m.*,v.brand,v.model,v.plate FROM maintenance m JOIN vehicles v ON v.id=m.vehicle_id ORDER BY v.brand,v.model,m.type")
