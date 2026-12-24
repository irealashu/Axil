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
    title: 'Axil — Keyword-Free Stream Language & Native ELF Compiler',
    description:
      'Write keyword-free stream pipelines and compile directly to standalone Linux x86-64 ELF64 executables with zero libc or external linker dependencies.',
    breadcrumbName: 'Home',
    hashPath: ''
  },
  studio: {
    title: 'Axil Studio — Online Stream Compiler & ELF64 Inspector',
    description:
      'Run keyword-free Axil code in your browser with live stdout, strace, x86-64 disassembly, register inspection, ELF64 hex dumps, and shareable links.',
    breadcrumbName: 'Studio',
    hashPath: '#/studio'
  },
  docs: {
    title: 'Axil Documentation — Specification, Examples & Operators',
    description:
      'Learn Axil v2.0 syntax with worked examples, the complete language specification, and operator reference for streams, memory apertures, subroutines, and syscalls.',
    breadcrumbName: 'Documentation',
    hashPath: '#/docs'
  },
  toolkit: {
    title: 'Axil Toolkit — Zero-Dependency Linux ELF64 Compiler Setup',
    description:
      'Install the pure Python 3 axilc compiler in one command, inspect CLI flags, and run the 5/5 native Linux x86-64 ELF64 binary test suite locally.',
    breadcrumbName: 'Toolkit',
    hashPath: '#/toolkit'
  },
  'whats-new': {
    title: 'Axil Changelog — v2.0, v1.3, v1.2, v1.1 & v1.0 Release History',
    description:
      'Explore Axil compiler milestones across v2.0 (multi-target emitters, IR, cmovcc & 6-arg syscalls), v1.3 (self-hosting & 3-stage bootstrap), v1.2, v1.1, and v1.0.',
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
