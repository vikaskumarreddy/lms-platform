import { Injectable, signal } from '@angular/core';

@Injectable({ providedIn: 'root' })
export class ThemeService {
  private readonly key = 'axisora_theme';
  theme = signal<'dark' | 'light'>(this.initTheme());

  private initTheme(): 'dark' | 'light' {
    const saved = (localStorage.getItem(this.key) as 'dark' | 'light') || 'dark';
    document.documentElement.setAttribute('data-theme', saved);
    return saved;
  }

  toggle() {
    const next = this.theme() === 'dark' ? 'light' : 'dark';
    this.theme.set(next);
    localStorage.setItem(this.key, next);
    document.documentElement.setAttribute('data-theme', next);
  }
}
