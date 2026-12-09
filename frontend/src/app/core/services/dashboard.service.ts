import { environment } from '../../../environments/environment';
import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { DashboardData, FleetForecast } from '../models/models';

@Injectable({
  providedIn: 'root'
})
export class DashboardService {
  private http = inject(HttpClient);
  private apiUrl = environment.apiUrl;

  getDashboardData(): Observable<DashboardData> {
    return this.http.get<DashboardData>(`${this.apiUrl}/dashboard/`);
  }

  getFleetForecast(days: number = 30): Observable<FleetForecast> {
    return this.http.get<FleetForecast>(`${this.apiUrl}/vehicles/fleet-forecast/`, {
      params: { days }
    });
  }
}
