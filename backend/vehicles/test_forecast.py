from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from fuel.models import FuelRecord, FuelType
from maintenance.models import MaintenanceRecord, MaintenanceType
from parts.models import PartCatalog, PartMovement, VehiclePart
from vehicles.forecast import fleet_forecast, vehicle_forecast
from vehicles.models import OdometerReading, Vehicle, VehicleType


class ForecastTestBase(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.vehicle_type = VehicleType.objects.create(name='شاحنة اختبار')
        self.vehicle = Vehicle.objects.create(
            vehicle_type=self.vehicle_type,
            plate_number='ط ت 1001',
            make='تويوتا',
            model='هايلكس',
            year=2023,
            color='أبيض',
            fuel_type='ديزل',
            current_odometer=10000,
        )
        FuelType.objects.create(
            name='ديزل', price_per_liter=Decimal('2.00'), currency='ر.س'
        )
        # 2,000 km over 60 days = 33.3 km/day
        for days_ago, reading in ((60, 8000), (30, 9000), (0, 10000)):
            OdometerReading.objects.create(
                vehicle=self.vehicle,
                reading=reading,
                date_time=timezone.now() - timedelta(days=days_ago),
            )
        # Second fill: 200 L burned over 2,000 km = 10 L/100km
        FuelRecord.objects.create(
            vehicle=self.vehicle, date=self.today - timedelta(days=60), odometer=8000,
            fuel_type='ديزل', quantity=Decimal('100'), price_per_unit=Decimal('2.00'),
            total_cost=Decimal('200'),
        )
        FuelRecord.objects.create(
            vehicle=self.vehicle, date=self.today, odometer=10000,
            fuel_type='ديزل', quantity=Decimal('200'), price_per_unit=Decimal('2.00'),
            total_cost=Decimal('400'),
        )


class VehicleForecastTests(ForecastTestBase):
    def test_driving_rate_and_fuel_cost_come_from_recorded_data(self):
        data = vehicle_forecast(self.vehicle, days=30)

        self.assertAlmostEqual(data['driving']['km_per_day'], 33.3, places=1)
        self.assertEqual(data['driving']['projected_km'], 1000)
        self.assertEqual(data['driving']['basis'], 'vehicle')
        self.assertAlmostEqual(data['fuel']['consumption_l_per_100km'], 10.0, places=1)
        self.assertAlmostEqual(data['fuel']['liters'], 100.0, places=1)
        self.assertAlmostEqual(data['fuel']['price_per_liter'], 2.0, places=2)
        self.assertAlmostEqual(data['fuel']['cost'], 200.0, places=2)
        self.assertEqual(data['currency'], 'ر.س')

    def test_part_due_inside_period_uses_recorded_replacement_cost(self):
        catalog = PartCatalog.objects.create(name='فلتر زيت اختبار', default_interval_km=10000)
        vehicle_part = VehiclePart.objects.create(
            vehicle=self.vehicle,
            part=catalog,
            installation_odometer=500,
            interval_km=10000,
            interval_days=180,
            next_replacement_km=10500,
            next_replacement_date=self.today + timedelta(days=120),
        )
        PartMovement.objects.create(
            vehicle=self.vehicle, part=catalog, vehicle_part=vehicle_part,
            movement_date=self.today - timedelta(days=200), odometer=500,
            cost=Decimal('275.00'),
        )

        data = vehicle_forecast(self.vehicle, days=30)

        self.assertEqual(len(data['parts']['due']), 1)
        self.assertEqual(data['parts']['due'][0]['label'], 'فلتر زيت اختبار')
        self.assertAlmostEqual(data['parts']['due'][0]['amount'], 275.0, places=2)
        self.assertAlmostEqual(data['parts']['cost'], 275.0, places=2)
        self.assertAlmostEqual(data['total'], 475.0, places=2)

    def test_overdue_part_without_cost_is_reported_as_need_but_not_priced(self):
        catalog = PartCatalog.objects.create(name='إطار اختبار', default_interval_km=50000)
        VehiclePart.objects.create(
            vehicle=self.vehicle,
            part=catalog,
            installation_odometer=1000,
            interval_km=50000,
            interval_days=365,
            next_replacement_km=9000,
            next_replacement_date=self.today - timedelta(days=5),
        )

        data = vehicle_forecast(self.vehicle, days=30)

        self.assertEqual(len(data['parts']['due']), 1)
        self.assertEqual(data['parts']['due'][0]['status'], 'overdue')
        self.assertIsNone(data['parts']['due'][0]['amount'])
        self.assertEqual(data['unpriced_items'], 1)
        self.assertTrue(any('تكلفة' in note for note in data['notes']))

    def test_periodic_maintenance_due_by_kilometres(self):
        mtype = MaintenanceType.objects.create(
            name='صيانة كل 5,000 كم', is_periodic=True, recommended_km=5000, recommended_days=180
        )
        MaintenanceRecord.objects.create(
            vehicle=self.vehicle, maintenance_type=mtype,
            maintenance_date=self.today - timedelta(days=40), odometer=9000,
            cost=Decimal('300'), status=MaintenanceRecord.Status.COMPLETED,
        )

        data = vehicle_forecast(self.vehicle, days=30)

        # due at 14,000 km while the vehicle sits at 10,000 and drives 1,000 in the period
        self.assertEqual(data['maintenance']['due'], [])
        wide = vehicle_forecast(self.vehicle, days=120)
        self.assertEqual(len(wide['maintenance']['due']), 1)
        self.assertAlmostEqual(wide['maintenance']['cost'], 300.0, places=2)

    def test_document_expiry_is_reported_without_invented_cost(self):
        self.vehicle.insurance_expiry_date = self.today + timedelta(days=9)
        self.vehicle.save(update_fields=['insurance_expiry_date'])

        data = vehicle_forecast(self.vehicle, days=30)

        self.assertEqual(len(data['documents']['due']), 1)
        self.assertEqual(data['documents']['due'][0]['label'], 'وثيقة التأمين')
        self.assertIsNone(data['documents']['due'][0]['amount'])
        self.assertEqual(data['unpriced_items'], 1)

    def test_odometer_jump_is_flagged_and_kept_out_of_the_driving_rate(self):
        # A mistyped reading: the same day jumps from 10,000 to 160,000 km.
        OdometerReading.objects.create(
            vehicle=self.vehicle, reading=160000, date_time=timezone.now()
        )

        data = vehicle_forecast(self.vehicle, days=30)

        self.assertAlmostEqual(data['driving']['km_per_day'], 33.3, places=1)
        self.assertEqual(data['driving']['projected_km'], 1000)
        self.assertFalse(data['odometer']['reliable'])
        self.assertEqual(data['odometer']['current'], 160000)
        self.assertEqual(data['odometer']['trusted'], 10000)
        self.assertEqual(data['odometer']['jump']['from'], 10000)
        self.assertEqual(data['odometer']['jump']['to'], 160000)
        self.assertEqual(data['odometer']['jump']['delta'], 150000)
        self.assertIn('قفزة', data['odometer']['note'])
        self.assertIn('10,000 كم', data['odometer']['note'])
        # The jump is explained once, in the odometer block, not twice.
        self.assertFalse(any('فترة' in note for note in data['notes']))

    def test_clean_odometer_series_is_reported_as_reliable(self):
        data = vehicle_forecast(self.vehicle, days=30)

        self.assertTrue(data['odometer']['reliable'])
        self.assertIsNone(data['odometer']['jump'])
        self.assertEqual(data['odometer']['trusted'], 10000)
        self.assertEqual(data['notes'], [])

    def test_km_due_after_a_jump_is_measured_from_the_last_trustworthy_reading(self):
        catalog = PartCatalog.objects.create(name='فحمات اختبار', default_interval_km=10000)
        VehiclePart.objects.create(
            vehicle=self.vehicle,
            part=catalog,
            installation_odometer=5000,
            interval_km=10000,
            interval_days=365,
            next_replacement_km=10800,
            next_replacement_date=self.today + timedelta(days=300),
        )
        OdometerReading.objects.create(
            vehicle=self.vehicle, reading=160000, date_time=timezone.now()
        )

        data = vehicle_forecast(self.vehicle, days=30)

        # 10,800 - 10,000, not 10,800 - 160,000: the jump is not a distance.
        due = data['parts']['due'][0]
        self.assertEqual(due['due_in_km'], 800)
        self.assertEqual(due['odometer_basis'], 10000)
        self.assertEqual(due['status'], 'due')
        self.assertIn('باقي 800 كم', due['detail'])

    def test_part_recorded_after_the_jump_is_measured_from_the_current_reading(self):
        catalog = PartCatalog.objects.create(name='فلتر بعد القفزة', default_interval_km=5000)
        VehiclePart.objects.create(
            vehicle=self.vehicle,
            part=catalog,
            installation_odometer=160000,
            interval_km=5000,
            interval_days=365,
            next_replacement_km=160900,
            next_replacement_date=self.today + timedelta(days=300),
        )
        OdometerReading.objects.create(
            vehicle=self.vehicle, reading=160000, date_time=timezone.now()
        )

        data = vehicle_forecast(self.vehicle, days=30)

        due = data['parts']['due'][0]
        self.assertEqual(due['due_in_km'], 900)
        self.assertIsNone(due['odometer_basis'])

    def test_periodic_maintenance_after_a_jump_uses_the_last_trustworthy_reading(self):
        mtype = MaintenanceType.objects.create(
            name='صيانة اختبار 1,000 كم', is_periodic=True,
            recommended_km=1000, recommended_days=180,
        )
        MaintenanceRecord.objects.create(
            vehicle=self.vehicle,
            maintenance_type=mtype,
            maintenance_date=self.today - timedelta(days=10),
            odometer=9500,
            cost=Decimal('100.00'),
            status=MaintenanceRecord.Status.COMPLETED,
        )
        OdometerReading.objects.create(
            vehicle=self.vehicle, reading=160000, date_time=timezone.now()
        )

        data = vehicle_forecast(self.vehicle, days=30)

        due = data['maintenance']['due'][0]
        self.assertEqual(due['due_in_km'], 500)
        self.assertEqual(due['odometer_basis'], 10000)

    def test_vehicle_without_history_falls_back_to_fleet_rate(self):
        bare = Vehicle.objects.create(
            vehicle_type=self.vehicle_type,
            plate_number='ط ت 1002',
            make='إيسوزو',
            model='NPR',
            year=2024,
            color='أبيض',
            fuel_type='ديزل',
            current_odometer=0,
        )

        data = vehicle_forecast(bare, days=30)

        self.assertEqual(data['driving']['basis'], 'fleet')
        self.assertEqual(data['driving']['confidence'], 'low')
        self.assertGreater(data['driving']['projected_km'], 0)
        self.assertTrue(data['notes'])

    def test_period_days_changes_the_projection(self):
        week = vehicle_forecast(self.vehicle, days=7)
        month = vehicle_forecast(self.vehicle, days=30)

        self.assertEqual(week['period']['days'], 7)
        self.assertAlmostEqual(week['driving']['projected_km'], 233, delta=2)
        self.assertGreater(month['total'], week['total'])


class FleetForecastTests(ForecastTestBase):
    def test_fleet_totals_equal_the_sum_of_each_vehicle(self):
        Vehicle.objects.create(
            vehicle_type=self.vehicle_type,
            plate_number='ط ت 1003',
            make='فورد',
            model='ترانزيت',
            year=2022,
            color='أبيض',
            fuel_type='ديزل',
            current_odometer=5000,
        )
        for days_ago, reading in ((60, 4000), (0, 5000)):
            vehicle = Vehicle.objects.get(plate_number='ط ت 1003')
            OdometerReading.objects.create(
                vehicle=vehicle, reading=reading,
                date_time=timezone.now() - timedelta(days=days_ago),
            )

        fleet = fleet_forecast(days=30)

        self.assertEqual(fleet['totals']['vehicles'], 2)
        self.assertAlmostEqual(
            fleet['totals']['total'],
            sum(row['total'] for row in fleet['vehicles']),
            places=2,
        )
        self.assertAlmostEqual(fleet['totals']['fuel'], 200.0 + 100.0, places=1)
        self.assertEqual(len(fleet['vehicles']), 2)

    def test_fleet_counts_vehicles_with_an_unreliable_odometer(self):
        OdometerReading.objects.create(
            vehicle=self.vehicle, reading=160000, date_time=timezone.now()
        )

        fleet = fleet_forecast(days=30)

        self.assertEqual(fleet['totals']['vehicles_with_unreliable_odometer'], 1)
        self.assertFalse(fleet['vehicles'][0]['odometer_reliable'])

    def test_fleet_rows_are_sorted_by_cost(self):
        Vehicle.objects.create(
            vehicle_type=self.vehicle_type,
            plate_number='ط ت 1004',
            make='فورد',
            model='ترانزيت',
            year=2022,
            color='أبيض',
            fuel_type='ديزل',
            current_odometer=0,
        )

        fleet = fleet_forecast(days=30)
        totals = [row['total'] for row in fleet['vehicles']]

        self.assertEqual(totals, sorted(totals, reverse=True))
