import { useEffect } from 'react';
import type { PageId } from '../components/Navbar';

export interface PageSeoMeta {
  title: string;
  description: string;
  breadcrumbName: string;
  hashPath: string;
}

export const PAGE_SEO: Record<PageId, PageSeoMeta> = {
  home: {
    title: 'Axil & Lesil v10.1.0 — Zero-Dependency Self-Hosting Systems & Application Compilers',
    description:
      'Axil (bare-metal stream compiler, 68.6 KB) and Lesil (zero-GC application language, 26.6 KB lesilc.exe + 7.1 KB self-hosted lesilc.lesil) compile directly to Linux W^X ELF64, Windows PE32+, Android 14–16 .so & Java-free Dalvik DEX, and WASM.',
    breadcrumbName: 'Home',
    hashPath: ''
  },
  studio: {
    title: 'Axil & Lesil Studio — Online Dual-Language Compiler & Material 3 UI Preview (v10.1.0)',
    description:
      'Run Axil and Lesil-lowered stream pipelines in your browser with live stdout, strace, x86-64 disassembly, register inspection, ELF64 hex dumps, and shareable links.',
    breadcrumbName: 'Studio',
    hashPath: '#/studio'
  },
  docs: {
    title: 'Axil & Lesil Documentation — v10.1.0 Specification, Examples & Operators',
    description:
      'Complete v10.1.0 documentation for Axil and Lesil: worked examples, formal 13-chapter specification (streams, W^X ELF64, 256-bit AVX2 SoA, Material 3 UI, Lesil region arenas, exhaustive match), and operator reference.',
    breadcrumbName: 'Documentation',
    hashPath: '#/docs'
  },
  toolkit: {
    title: 'Axil & Lesil Toolkit — v10.1.0 Zero-Python Compilers, Native APK & Native Suite',
    description:
      'Download zero-Python axilc.exe (68.6 KB), lesilc.exe (26.6 KB), lesil_lsp.exe, axilfmt.exe, axillint.exe, and self-hosted lesilc.lesil (stage2 == stage3) with 105/105 automated tests.',
    breadcrumbName: 'Toolkit',
    hashPath: '#/toolkit'
  },
  'whats-new': {
    title: 'Axil & Lesil Changelog — v10.1.0 through v1.0',
    description:
      'Complete release history for Axil and Lesil through v10.1.0 (100% zero-Python native compilers, Dual-Language Studio, Material 3 UI, 18 KB Android APKs, and stage2 == stage3 fixed points).',
    breadcrumbName: 'Changelog',
    hashPath: '#/whats-new'
  }
};

export function getPageHref(page: PageId): string {
  return page === 'home' ? '#/' : `#/${page}`;
}

function upsertMeta(attr: 'name' | 'property', key: string, content: string): void {
  let el = document.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`);
  if (!el) {
    el = document.createElement('meta');
    el.setAttribute(attr, key);
    document.head.appendChild(el);
  }
  el.setAttribute('content', content);
}

function upsertCanonical(href: string): void {
  let link = document.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!link) {
    link = document.createElement('link');
    link.setAttribute('rel', 'canonical');
    document.head.appendChild(link);
  }
  link.setAttribute('href', href);
}

function upsertBreadcrumbJsonLd(page: PageId, baseUrl: string, currentUrl: string): void {
  const scriptId = 'axil-breadcrumb-ld';
  let script = document.getElementById(scriptId) as HTMLScriptElement | null;
  if (!script) {
    script = document.createElement('script');
    script.type = 'application/ld+json';
    script.id = scriptId;
    document.head.appendChild(script);
  }

  const items: Array<{ '@type': string; position: number; name: string; item: string }> = [
    {
      '@type': 'ListItem',
      position: 1,
      name: 'Axil Home',
      item: baseUrl
    }
  ];

  if (page !== 'home') {
    items.push({
      '@type': 'ListItem',
      position: 2,
      name: PAGE_SEO[page].breadcrumbName,
      item: currentUrl
    });
  }

  script.textContent = JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: items
  });
}

export function usePageSeo(page: PageId): void {
  useEffect(() => {
    const meta = PAGE_SEO[page];
    const baseUrl = `${window.location.origin}${window.location.pathname}`;
    const pageUrl = meta.hashPath ? `${baseUrl}${meta.hashPath}` : baseUrl;
    const ogImageUrl = new URL('./og-image.png', baseUrl).href;

    document.title = meta.title;
    upsertMeta('name', 'description', meta.description);
    upsertMeta('property', 'og:title', meta.title);
    upsertMeta('property', 'og:description', meta.description);
    upsertMeta('property', 'og:url', pageUrl);
    upsertMeta('property', 'og:image', ogImageUrl);
    upsertMeta('name', 'twitter:title', meta.title);
    upsertMeta('name', 'twitter:description', meta.description);
    upsertMeta('name', 'twitter:image', ogImageUrl);
    upsertCanonical(pageUrl);
    upsertBreadcrumbJsonLd(page, baseUrl, pageUrl);
  }, [page]);
}

export function encodeShareableCode(code: string): string {
  const bytes = new TextEncoder().encode(code);
  let binary = '';
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export function decodeShareableCode(encoded: string): string | null {
  try {
    const padded = encoded.replace(/-/g, '+').replace(/_/g, '/');
    const padLen = (4 - (padded.length % 4)) % 4;
    const binary = atob(padded + '='.repeat(padLen));
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) {
      bytes[i] = binary.charCodeAt(i);
    }
    return new TextDecoder().decode(bytes);
  } catch {
    return null;
  }
}

export function buildStudioShareUrl(code: string): string {
  const baseUrl = `${window.location.origin}${window.location.pathname}`;
  const encoded = encodeShareableCode(code);
  return `${baseUrl}#/studio?code=${encoded}`;
}
