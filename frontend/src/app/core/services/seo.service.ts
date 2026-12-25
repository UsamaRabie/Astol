import { Injectable, inject } from '@angular/core';
import { DOCUMENT } from '@angular/common';
import { Meta, Title } from '@angular/platform-browser';

export interface PageSeo {
  title: string;
  description: string;
  /** Canonical path for the page, defaults to the current router URL. */
  path?: string;
  /** Admin-only screens are kept out of search results. */
  noindex?: boolean;
}

export const SITE_NAME = 'أسطول';
export const SITE_TAGLINE = 'نظام إدارة الأسطول وصيانة المركبات';

export const DEFAULT_SEO: PageSeo = {
  title: `${SITE_NAME} | ${SITE_TAGLINE}`,
  description:
    'أسطول: نظام متكامل لإدارة الأسطول وصيانة المركبات وتصاريح العمل والرحلات التشغيلية، مع تنبيهات استباقية وتقارير وتوقعات لاحتياجات الشهر القادم.',
};

const JSON_LD_ID = 'astol-structured-data';
const OG_IMAGE = '/og-image.png';

/**
 * Keeps the document head in sync with the current page: title, description,
 * robots, canonical link, Open Graph and Twitter cards, and the JSON-LD
 * structured data block. The static tags in index.html cover the first paint
 * (and crawlers that do not run JavaScript); this service keeps them correct
 * while the user moves between screens.
 */
@Injectable({ providedIn: 'root' })
export class SeoService {
  private readonly title = inject(Title);
  private readonly meta = inject(Meta);
  private readonly doc = inject(DOCUMENT);

  apply(seo: PageSeo): void {
    const page: PageSeo = { ...DEFAULT_SEO, ...seo };
    const url = this.absoluteUrl(page.path);

    this.title.setTitle(page.title);
    this.meta.updateTag({ name: 'description', content: page.description });
    this.meta.updateTag({ name: 'robots', content: page.noindex ? 'noindex, nofollow' : 'index, follow' });

    this.meta.updateTag({ property: 'og:type', content: 'website' });
    this.meta.updateTag({ property: 'og:site_name', content: SITE_NAME });
    this.meta.updateTag({ property: 'og:locale', content: 'ar_SA' });
    this.meta.updateTag({ property: 'og:title', content: page.title });
    this.meta.updateTag({ property: 'og:description', content: page.description });
    this.meta.updateTag({ property: 'og:url', content: url });
    this.meta.updateTag({ property: 'og:image', content: this.absoluteUrl(OG_IMAGE) });
    this.meta.updateTag({ property: 'og:image:alt', content: `${SITE_NAME} - ${SITE_TAGLINE}` });

    this.meta.updateTag({ name: 'twitter:card', content: 'summary_large_image' });
    this.meta.updateTag({ name: 'twitter:title', content: page.title });
    this.meta.updateTag({ name: 'twitter:description', content: page.description });
    this.meta.updateTag({ name: 'twitter:image', content: this.absoluteUrl(OG_IMAGE) });

    this.setCanonical(url);
    this.setStructuredData(url, page);
  }

  private absoluteUrl(path?: string): string {
    const location = this.doc.location;
    const origin = location ? `${location.protocol}//${location.host}` : '';
    let cleanPath = path || (location ? location.pathname : '/') || '/';
    if (!cleanPath.startsWith('/')) {
      cleanPath = `/${cleanPath}`;
    }
    return `${origin}${cleanPath}`;
  }

  private setCanonical(url: string): void {
    const head = this.doc.head;
    let link = head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
    if (!link) {
      link = this.doc.createElement('link');
      link.setAttribute('rel', 'canonical');
      head.appendChild(link);
    }
    link.setAttribute('href', url);
  }

  private setStructuredData(url: string, page: PageSeo): void {
    const data = {
      '@context': 'https://schema.org',
      '@graph': [
        {
          '@type': 'WebSite',
          '@id': `${this.absoluteUrl('/')}#website`,
          url: this.absoluteUrl('/'),
          name: SITE_NAME,
          inLanguage: 'ar',
          description: DEFAULT_SEO.description,
        },
        {
          '@type': 'SoftwareApplication',
          '@id': `${this.absoluteUrl('/')}#app`,
          name: SITE_NAME,
          alternateName: 'Astol Fleet Management ERP',
          applicationCategory: 'BusinessApplication',
          applicationSubCategory: 'Fleet management',
          operatingSystem: 'Web',
          inLanguage: 'ar',
          description: DEFAULT_SEO.description,
          url,
        },
        {
          '@type': 'WebPage',
          '@id': `${url}#webpage`,
          url,
          name: page.title,
          description: page.description,
          inLanguage: 'ar',
          isPartOf: { '@id': `${this.absoluteUrl('/')}#website` },
        },
      ],
    };

    let script = this.doc.getElementById(JSON_LD_ID) as HTMLScriptElement | null;
    if (!script) {
      script = this.doc.createElement('script');
      script.id = JSON_LD_ID;
      script.type = 'application/ld+json';
      this.doc.head.appendChild(script);
    }
    script.textContent = JSON.stringify(data);
  }
}
