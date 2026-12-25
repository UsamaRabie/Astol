import { Routes } from '@angular/router';
import { authGuard, adminGuard } from './core/guards/auth.guard';
import { LayoutComponent } from './shared/components/layout/layout.component';
import { LoginComponent } from './pages/auth/login.component';
import { DashboardComponent } from './pages/dashboard/dashboard.component';
import { VehicleListComponent } from './pages/vehicles/vehicle-list.component';
import { VehicleDetailComponent } from './pages/vehicles/vehicle-detail.component';
import { WorkPermitsComponent } from './pages/work-permits/work-permits.component';
import { MaintenanceComponent } from './pages/maintenance/maintenance.component';
import { PartsComponent } from './pages/parts/parts.component';
import { FuelComponent } from './pages/fuel/fuel.component';
import { DriversComponent } from './pages/drivers/drivers.component';
import { ReportsComponent } from './pages/reports/reports.component';
import { NotificationsComponent } from './pages/notifications/notifications.component';
import { AuditComponent } from './pages/audit/audit.component';
import { SettingsComponent } from './pages/settings/settings.component';
import { LookupsComponent } from './pages/lookups/lookups.component';
import { AiAssistantComponent } from './pages/ai-assistant/ai-assistant.component';
import { ForecastComponent } from './pages/forecast/forecast.component';

/**
 * Each screen carries its own SEO block (title, description, index policy).
 * The App component reads it on every navigation and writes it to the page head.
 */
export const routes: Routes = [
  {
    path: 'login',
    component: LoginComponent,
    data: {
      seo: {
        title: 'تسجيل الدخول | أسطول',
        description:
          'سجّل الدخول إلى نظام أسطول لإدارة المركبات والصيانة الوقائية والرحلات التشغيلية باسم المستخدم أو البريد الإلكتروني وكلمة المرور.',
      },
    },
  },
  {
    path: '',
    component: LayoutComponent,
    canActivate: [authGuard],
    children: [
      { path: '', redirectTo: 'dashboard', pathMatch: 'full' },
      {
        path: 'dashboard',
        component: DashboardComponent,
        data: {
          seo: {
            title: 'لوحة التحكم | أسطول',
            description:
              'لوحة تحكم أسطول: حالة المركبات، التنبيهات الميدانية، أعمال الصيانة القادمة ومؤشرات التشغيل اليومية في شاشة واحدة.',
          },
        },
      },
      {
        path: 'ai-assistant',
        component: AiAssistantComponent,
        data: {
          seo: {
            title: 'المساعد الذكي | أسطول',
            description: 'المساعد الذكي في أسطول: اسأل عن بيانات الأسطول والصيانة والوقود واحصل على إجابة من سجلاتك الفعلية.',
          },
        },
      },
      {
        path: 'vehicles',
        component: VehicleListComponent,
        data: {
          seo: {
            title: 'المركبات | أسطول',
            description:
              'سجل المركبات في أسطول: بيانات كل مركبة، قراءة العداد، حالة الصيانة الوقائية وتاريخ الأعطال والتصاريح المرتبطة بها.',
          },
        },
      },
      {
        path: 'vehicles/:id',
        component: VehicleDetailComponent,
        data: {
          seo: {
            title: 'تفاصيل المركبة | أسطول',
            description: 'ملف المركبة في أسطول: العداد، الصيانة، الوقود، قطع الغيار والتنبيهات الخاصة بالمركبة.',
          },
        },
      },
      {
        path: 'forecast',
        component: ForecastComponent,
        data: {
          seo: {
            title: 'توقعات الشهر القادم | أسطول',
            description:
              'توقعات احتياج الأسطول من الوقود والصيانة وقطع الغيار للشهر القادم، محسوبة من قراءات العداد والسجلات الفعلية.',
          },
        },
      },
      {
        path: 'work-permits',
        component: WorkPermitsComponent,
        data: {
          seo: {
            title: 'تصاريح العمل | أسطول',
            description: 'تصاريح العمل والرحلات التشغيلية: إصدار التصريح، متابعته وإغلاقه مع ربطه بالمركبة والسائق.',
          },
        },
      },
      {
        path: 'maintenance',
        component: MaintenanceComponent,
        data: {
          seo: {
            title: 'الصيانة الوقائية | أسطول',
            description:
              'الصيانة الوقائية في أسطول: قواعد الاستحقاق بالكيلومتر والمدة، أوامر الصيانة وتنبيهات ما قبل الاستحقاق.',
          },
        },
      },
      {
        path: 'parts',
        component: PartsComponent,
        data: {
          seo: {
            title: 'قطع الغيار | أسطول',
            description: 'قطع الغيار: كتالوج القطع، التركيبات على المركبات ومتابعة عمر القطعة واستبدالها.',
          },
        },
      },
      {
        path: 'fuel',
        component: FuelComponent,
        data: {
          seo: {
            title: 'الوقود والمحروقات | أسطول',
            description: 'سجلات التعبئة والوقود لكل مركبة، حساب معدل الاستهلاك وتكلفة التشغيل الشهرية.',
          },
        },
      },
      {
        path: 'drivers',
        component: DriversComponent,
        data: {
          seo: {
            title: 'السائقون | أسطول',
            description: 'سجل السائقين: البيانات، رخصة القيادة وتواريخ الانتهاء، والرحلات المسندة لكل سائق.',
          },
        },
      },
      {
        path: 'reports',
        component: ReportsComponent,
        data: {
          seo: {
            title: 'التقارير | أسطول',
            description: 'تقارير أسطول: استهلاك الوقود، تكاليف الصيانة، أداء المركبات والسائقين، وتقارير قابلة للتصدير.',
          },
        },
      },
      {
        path: 'notifications',
        component: NotificationsComponent,
        data: {
          seo: {
            title: 'التنبيهات | أسطول',
            description: 'تنبيهات أسطول: صيانة مستحقة، انتهاء تصاريح أو رخص، وتجاوزات العداد في مكان واحد.',
          },
        },
      },
      {
        path: 'audit-logs',
        component: AuditComponent,
        canActivate: [adminGuard],
        data: {
          seo: {
            title: 'سجل العمليات | أسطول',
            description: 'سجل عمليات النظام: من عدّل ماذا ومتى، لأغراض المراجعة والمساءلة.',
            noindex: true,
          },
        },
      },
      {
        path: 'settings',
        component: SettingsComponent,
        canActivate: [adminGuard],
        data: {
          seo: {
            title: 'إعدادات النظام | أسطول',
            description: 'إعدادات أسطول: إدارة حسابات الفريق وصلاحياتها، وعتبات التنبيه لمحرك الصيانة الوقائية.',
            noindex: true,
          },
        },
      },
      {
        path: 'lookups',
        component: LookupsComponent,
        canActivate: [adminGuard],
        data: {
          seo: {
            title: 'البيانات المرجعية | أسطول',
            description: 'البيانات المرجعية: تصنيفات المركبات، أنواع الصيانة، أنواع الوقود والوحدات المستخدمة في النظام.',
            noindex: true,
          },
        },
      },
    ],
  },
  {
    path: '**',
    redirectTo: 'dashboard',
  },
];
