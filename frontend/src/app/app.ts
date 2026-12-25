import { Component, inject, signal } from '@angular/core';
import { NavigationEnd, Router, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';
import { DEFAULT_SEO, PageSeo, SeoService } from './core/services/seo.service';

@Component({
  imports: [RouterOutlet],
  selector: 'app-root',
  styleUrl: './app.css',
  templateUrl: './app.html',
})
export class App {
  private readonly router = inject(Router);
  private readonly seo = inject(SeoService);

  protected readonly title = signal('astol-frontend');

  constructor() {
    this.router.events
      .pipe(filter((event) => event instanceof NavigationEnd))
      .subscribe((event) => this.updateSeo((event as NavigationEnd).urlAfterRedirects));

    this.updateSeo(this.router.url);
  }

  /** Reads the `data.seo` block of the active route and applies it to the page head. */
  private updateSeo(url: string): void {
    const path = (url || '/').split('?')[0].split('#')[0] || '/';

    let route = this.router.routerState.root;
    while (route.firstChild) {
      route = route.firstChild;
    }

    const seo = route.snapshot?.data?.['seo'] as PageSeo | undefined;
    this.seo.apply({ ...DEFAULT_SEO, ...(seo ?? {}), path });
  }
}
