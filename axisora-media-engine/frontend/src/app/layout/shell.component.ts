import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from '../core/auth.service';
import { ThemeService } from '../core/theme.service';

@Component({
  selector: 'app-shell',
  standalone: true,
  imports: [CommonModule, RouterLink, RouterLinkActive, RouterOutlet],
  template: `
    <div class="shell" [class.collapsed]="collapsed()">
      <aside class="sidebar">
        <div class="brand">
          <img src="assets/axisora_logo.jpg" alt="Axisora Forge" class="logo" />
          <div class="brand-text" *ngIf="!collapsed()">
            <div class="brand-name">Axisora Forge</div>
            <div class="brand-tag">Learn. Build. Laugh. Grow.</div>
          </div>
        </div>

        <nav class="nav">
          <a *ngFor="let item of navItems" [routerLink]="item.path" routerLinkActive="active" [routerLinkActiveOptions]="{ exact: item.exact }" class="nav-link" [title]="item.label">
            <span class="nav-icon">{{ item.icon }}</span>
            <span class="nav-label" *ngIf="!collapsed()">{{ item.label }}</span>
          </a>
        </nav>

        <div class="sidebar-footer" *ngIf="!collapsed()">
          <div class="budget-mini">
            <div class="bm-row">
              <span>AI Budget</span>
              <span class="mono">₹{{ spend().toFixed(2) }} / ₹{{ limit().toFixed(0) }}</span>
            </div>
            <div class="bar-track mt-1">
              <div class="bar-fill" [class.danger]="budgetPct() >= 80" [style.width.%]="budgetPct()"></div>
            </div>
          </div>
          <div class="user-row">
            <div class="avatar">{{ (auth.currentUser()?.full_name || 'A')[0] }}</div>
            <div class="user-meta">
              <div class="u-name truncate">{{ auth.currentUser()?.full_name }}</div>
              <div class="u-role">{{ auth.currentUser()?.role }}</div>
            </div>
            <button class="icon-btn" (click)="auth.logout()" title="Sign out">⏻</button>
          </div>
        </div>
      </aside>

      <div class="main-col">
        <header class="topbar">
          <div class="tb-left">
            <button class="icon-btn" (click)="collapsed.set(!collapsed())" title="Toggle sidebar">☰</button>
            <div class="status-pill">
              <span class="dot"></span>
              Autonomous Media Engine
            </div>
          </div>
          <div class="tb-right">
            <a routerLink="/budget" class="budget-pill mono">
              Budget Left: <strong>₹{{ remaining().toFixed(2) }}</strong>
            </a>
            <button class="icon-btn" (click)="theme.toggle()" [title]="theme.theme() === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'">
              {{ theme.theme() === 'dark' ? '☀' : '☾' }}
            </button>
          </div>
        </header>

        <main class="content">
          <router-outlet></router-outlet>
        </main>
      </div>
    </div>
  `,
  styles: [`
    .shell { display: flex; min-height: 100vh; background: var(--bg); }
    .sidebar {
      width: 248px; flex-shrink: 0; background: var(--bg-elevated);
      border-right: 1px solid var(--border); display: flex; flex-direction: column;
      position: sticky; top: 0; height: 100vh; transition: width 0.2s ease;
    }
    .shell.collapsed .sidebar { width: 72px; }
    .brand { display: flex; align-items: center; gap: 12px; padding: 18px 16px; border-bottom: 1px solid var(--border); }
    .logo { width: 38px; height: 38px; border-radius: 10px; object-fit: cover; flex-shrink: 0; border: 1px solid rgba(255,107,43,0.4); }
    .brand-name { font-family: 'Space Grotesk', sans-serif; font-weight: 700; font-size: 16px; color: var(--text); }
    .brand-tag { font-size: 10.5px; color: var(--brand); font-weight: 600; }
    .nav { flex: 1; padding: 12px 10px; display: flex; flex-direction: column; gap: 4px; overflow-y: auto; }
    .nav-link {
      display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 10px;
      color: var(--text-muted); font-size: 13px; font-weight: 500; transition: all 0.14s ease;
    }
    .nav-link:hover { background: var(--surface-soft); color: var(--text); }
    .nav-link.active { background: var(--brand-soft); color: var(--brand); font-weight: 600; }
    .nav-icon { font-size: 16px; width: 22px; text-align: center; flex-shrink: 0; }
    .sidebar-footer { padding: 14px; border-top: 1px solid var(--border); display: flex; flex-direction: column; gap: 12px; }
    .budget-mini { background: var(--surface-soft); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; }
    .bm-row { display: flex; justify-content: space-between; font-size: 11px; color: var(--text-muted); }
    .user-row { display: flex; align-items: center; gap: 10px; }
    .avatar {
      width: 34px; height: 34px; border-radius: 10px; background: linear-gradient(135deg, var(--brand), var(--cyan));
      color: #fff; font-weight: 700; display: grid; place-items: center; flex-shrink: 0;
    }
    .user-meta { flex: 1; min-width: 0; }
    .u-name { font-size: 12.5px; font-weight: 600; color: var(--text); }
    .u-role { font-size: 11px; color: var(--text-faint); text-transform: uppercase; }
    .main-col { flex: 1; min-width: 0; display: flex; flex-direction: column; }
    .topbar {
      height: 60px; padding: 0 24px; border-bottom: 1px solid var(--border);
      background: var(--bg-elevated); display: flex; align-items: center; justify-content: space-between;
      position: sticky; top: 0; z-index: 20;
    }
    .tb-left, .tb-right { display: flex; align-items: center; gap: 12px; }
    .status-pill {
      display: inline-flex; align-items: center; gap: 8px; font-size: 12px; color: var(--text-muted);
      padding: 5px 12px; border-radius: 999px; background: var(--surface-soft); border: 1px solid var(--border);
    }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--green); box-shadow: 0 0 8px var(--green); }
    .budget-pill {
      font-size: 12px; color: var(--text-muted); padding: 6px 12px; border-radius: 999px;
      border: 1px solid var(--border); background: var(--surface-soft);
    }
    .budget-pill strong { color: var(--green); }
    .icon-btn {
      width: 34px; height: 34px; border-radius: 9px; border: 1px solid var(--border);
      background: var(--surface-soft); color: var(--text); cursor: pointer; font-size: 15px;
      display: grid; place-items: center;
    }
    .icon-btn:hover { background: var(--surface-hover); }
    .content { flex: 1; padding: 24px; max-width: 1480px; width: 100%; margin: 0 auto; }
    @media (max-width: 768px) {
      .sidebar { position: fixed; z-index: 50; }
      .shell.collapsed .sidebar { width: 0; overflow: hidden; border: none; }
      .content { padding: 16px; }
    }
  `]
})
export class ShellComponent implements OnInit {
  auth = inject(AuthService);
  theme = inject(ThemeService);
  private http = inject(HttpClient);

