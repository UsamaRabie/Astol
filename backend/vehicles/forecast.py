"""
توقع مصاريف واحتياجات الفترة القادمة (الشهر القادم افتراضياً) لكل مركبة.

The forecast is computed entirely from the data the system already holds:
fuel fills, odometer readings, completed trips, maintenance history, part
replacement intervals, document expiry dates and open alerts.

It is a pure read: nothing here writes to the database, and nothing calls an
external model, so it works on a machine with no AI key at all.

Where the recorded data cannot support a number, the item is reported as a
need without a cost ("غير مقدر") instead of an invented price.
"""

from datetime import datetime, time, timedelta
from statistics import median

from django.utils import timezone

from fuel.models import FuelRecord, FuelType
from maintenance.models import MaintenanceRecord, MaintenanceType
from notifications.models import VehicleAlert
from parts.models import PartMovement, VehiclePart
from work_permits.models import WorkPermit

from .models import Vehicle

# ---------------------------------------------------------------------------
# Tuning constants
# ---------------------------------------------------------------------------

#: Window of history used to estimate how much a vehicle moves.
HISTORY_DAYS = 180

#: A single observation interval longer than this is treated as a data entry
#: mistake (a mistyped odometer) instead of real driving.
MAX_SEGMENT_KM = 2000.0

#: No vehicle in a fleet averages more than this over a full day. Anything
#: above it comes from an odometer jump, not from driving.
MAX_DAILY_KM = 700.0

#: Fallback consumption (L/100km) when neither the vehicle nor the fleet has
#: enough fuel history. Used only when the reason is shown to the user.
DEFAULT_CONSUMPTION = {
    'بنزين 91': 10.0,
    'بنزين 95': 10.0,
    'بنزين 98 سوبر': 10.0,
    'بنزين 100': 10.0,
    'ديزل': 30.0,
    'كهربائي': 18.0,
    'غاز طبيعي مضغوط (CNG)': 8.0,
    'هجين': 6.0,
}

FUEL_TYPE_LABELS = {
    'GASOLINE_91': 'بنزين 91',
    'GASOLINE_95': 'بنزين 95',
    'DIESEL': 'ديزل',
    'ELECTRIC': 'كهربائي',
    'HYBRID': 'هجين',
}

#: A fleet-wide part price is only an estimate once at least this many
#: replacements of that part were recorded with a cost.
MIN_PART_COST_SAMPLES = 2

#: A single part costing more than this many times a whole maintenance job is
#: treated as a data entry mistake instead of a price.
MAX_PART_COST_FACTOR = 3.0
MIN_PART_COST_CEILING = 500.0

DEFAULT_FUEL_PRICE = 2.18
DEFAULT_CURRENCY = 'ر.س'

CONFIDENCE_LABELS = {
    'high': 'عالية',
    'medium': 'متوسطة',
    'low': 'منخفضة',
    'none': 'لا توجد بيانات',
}


def _round(value, digits=2):
    if value is None:
        return None
    return round(float(value), digits)


def _days(start, end):
    return (end - start).total_seconds() / 86400.0


def _fuel_label(raw):
    """Normalises a stored fuel type ('GASOLINE_91' or 'بنزين 91') to its label."""
    if not raw:
        return ''
    return FUEL_TYPE_LABELS.get(raw, raw)


def _basis(odometer, reference):
    """The reading a due distance was measured from, when it is not the current
    one (an odometer jump pushed the current reading onto another scale)."""
    if reference is None or reference == odometer.current:
        return None
    return reference


