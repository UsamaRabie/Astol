import { Component, inject, OnInit, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterModule } from '@angular/router';
import { FleetService } from '../../core/services/fleet.service';
import { FleetForecast, FleetForecastRow, VehicleForecast } from '../../core/models/models';
import { IconComponent } from '../../shared/components/icon/icon.component';

@Component({
  selector: 'app-forecast',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule, IconComponent],
  template: `
    <div style="display: flex; flex-direction: column; gap: 1.5rem;">
      <!-- Header -->
      <div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 1rem;">
        <div>
          <h1 style="font-size: 1.5rem; font-weight: 800; color: #0f172a; margin-bottom: 4px; letter-spacing: -0.3px;">
            توقعات الشهر القادم
          </h1>
          <p style="color: #64748b; font-size: 0.875rem; margin: 0;">
            تقدير مصاريف واحتياجات كل مركبة والأسطول كله للفترة القادمة، محسوب من سجلات الوقود والعداد والصيانة والقطع والوثائق
          </p>
        </div>

        <div style="display: flex; align-items: center; gap: 0.5rem;">
          <select [(ngModel)]="days" (ngModelChange)="load()" class="form-select" style="width: auto; font-size: 13px;">
            <option [ngValue]="30">30 يوم قادمة</option>
            <option [ngValue]="60">60 يوم قادمة</option>
            <option [ngValue]="90">90 يوم قادمة</option>
          </select>
          <button (click)="load()" [disabled]="loading" class="btn btn-outline"
                  style="display: flex; align-items: center; gap: 6px; border-radius: 8px; font-size: 13px;">
            <app-icon name="refresh" [size]="16"></app-icon>
            <span>تحديث</span>
          </button>
        </div>
      </div>

      <!-- Loading / Error -->
      <div class="card" *ngIf="loading" style="padding: 2rem; text-align: center; color: #64748b; font-size: 14px;">
        جاري حساب التوقعات...
      </div>
      <div class="card" *ngIf="error && !loading" style="padding: 2rem; text-align: center; color: #b91c1c; font-size: 14px;">
        تعذر تحميل التوقعات. اضغط "تحديث" للمحاولة مرة أخرى.
      </div>

      <ng-container *ngIf="forecast && !loading">
        <!-- Period line -->
        <div style="font-size: 12px; color: #64748b;">
          الفترة: من {{ forecast.period.start }} إلى {{ forecast.period.end }} · {{ forecast.period.days }} يوم
          · آخر حساب: {{ forecast.generated_at | date:'short' }}
        </div>

        <!-- Fleet totals -->
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 1rem;">
          <div class="card" style="padding: 1rem 1.15rem; border: 1px solid #dbeafe; background: linear-gradient(180deg, #f8fbff 0%, #ffffff 60%);">
            <div style="display: flex; align-items: center; gap: 8px; font-size: 12px; color: #64748b; font-weight: 600;">
              <app-icon name="activity" [size]="15"></app-icon>
              <span>إجمالي التكلفة المتوقعة</span>
            </div>
            <div style="font-size: 1.6rem; font-weight: 800; color: #0f172a; line-height: 1.3; margin-top: 4px;">
              {{ forecast.totals.total | number:'1.0-0' }}
              <span style="font-size: 11px; font-weight: 600; color: #64748b;">{{ forecast.currency }}</span>
            </div>
            <div style="font-size: 11px; color: #b45309; margin-top: 2px;" *ngIf="forecast.totals.unpriced_items > 0">
              + {{ forecast.totals.unpriced_items }} بند من غير تكلفة مسجلة
            </div>
          </div>

          <div class="card" style="padding: 1rem 1.15rem;">
            <div style="display: flex; align-items: center; gap: 8px; font-size: 12px; color: #64748b; font-weight: 600;">
              <app-icon name="fuel" [size]="15"></app-icon>
              <span>وقود</span>
            </div>
            <div style="font-size: 1.6rem; font-weight: 800; color: #ea580c; line-height: 1.3; margin-top: 4px;">
              {{ forecast.totals.fuel | number:'1.0-0' }}
              <span style="font-size: 11px; font-weight: 600; color: #64748b;">{{ forecast.currency }}</span>
            </div>
          </div>

          <div class="card" style="padding: 1rem 1.15rem;">
            <div style="display: flex; align-items: center; gap: 8px; font-size: 12px; color: #64748b; font-weight: 600;">
              <app-icon name="wrench" [size]="15"></app-icon>
              <span>صيانة وقطع وإصلاحات</span>
            </div>
            <div style="font-size: 1.6rem; font-weight: 800; color: #0284c7; line-height: 1.3; margin-top: 4px;">
              {{ (forecast.totals.maintenance + forecast.totals.parts + forecast.totals.repairs) | number:'1.0-0' }}
              <span style="font-size: 11px; font-weight: 600; color: #64748b;">{{ forecast.currency }}</span>
            </div>
          </div>

          <div class="card" style="padding: 1rem 1.15rem;">
            <div style="display: flex; align-items: center; gap: 8px; font-size: 12px; color: #64748b; font-weight: 600;">
              <app-icon name="gauge" [size]="15"></app-icon>
              <span>المسافة المتوقعة</span>
            </div>
            <div style="font-size: 1.6rem; font-weight: 800; color: #059669; line-height: 1.3; margin-top: 4px;">
              {{ forecast.totals.projected_km | number }}
              <span style="font-size: 11px; font-weight: 600; color: #64748b;">كم</span>
            </div>
          </div>

          <div class="card" style="padding: 1rem 1.15rem;">
            <div style="display: flex; align-items: center; gap: 8px; font-size: 12px; color: #64748b; font-weight: 600;">
              <app-icon name="truck" [size]="15"></app-icon>
              <span>مركبات وبنود مستحقة</span>
            </div>
            <div style="font-size: 1.6rem; font-weight: 800; color: #0f172a; line-height: 1.3; margin-top: 4px;">
              {{ forecast.totals.vehicles_with_needs }}
              <span style="font-size: 11px; font-weight: 600; color: #64748b;">من {{ forecast.totals.vehicles }} مركبة</span>
            </div>
            <div style="font-size: 11px; color: #94a3b8; margin-top: 2px;">
              {{ forecast.totals.due_items }} بند صيانة وقطع · {{ forecast.totals.documents_due }} وثيقة تحتاج تجديد
            </div>
          </div>
        </div>

        <!-- Odometer warning for the fleet -->
        <div *ngIf="forecast.totals.vehicles_with_unreliable_odometer > 0"
             style="background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; padding: 0.7rem 0.9rem; display: flex; gap: 8px; align-items: flex-start;">
          <app-icon name="alert-triangle" [size]="16" style="color: #b45309; flex-shrink: 0; margin-top: 2px;"></app-icon>
          <div style="font-size: 12px; color: #92400e; line-height: 1.7;">
            {{ forecast.totals.vehicles_with_unreliable_odometer }} مركبة فيها قراءة عداد غير موثوقة (قفزة في القراءة)، فاستحقاق المسافة عندها محسوب على آخر قراءة موثوقة قبل القفزة.
          </div>
        </div>

        <!-- Per-vehicle table -->
        <div class="card" style="padding: 1.25rem;">
          <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 0.75rem;">
            <div style="font-weight: 800; font-size: 14.5px; color: #0f172a;">توقع كل مركبة</div>
            <div style="font-size: 11.5px; color: #64748b;">اضغط على أي مركبة لعرض بنود توقعها بالتفصيل</div>
          </div>

          <div class="table-container">
            <table class="table" style="font-size: 12.5px;">
              <thead>
                <tr>
                  <th>المركبة</th>
                  <th>الحالة</th>
                  <th>المسافة المتوقعة</th>
                  <th>وقود</th>
                  <th>صيانة وقطع</th>
                  <th>مستحقات</th>
                  <th style="text-align: left;">الإجمالي</th>
                </tr>
              </thead>
              <tbody>
                <ng-container *ngFor="let row of forecast.vehicles">
                  <tr (click)="toggle(row)" style="cursor: pointer;">
                    <td style="font-weight: 700; color: #0f172a;">
                      <span style="display: inline-flex; align-items: center; gap: 6px;">
                        <app-icon [name]="expandedId === row.vehicle_id ? 'chevron-down' : 'chevron-left'" [size]="13" style="color: #94a3b8;"></app-icon>
                        {{ row.internal_fleet_number }}
                      </span>
                      <span style="color: #64748b; font-weight: 500;"> · {{ row.make_model }} · {{ row.plate_number }}</span>
                      <span class="badge badge-warning" *ngIf="!row.odometer_reliable" style="font-size: 10px; margin-inline-start: 6px;">عداد غير موثوق</span>
                    </td>
                    <td style="color: #475569;">{{ row.status_display }}</td>
                    <td>
                      {{ row.projected_km | number }} كم
                      <div style="font-size: 10.5px; color: #94a3b8;">{{ row.km_per_day }} كم/يوم</div>
                    </td>
                    <td style="color: #ea580c; font-weight: 600;">{{ row.fuel_cost | number:'1.0-0' }}</td>
                    <td style="color: #0284c7; font-weight: 600;">{{ (row.maintenance_cost + row.parts_cost + row.repairs_cost) | number:'1.0-0' }}</td>
                    <td style="color: #475569;">
                      {{ row.due_items }} بند · {{ row.documents_due }} وثيقة
                      <div style="font-size: 10.5px; color: #b45309;" *ngIf="row.unpriced_items > 0">{{ row.unpriced_items }} من غير تكلفة</div>
                    </td>
                    <td style="font-weight: 800; text-align: left;">{{ row.total | number:'1.0-0' }} {{ forecast.currency }}</td>
                  </tr>

                  <tr *ngIf="expandedId === row.vehicle_id">
                    <td colspan="7" style="background: #f8fafc; padding: 1rem 1.25rem;">
                      <div *ngIf="detailLoading" style="font-size: 12.5px; color: #64748b;">جاري تحميل تفاصيل التوقع...</div>

                      <ng-container *ngIf="!detailLoading && detail">
                        <!-- Odometer warning for this vehicle -->
                        <div *ngIf="detail.odometer && !detail.odometer.reliable"
                             style="background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 0.6rem 0.85rem; display: flex; gap: 8px; align-items: flex-start; margin-bottom: 0.85rem;">
                          <app-icon name="alert-triangle" [size]="15" style="color: #dc2626; flex-shrink: 0; margin-top: 2px;"></app-icon>
                          <div style="font-size: 11.5px; color: #991b1b; line-height: 1.75;">
                            <strong>قراءة العداد غير موثوقة.</strong>
                            {{ detail.odometer.note }}
                          </div>
                        </div>

                        <div style="display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin-bottom: 0.6rem;">
                          <div style="font-size: 12.5px; color: #475569;">
                            دقة التوقع: <strong>{{ detail.driving.confidence_label }}</strong>
                            · {{ detail.driving.km_per_day }} كم/يوم ({{ detail.driving.basis_note }})
                            · العداد الحالي: <strong>{{ detail.current_odometer | number }} كم</strong>
                          </div>
                          <a [routerLink]="['/vehicles', detail.vehicle_id]" style="font-size: 12px; color: #0284c7; font-weight: 700; text-decoration: none;">
                            فتح صفحة المركبة
                          </a>
                        </div>

                        <div class="table-container" style="background: #ffffff;" *ngIf="detail.items.length > 0">
                          <table class="table" style="font-size: 12px;">
                            <thead>
                              <tr>
                                <th>البند</th>
                                <th>التفاصيل</th>
                                <th style="text-align: left;">التكلفة المتوقعة</th>
                              </tr>
                            </thead>
                            <tbody>
                              <tr *ngFor="let item of detail.items">
                                <td style="font-weight: 700; color: #0f172a;">
                                  {{ item.label }}
                                  <span class="badge badge-danger" *ngIf="item.status === 'overdue'" style="font-size: 10px; margin-inline-start: 6px;">متأخر</span>
                                </td>
                                <td style="color: #475569;">
                                  {{ item.detail }}
                                  <span *ngIf="item.odometer_basis" style="color: #b45309; font-size: 11px;">
                                    · الأساس {{ item.odometer_basis | number }} كم
                                  </span>
                                </td>
                                <td style="font-weight: 700; text-align: left;" [style.color]="item.amount === null ? '#94a3b8' : '#0f172a'">
                                  {{ item.amount === null ? 'غير مقدر' : (item.amount | number:'1.2-2') + ' ' + detail.currency }}
                                </td>
                              </tr>
                            </tbody>
                          </table>
                        </div>

                        <div *ngIf="detail.items.length === 0" style="font-size: 12.5px; color: #059669;">
                          لا توجد بنود مستحقة على هذه المركبة في الفترة المحددة.
                        </div>

                        <div *ngIf="detail.notes.length > 0" style="margin-top: 0.85rem; background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; padding: 0.6rem 0.85rem;">
                          <div style="font-size: 11.5px; color: #92400e; font-weight: 700; margin-bottom: 3px;">ملاحظات على البيانات</div>
                          <ul style="margin: 0; padding-inline-start: 18px; font-size: 11.5px; color: #92400e; line-height: 1.7;">
                            <li *ngFor="let note of detail.notes">{{ note }}</li>
                          </ul>
                        </div>
                      </ng-container>

                      <div *ngIf="!detailLoading && !detail" style="font-size: 12.5px; color: #b91c1c;">
                        تعذر تحميل تفاصيل هذه المركبة.
                      </div>
                    </td>
                  </tr>
                </ng-container>
              </tbody>
            </table>
          </div>

          <div *ngIf="forecast.vehicles.length === 0" style="padding: 1.5rem; text-align: center; color: #64748b; font-size: 13px;">
            لا توجد مركبات في الأسطول.
          </div>
        </div>
      </ng-container>
    </div>
  `
})
export class ForecastComponent implements OnInit {
  private fleetService = inject(FleetService);
  private cdr = inject(ChangeDetectorRef);

  days = 30;
  forecast: FleetForecast | null = null;
  loading = true;
  error = false;

  expandedId: number | null = null;
  detail: VehicleForecast | null = null;
  detailLoading = false;

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = false;
    this.cdr.markForCheck();
    this.fleetService.getFleetForecast(this.days).subscribe({
      next: (f) => {
        this.forecast = f;
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: () => {
        this.error = true;
        this.loading = false;
        this.cdr.markForCheck();
      }
    });
  }

  toggle(row: FleetForecastRow): void {
    if (this.expandedId === row.vehicle_id) {
      this.expandedId = null;
      this.detail = null;
      this.cdr.markForCheck();
      return;
    }
    this.expandedId = row.vehicle_id;
    this.detail = null;
    this.detailLoading = true;
    this.cdr.markForCheck();
    this.fleetService.getVehicleForecast(row.vehicle_id, this.days).subscribe({
      next: (d) => {
        this.detail = d;
        this.detailLoading = false;
        this.cdr.markForCheck();
      },
      error: () => {
        this.detail = null;
        this.detailLoading = false;
        this.cdr.markForCheck();
      }
    });
  }
}