  collapsed = signal(false);
  spend = signal(0);
  limit = signal(1000);
  remaining = signal(1000);
  budgetPct = signal(0);

  navItems = [
    { path: '/', label: 'Overview', icon: '◈', exact: true },
    { path: '/tracks', label: '5 Content Tracks', icon: '📅', exact: false },
    { path: '/research', label: 'Research Studio', icon: '◎', exact: false },
    { path: '/content', label: 'Content Studio', icon: '✎', exact: false },
    { path: '/characters', label: 'Characters & Voices', icon: '☺', exact: false },
    { path: '/filmmaker', label: 'Free Filmmaker AI', icon: '🎬', exact: false },
    { path: '/studio-editor', label: 'Studio Editor', icon: '✂', exact: false },
    { path: '/videos', label: 'Video Studio', icon: '▶', exact: false },
    { path: '/publishing', label: 'Publishing Studio', icon: '↗', exact: false },
    { path: '/analytics', label: 'Analytics & Learning', icon: '◔', exact: false },
    { path: '/budget', label: 'Budget (₹1,000/mo)', icon: '₹', exact: false },
    { path: '/automation', label: 'Automation (n8n)', icon: '⟳', exact: false },
    { path: '/settings', label: 'Settings & Security', icon: '⚙', exact: false },
  ];

  ngOnInit() {
    this.http.get<any>('/api/budget/summary').subscribe({
      next: (b) => {
        this.spend.set(b.monthly_spend_inr || 0);
        this.limit.set(b.monthly_limit_inr || 1000);
        this.remaining.set(b.remaining_monthly_inr ?? 1000);
        this.budgetPct.set(Math.min(100, b.percent_used || 0));
      },
      error: () => {}
    });
  }
}