class FleetContext:
    """
    Fleet-wide reference values used as a fallback when one vehicle does not
    have enough history on its own. Built once and shared by every vehicle in
    the fleet forecast so the numbers stay consistent.
    """

    def __init__(self, today=None, history_days=HISTORY_DAYS):
        self.today = today or timezone.localdate()
        self.since = self.today - timedelta(days=history_days)
        self.km_per_day = {}          # vehicle_id -> km/day
        self.consumption = {}         # fuel label -> [L/100km, ...]
        self.part_cost = {}           # part_id -> median recorded cost
        self.maintenance_type_cost = {}  # maintenance_type_id -> median cost
        self.maintenance_cost_median = None  # median of every recorded maintenance cost
        self.currency = DEFAULT_CURRENCY
        self._load()

    # -- loading -----------------------------------------------------------
    def _load(self):
        vehicles = list(Vehicle.objects.filter(is_deleted=False))

        for vehicle in vehicles:
            stats = _driving_stats(vehicle, self.today, self.since)
            if stats['km_per_day'] is not None:
                self.km_per_day[vehicle.id] = stats['km_per_day']

        for vehicle in vehicles:
            label = _fuel_label(vehicle.fuel_type)
            samples = _consumption_samples(vehicle)
            if samples:
                self.consumption.setdefault(label, []).extend(samples)

        for movement in PartMovement.objects.filter(cost__gt=0).values('part_id', 'cost'):
            self.part_cost.setdefault(movement['part_id'], []).append(float(movement['cost']))

        for record in MaintenanceRecord.objects.filter(is_deleted=False, cost__gt=0).values(
            'maintenance_type_id', 'cost'
        ):
            self.maintenance_type_cost.setdefault(record['maintenance_type_id'], []).append(
                float(record['cost'])
            )

        maintenance_costs = [
            float(c) for c in MaintenanceRecord.objects.filter(is_deleted=False, cost__gt=0).values_list('cost', flat=True)
        ]
        self.maintenance_cost_median = median(maintenance_costs) if maintenance_costs else None

        currency = (
            FuelType.objects.exclude(currency='')
            .values_list('currency', flat=True)
            .first()
        )
        if currency:
            self.currency = currency

    # -- fallbacks ---------------------------------------------------------
    def fleet_km_per_day(self, exclude_vehicle_id=None):
        values = [v for vid, v in self.km_per_day.items() if vid != exclude_vehicle_id]
        return median(values) if values else None

    def fleet_consumption(self, fuel_label):
        values = self.consumption.get(fuel_label)
        return median(values) if values else None

    def part_cost_estimate(self, part_id):
        """Fleet prior for a part: needs at least two recorded replacements to be an estimate."""
        values = self.part_cost.get(part_id)
        if values and len(values) >= MIN_PART_COST_SAMPLES:
            return median(values)
        return None

    def part_cost_ceiling(self):
        """
        A part that costs several times a whole maintenance job is a data entry
        mistake, not a price. The ceiling comes from the recorded maintenance
        costs themselves so it needs no hard-coded prices.
        """
        if self.maintenance_cost_median is None:
            return None
        return max(MIN_PART_COST_CEILING, self.maintenance_cost_median * MAX_PART_COST_FACTOR)

    def maintenance_cost_estimate(self, maintenance_type_id):
        values = self.maintenance_type_cost.get(maintenance_type_id)
        return median(values) if values else None


# ---------------------------------------------------------------------------
# Raw measurements
# ---------------------------------------------------------------------------

def _pool_events(events):
    """
    Turns a sorted (datetime, odometer) series into a pooled km/day figure.

    Every interval contributes its distance and its elapsed days; the result is
    total distance / total days, so one short interval cannot outweigh a long
    one. Intervals that are physically impossible are dropped and counted.
    """
    total_km = 0.0
    total_days = 0.0
    segments = 0
    rejected = 0
    for (start_dt, start_km), (end_dt, end_km) in zip(events, events[1:]):
        km = end_km - start_km
        days = _days(start_dt, end_dt)
        if km <= 0:
            continue
        # A jump this large in one interval is a mistyped odometer, not driving,
        # so it is dropped and mentioned to the user instead of skewing the rate.
        if km > MAX_SEGMENT_KM or (days >= 1 and (km / days) > MAX_DAILY_KM):
            rejected += 1
            continue
        if days < 1:
            continue
        total_km += km
        total_days += days
        segments += 1

    return {
        'total_km': total_km,
        'total_days': total_days,
        'segments': segments,
        'rejected': rejected,
    }


def _driving_stats(vehicle, today, since):
    """
    How much the vehicle moves per day.

    The sources are layered, never mixed: the odometer is the instrument, so its
    readings win. Fuel fills and completed trips only stand in when the odometer
    series is too short, because their distance is already inside the odometer
    interval that contains it and adding both would count the same kilometres
    twice.
    """
    readings = [
        (row['date_time'], int(row['reading']))
        for row in vehicle.odometer_readings.values('reading', 'date_time')
        if row['date_time'] and row['date_time'].date() >= since
    ]
    readings.sort(key=lambda e: e[0])

    source = 'odometer'
    pooled = _pool_events(readings)

    if pooled['segments'] == 0:
        fills = [
            (timezone.make_aware(datetime.combine(row['date'], time.min)), int(row['odometer']))
            for row in vehicle.fuel_records.filter(is_deleted=False).values('date', 'odometer')
            if row['odometer'] and row['date'] >= since
        ]
        fills.sort(key=lambda e: e[0])
        source = 'fuel'
        pooled = _pool_events(fills)

    if pooled['segments'] == 0:
        trips = []
        for permit in vehicle.work_permits.filter(
            is_deleted=False, status=WorkPermit.Status.COMPLETED, distance_traveled__gt=0
        ).values('departure_date', 'return_date', 'distance_traveled'):
            if permit['departure_date'] < since:
                continue
            km = float(permit['distance_traveled'])
            days = max(
                1.0,
                float(((permit['return_date'] or permit['departure_date']) - permit['departure_date']).days),
            )
            if km > MAX_SEGMENT_KM or (km / days) > MAX_DAILY_KM:
                pooled['rejected'] += 1
                continue
            pooled['total_km'] += km
            pooled['total_days'] += days
            pooled['segments'] += 1
        source = 'trips'

    if pooled['segments'] == 0 or pooled['total_days'] <= 0:
        return {
            'km_per_day': None, 'observed_km': 0, 'observed_days': 0,
            'segments': 0, 'rejected_segments': pooled['rejected'], 'source': None,
        }

    return {
        'km_per_day': pooled['total_km'] / pooled['total_days'],
        'observed_km': int(round(pooled['total_km'])),
        'observed_days': int(round(pooled['total_days'])),
        'segments': pooled['segments'],
        'rejected_segments': pooled['rejected'],
        'source': source,
    }


def _is_implausible_interval(start_dt, start_km, end_dt, end_km):
    """A jump no vehicle could drive: too far for one interval, too fast per day,
    or an odometer that runs backwards."""
    km = end_km - start_km
    days = _days(start_dt, end_dt)
    if km < 0:
        return True
    return km > MAX_SEGMENT_KM or (days >= 1 and (km / days) > MAX_DAILY_KM)


class OdometerTrust:
    """
    What the odometer series can be trusted for.

    A reading that jumps by more than a vehicle can drive splits the series into
    two scales: the readings recorded before the jump and the ones recorded
    after it. Subtracting one scale from the other is what produces numbers like
    "متأخرة 115,350 كم", so a distance due is measured on the scale of the record
    it belongs to instead:

    * a record made before the jump is measured from the last trustworthy
      reading, i.e. the newest one still on the old scale;
    * a record made after the jump is measured from the current reading;
    * when neither scale can answer, the distance is left unmeasured instead of
      guessed.
    """

    def __init__(self, vehicle):
        readings = sorted(
            (row['date_time'], int(row['reading']))
            for row in vehicle.odometer_readings.values('reading', 'date_time')
            if row['date_time'] is not None
        )
        self.current = readings[-1][1] if readings else int(vehicle.current_odometer or 0)
        self.current_at = readings[-1][0] if readings else None
        self.trusted = self.current
        self.trusted_at = self.current_at
        self.jump = None

        # The newest interval no vehicle could have driven. Earlier ones are
        # already handled by the driving rate, which drops every bad interval.
        break_at = None
        for index in range(len(readings) - 1):
            if _is_implausible_interval(*readings[index], *readings[index + 1]):
                break_at = index
        if break_at is None:
            return

        before_dt, before_km = readings[break_at]
        after_dt, after_km = readings[break_at + 1]
        rising = after_km > before_km

        # A jump that was corrected later (the series came back to the old
        # scale) was a single mistyped reading, and the newest reading is the
        # trustworthy one again.
        if rising and any(
            km <= before_km + MAX_SEGMENT_KM for _, km in readings[break_at + 1:]
        ):
            return

        self.jump = {
            'from': before_km,
            'to': after_km,
            'delta': after_km - before_km,
            'at': after_dt,
            'days': round(_days(before_dt, after_dt), 3),
            'direction': 'up' if rising else 'down',
        }
        if rising:
            self.trusted = before_km
            self.trusted_at = before_dt
        else:
            self.trusted = self.current
            self.trusted_at = self.current_at

    @property
    def reliable(self):
        return self.jump is None

    def reference_odometer(self, baseline_km):
        """
        The reading a due distance recorded at ``baseline_km`` is measured
        against, or None when the two are on different scales and no honest
        distance can be computed.
        """
        if self.jump is None:
            return self.current
        if baseline_km is None:
            return self.trusted
        if self.jump['direction'] == 'up':
            if baseline_km >= self.jump['to']:
                return self.current
            if baseline_km <= self.jump['from']:
                return self.trusted
            return None
        # The odometer was reset downwards: only records made after the reset
        # can be measured from the current reading.
        if baseline_km <= self.jump['to']:
            return self.current
        return None

    def note(self):
        """One sentence for the card, or None when the series is clean."""
        if self.jump is None:
            return None
        jump = self.jump
        if jump['direction'] == 'up':
            return (
                f"قفزة {jump['delta']:,} كم من {jump['from']:,} لـ{jump['to']:,} كم في نفس اليوم، "
                f"فاتستبعدت من معدل التحرك. استحقاق المسافة محسوب على آخر قراءة موثوقة قبلها "
                f"({self.trusted:,} كم) مش على القراءة القافزة. راجع سجل العداد لو القراءة مسجلة غلط."
            )
        return (
            f"قراءة العداد رجعت لرقم أقل ({jump['from']:,} → {jump['to']:,} كم)، "
            f"فمش ممكن قياس استحقاق المسافة للبنود المسجلة قبلها."
        )


def _consumption_samples(vehicle):
    """
    Litres per 100 km, measured between two consecutive fuel fills: the fuel
    put in at the second fill is what the distance since the first fill burned.
    """
    records = list(
        vehicle.fuel_records.filter(is_deleted=False)
        .order_by('date', 'odometer')
        .values('date', 'odometer', 'quantity')
    )
    samples = []
    for prev, cur in zip(records, records[1:]):
        distance = float(cur['odometer'] - prev['odometer'])
        litres = float(cur['quantity'] or 0)
        if distance <= 0 or distance > MAX_SEGMENT_KM or litres <= 0:
            continue
        value = litres / distance * 100.0
        if 1.0 <= value <= 120.0:
            samples.append(value)
    return samples


def _confidence(segments, observed_days):
    if segments >= 3 and observed_days >= 30:
        return 'high'
    if segments >= 1 and observed_days >= 7:
        return 'medium'
    if segments >= 1:
        return 'low'
    return 'none'


def _price_for(vehicle, ctx):
    label = _fuel_label(vehicle.fuel_type)
    fuel_type = FuelType.objects.filter(name=label).first()
    if fuel_type is None:
        # Tolerate a stored choice value ('DIESEL') instead of a label.
        for candidate in FuelType.objects.all():
            if candidate.name == FUEL_TYPE_LABELS.get(vehicle.fuel_type):
                fuel_type = candidate
                break
    if fuel_type is not None:
        return float(fuel_type.price_per_liter), 'fuel_type', fuel_type.currency or ctx.currency

    last_record = (
        vehicle.fuel_records.filter(is_deleted=False).order_by('-date', '-id').first()
    )
    if last_record and last_record.price_per_unit:
        return float(last_record.price_per_unit), 'history', ctx.currency

    return DEFAULT_FUEL_PRICE, 'default', ctx.currency


# ---------------------------------------------------------------------------
# Per-vehicle forecast
# ---------------------------------------------------------------------------

def vehicle_forecast(vehicle, ctx=None, days=30):
    ctx = ctx or FleetContext()
    today = ctx.today
    end_date = today + timedelta(days=days)
    currency = ctx.currency

    notes = []
    items = []

    # 1) Driving rate -------------------------------------------------------
    odometer = OdometerTrust(vehicle)
    stats = _driving_stats(vehicle, today, ctx.since)
    km_per_day = stats['km_per_day']
    driving_basis = 'vehicle'
    if km_per_day is None:
        km_per_day = ctx.fleet_km_per_day(exclude_vehicle_id=vehicle.id)
        driving_basis = 'fleet' if km_per_day is not None else 'none'
    if km_per_day is None:
        km_per_day = 0.0

    projected_km = int(round(km_per_day * days))
    confidence = _confidence(stats['segments'], stats['observed_days'])
    if driving_basis == 'fleet':
        confidence = 'low'
    elif driving_basis == 'none':
        confidence = 'none'

    if driving_basis == 'vehicle':
        source_label = {
            'odometer': 'قراءات العداد',
            'fuel': 'سجل التعبئة',
            'trips': 'الرحلات المكتملة',
        }.get(stats['source'], 'بيانات التحرك')
        periods = 'فترة' if stats['segments'] == 1 else 'فترات'
        driving_note = (
            f"{stats['observed_km']:,} كم في {stats['observed_days']} يوم "
            f"من {stats['segments']} {periods} مسجلة ({source_label})"
        )
    elif driving_basis == 'fleet':
        driving_note = "لا يوجد سجل تحرك كافٍ لهذه المركبة، استُخدم متوسط الأسطول"
        notes.append("مفيش سجل تحرك كافٍ للمركبة دي، معدل التحرك مأخوذ من متوسط الأسطول.")
    else:
        driving_note = "لا توجد أي بيانات تحرك مسجلة"
        notes.append("مفيش أي قراءات عداد أو رحلات مسجلة، فمفيش معدل تحرك ولا توقع وقود.")

    if odometer.reliable and stats['rejected_segments']:
        notes.append(
            f"اتستبعدت {stats['rejected_segments']} فترة من حساب معدل التحرك لأن المسافة بين قراءتين "
            f"غير منطقية (أكثر من {int(MAX_SEGMENT_KM):,} كم في فترة واحدة). لو ده قفزة في قراءة العداد، "
            f"فاستحقاق القطع بالكيلومتر ممكن يكون مبالغ فيه."
        )

    # 2) Fuel ---------------------------------------------------------------
    samples = _consumption_samples(vehicle)
    if samples:
        consumption = median(samples)
        consumption_basis = 'vehicle'
    else:
        consumption = ctx.fleet_consumption(_fuel_label(vehicle.fuel_type))
        consumption_basis = 'fleet' if consumption is not None else 'default'
        if consumption is None:
            consumption = DEFAULT_CONSUMPTION.get(_fuel_label(vehicle.fuel_type), 10.0)
            notes.append("مفيش سجل تعبئة كافٍ لحساب استهلاك الوقود، استُخدم معدل استهلاك افتراضي لنوع الوقود.")
        else:
            notes.append("مفيش سجل تعبئة كافٍ لهذه المركبة، استهلاك الوقود مأخوذ من متوسط الأسطول.")

    price_per_liter, price_basis, currency = _price_for(vehicle, ctx)
    litres = projected_km * consumption / 100.0
    fuel_cost = litres * price_per_liter

    items.append({
        'kind': 'fuel',
        'label': 'وقود',
        'detail': (
            f"{projected_km:,} كم متوقعة × {consumption:.1f} لتر/100كم × "
            f"{price_per_liter:.2f} {currency}/لتر"
        ),
        'quantity': _round(litres, 1),
        'unit': 'لتر',
        'amount': _round(fuel_cost),
        'status': 'due',
    })

    # 3) Periodic maintenance due inside the period -------------------------
    maintenance_due = []
    maintenance_cost_total = 0.0
    maintenance_unpriced = 0

    for mtype in MaintenanceType.objects.filter(is_periodic=True):
        last = (
            vehicle.maintenance_records.filter(
                is_deleted=False,
                maintenance_type=mtype,
                status=MaintenanceRecord.Status.COMPLETED,
            )
            .order_by('-maintenance_date', '-odometer')
            .first()
        )
        if last is None:
            continue

        due_km = (
            last.odometer + mtype.recommended_km
            if (mtype.recommended_km and last.odometer is not None)
            else None
        )
        due_date = (
            last.maintenance_date + timedelta(days=mtype.recommended_days)
            if mtype.recommended_days
            else None
        )
        # A due distance is only measured against a reading on the same odometer
        # scale as the record it comes from; after an implausible jump that is
        # the last trustworthy reading, not the jumped one.
        reference = odometer.reference_odometer(last.odometer) if due_km is not None else None
        remaining_km = due_km - reference if (due_km is not None and reference is not None) else None
        remaining_days = (due_date - today).days if due_date is not None else None

        km_due = remaining_km is not None and remaining_km <= projected_km
        date_due = remaining_days is not None and remaining_days <= days
        if not (km_due or date_due):
            continue

        estimate = _maintenance_cost(vehicle, mtype, ctx)
        status = 'overdue' if (remaining_km is not None and remaining_km <= 0) or (
            remaining_days is not None and remaining_days <= 0
        ) else 'due'

        reasons = []
        if due_km is not None and remaining_km is None:
            reasons.append('المسافة مش محسوبة')
        elif remaining_km is not None:
            reasons.append(f"باقي {remaining_km:,} كم" if remaining_km >= 0 else f"متأخرة {abs(remaining_km):,} كم")
        if remaining_days is not None:
            reasons.append(f"باقي {remaining_days} يوم" if remaining_days >= 0 else f"متأخرة {abs(remaining_days)} يوم")

        entry = {
            'kind': 'maintenance',
            'label': mtype.name,
            'detail': ' / '.join(reasons),
            'due_in_km': remaining_km,
            'due_in_days': remaining_days,
            'odometer_basis': _basis(odometer, reference),
            'amount': _round(estimate),
            'status': status,
        }
        maintenance_due.append(entry)
        items.append(entry)
        if estimate is None:
            maintenance_unpriced += 1
        else:
            maintenance_cost_total += estimate

    # 4) Parts due inside the period ----------------------------------------
    parts_due = []
    parts_cost_total = 0.0
    parts_unpriced = 0

    for vehicle_part in vehicle.parts.select_related('part'):
        reference = odometer.reference_odometer(vehicle_part.installation_odometer)
        remaining_km = (
            vehicle_part.next_replacement_km - reference if reference is not None else None
        )
        remaining_days = (vehicle_part.next_replacement_date - today).days
        km_due = remaining_km is not None and remaining_km <= projected_km
        date_due = remaining_days <= days
        if not (km_due or date_due):
            continue

        estimate = _part_cost(vehicle, vehicle_part, ctx)
        status = (
            'overdue'
            if (remaining_km is not None and remaining_km <= 0) or remaining_days <= 0
            else 'due'
        )
        reasons = []
        if remaining_km is None:
            reasons.append('المسافة مش محسوبة')
        elif remaining_km <= 0:
            reasons.append(f"متأخرة {abs(remaining_km):,} كم")
        else:
            reasons.append(f"باقي {remaining_km:,} كم")
        if remaining_days <= 0:
            reasons.append(f"متأخرة {abs(remaining_days)} يوم")
        else:
            reasons.append(f"باقي {remaining_days} يوم")

        entry = {
            'kind': 'part',
            'label': vehicle_part.part.name,
            'detail': ' / '.join(reasons),
            'due_in_km': remaining_km,
            'due_in_days': remaining_days,
            'odometer_basis': _basis(odometer, reference),
            'amount': _round(estimate),
            'status': status,
        }
        parts_due.append(entry)
        items.append(entry)
        if estimate is None:
            parts_unpriced += 1
        else:
            parts_cost_total += estimate

    # 5) Unscheduled repairs reserve ----------------------------------------
    year_ago = today - timedelta(days=365)
    unscheduled = MaintenanceRecord.objects.filter(
        is_deleted=False,
        vehicle=vehicle,
        maintenance_type__is_periodic=False,
        maintenance_date__gte=year_ago,
        cost__gt=0,
    )
    unscheduled_total = sum(float(r.cost) for r in unscheduled)
    repairs_monthly = unscheduled_total / 12.0 if unscheduled_total else 0.0
    if unscheduled_total:
        items.append({
            'kind': 'repairs',
            'label': 'احتياطي إصلاحات غير مجدولة',
            'detail': f"متوسط شهري من {unscheduled.count()} عملية إصلاح في آخر 12 شهر",
            'amount': _round(repairs_monthly),
            'status': 'reserve',
        })

    # 6) Documents and licences due -----------------------------------------
    documents_due = []
    document_labels = [
        ('استمارة المركبة', vehicle.registration_expiry_date),
        ('وثيقة التأمين', vehicle.insurance_expiry_date),
        ('الفحص الدوري', vehicle.periodic_inspection_expiry_date),
    ]
    for doc in vehicle.documents.all():
        document_labels.append((doc.get_doc_type_display(), doc.expiry_date))

    earliest = {}
    for label, expiry in document_labels:
        if not expiry:
            continue
        if label not in earliest or expiry < earliest[label]:
            earliest[label] = expiry

    for label, expiry in earliest.items():
        remaining_days = (expiry - today).days
        if remaining_days > days:
            continue
        entry = {
            'kind': 'document',
            'label': label,
            'detail': f"متأخرة {abs(remaining_days)} يوم" if remaining_days < 0 else f"باقي {remaining_days} يوم",
            'due_in_days': remaining_days,
            'expiry_date': expiry.isoformat(),
            'amount': None,
            'status': 'overdue' if remaining_days < 0 else 'due',
        }
        documents_due.append(entry)
        items.append(entry)

    # 7) Totals -------------------------------------------------------------
    unpriced_items = maintenance_unpriced + parts_unpriced + len(documents_due)
    total = fuel_cost + maintenance_cost_total + parts_cost_total + repairs_monthly

    if parts_unpriced:
        notes.append(
            f"{parts_unpriced} قطعة مستحقة من غير تكلفة مقدرة: مفيش تكلفة استبدال مسجلة ليها في النظام."
        )
    if documents_due:
        notes.append("تجديد الوثائق مستحق لكن تكلفته مش مسجلة في النظام، فمش محسوبة في الإجمالي.")

    open_alerts = VehicleAlert.objects.filter(vehicle=vehicle, is_resolved=False).count()

    return {
        'vehicle_id': vehicle.id,
        'internal_fleet_number': vehicle.internal_fleet_number,
        'plate_number': vehicle.plate_number,
        'make': vehicle.make,
        'model': vehicle.model,
        'status': vehicle.status,
        'status_display': vehicle.get_status_display(),
        'current_odometer': vehicle.current_odometer,
        'odometer': {
            'current': odometer.current,
            'reliable': odometer.reliable,
            'note': odometer.note(),
            'trusted': odometer.trusted,
            'trusted_at': odometer.trusted_at.isoformat() if odometer.trusted_at else None,
            'latest_at': odometer.current_at.isoformat() if odometer.current_at else None,
            'jump': (
                {
                    'from': odometer.jump['from'],
                    'to': odometer.jump['to'],
                    'delta': odometer.jump['delta'],
                    'direction': odometer.jump['direction'],
                    'at': odometer.jump['at'].isoformat(),
                }
                if odometer.jump
                else None
            ),
        },
        'period': {
            'days': days,
            'start': today.isoformat(),
            'end': end_date.isoformat(),
        },
        'currency': currency,
        'driving': {
            'km_per_day': _round(km_per_day, 1),
            'projected_km': projected_km,
            'basis': driving_basis,
            'basis_note': driving_note,
            'confidence': confidence,
            'confidence_label': CONFIDENCE_LABELS.get(confidence, ''),
            'observed_km': stats['observed_km'],
            'observed_days': stats['observed_days'],
            'segments': stats['segments'],
        },
        'fuel': {
            'consumption_l_per_100km': _round(consumption, 1),
            'consumption_basis': consumption_basis,
            'liters': _round(litres, 1),
            'price_per_liter': _round(price_per_liter),
            'price_basis': price_basis,
            'cost': _round(fuel_cost),
        },
        'maintenance': {
            'due': maintenance_due,
            'cost': _round(maintenance_cost_total),
            'unpriced': maintenance_unpriced,
        },
        'parts': {
            'due': parts_due,
            'cost': _round(parts_cost_total),
            'unpriced': parts_unpriced,
        },
        'repairs': {
            'monthly_average': _round(repairs_monthly),
            'records_last_year': unscheduled.count(),
        },
        'documents': {
            'due': documents_due,
        },
        'items': items,
        'total': _round(total),
        'unpriced_items': unpriced_items,
        'open_alerts': open_alerts,
        'notes': notes,
        'generated_at': timezone.now().isoformat(),
    }


def _maintenance_cost(vehicle, mtype, ctx):
    own = [
        float(r.cost)
        for r in vehicle.maintenance_records.filter(
            is_deleted=False, maintenance_type=mtype, cost__gt=0
        )
    ]
    if own:
        return median(own)
    return ctx.maintenance_cost_estimate(mtype.id)


def _part_cost(vehicle, vehicle_part, ctx):
    own = [
        float(m.cost)
        for m in PartMovement.objects.filter(
            vehicle=vehicle, part=vehicle_part.part, cost__gt=0
        )
    ]
    candidate = own[-1] if own else ctx.part_cost_estimate(vehicle_part.part_id)
    if candidate is None:
        return None

    ceiling = ctx.part_cost_ceiling()
    if ceiling is not None and candidate > ceiling:
        # e.g. a 15,000 ر.س oil filter: recorded, but not a believable price.
        return None
    return candidate


# ---------------------------------------------------------------------------
# Fleet-wide forecast
# ---------------------------------------------------------------------------

def fleet_forecast(days=30):
    ctx = FleetContext()
    vehicles = (
        Vehicle.objects.filter(is_deleted=False)
        .select_related('vehicle_type')
        .order_by('internal_fleet_number')
    )

    rows = []
    totals = {'fuel': 0.0, 'maintenance': 0.0, 'parts': 0.0, 'repairs': 0.0}
    unpriced_items = 0
    vehicles_with_needs = 0
    due_items = 0
    documents_due = 0
    projected_km_total = 0
    unreliable_odometer = 0

    for vehicle in vehicles:
        data = vehicle_forecast(vehicle, ctx=ctx, days=days)
        totals['fuel'] += data['fuel']['cost'] or 0
        totals['maintenance'] += data['maintenance']['cost'] or 0
        totals['parts'] += data['parts']['cost'] or 0
        totals['repairs'] += data['repairs']['monthly_average'] or 0
        unpriced_items += data['unpriced_items']
        projected_km_total += data['driving']['projected_km']
        due = data['maintenance']['due'] + data['parts']['due']
        due_items += len(due)
        documents_due += len(data['documents']['due'])
        if due or data['documents']['due']:
            vehicles_with_needs += 1
        if not data['odometer']['reliable']:
            unreliable_odometer += 1

        rows.append({
            'vehicle_id': data['vehicle_id'],
            'internal_fleet_number': data['internal_fleet_number'],
            'plate_number': data['plate_number'],
            'make_model': f"{data['make']} {data['model']}",
            'status': data['status'],
            'status_display': data['status_display'],
            'km_per_day': data['driving']['km_per_day'],
            'projected_km': data['driving']['projected_km'],
            'confidence': data['driving']['confidence'],
            'fuel_cost': data['fuel']['cost'],
            'maintenance_cost': data['maintenance']['cost'],
            'parts_cost': data['parts']['cost'],
            'repairs_cost': data['repairs']['monthly_average'],
            'total': data['total'],
            'unpriced_items': data['unpriced_items'],
            'due_items': len(due),
            'documents_due': len(data['documents']['due']),
            'odometer_reliable': data['odometer']['reliable'],
        })

    rows.sort(key=lambda r: r['total'], reverse=True)
    grand_total = sum(totals.values())

    return {
        'period': {
            'days': days,
            'start': ctx.today.isoformat(),
            'end': (ctx.today + timedelta(days=days)).isoformat(),
        },
        'currency': ctx.currency,
        'totals': {
            'fuel': _round(totals['fuel']),
            'maintenance': _round(totals['maintenance']),
            'parts': _round(totals['parts']),
            'repairs': _round(totals['repairs']),
            'total': _round(grand_total),
            'vehicles': len(rows),
            'vehicles_with_needs': vehicles_with_needs,
            'due_items': due_items,
            'documents_due': documents_due,
            'unpriced_items': unpriced_items,
            'projected_km': projected_km_total,
            'vehicles_with_unreliable_odometer': unreliable_odometer,
        },
        'vehicles': rows,
        'generated_at': timezone.now().isoformat(),
    }
