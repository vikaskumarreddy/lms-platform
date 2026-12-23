import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from '../core/auth.service';
import { ThemeService } from '../core/theme.service';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-shell',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink, RouterLinkActive, RouterOutlet],
  template: `
    <div class="shell" [class.collapsed]="collapsed()">
      <aside class="sidebar">
        <div class="brand">
          <img src="assets/axisora_logo.jpg" alt="Axisora Forge" class="logo" />
          <div class="brand-text" *ngIf="!collapsed()">
            <div class="brand-name truncate">{{ auth.activeAccount()?.name || 'Axisora Forge' }}</div>
            <div class="brand-tag truncate">{{ auth.activeAccount()?.tagline || 'Learn. Build. Laugh. Grow.' }}</div>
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

            <!-- YouTube / Instagram-style Channel / Account Switcher -->
            <div class="acct-switcher">
              <button class="acct-btn" (click)="acctMenuOpen.set(!acctMenuOpen())" title="Switch active channel / account">
                <span class="acct-dot" [style.background]="auth.activeAccount()?.accent_color || '#FF6B2B'">
                  {{ (auth.activeAccount()?.name || 'A')[0] }}
                </span>
                <span class="acct-meta">
                  <span class="acct-name">{{ auth.activeAccount()?.name || 'Select Account' }}</span>
                  <span class="acct-sub mono">{{ auth.activeAccount()?.handle || 'channel' }}</span>
                </span>
                <span class="plat-dots" *ngIf="auth.activeAccount() as aa">
                  <span class="pdot" [class.on]="aa.youtube_connected" title="YouTube">YT</span>
                  <span class="pdot" [class.on]="aa.instagram_connected" title="Instagram">IG</span>
                </span>
                <span class="caret">▾</span>
              </button>

              <div class="acct-menu" *ngIf="acctMenuOpen()">
                <div class="acct-menu-hdr">
                  <span>Your Channels / Accounts</span>
                  <span class="text-faint" style="font-size:10.5px">{{ auth.currentUser()?.email }}</span>
                </div>
                <button
                  *ngFor="let a of auth.accounts()"
                  class="acct-opt"
                  [class.active]="auth.activeAccount()?.id === a.id"
                  (click)="switchTo(a.id)"
                >
                  <span class="acct-dot sm" [style.background]="a.accent_color || '#FF6B2B'">{{ a.name[0] }}</span>
                  <div class="acct-opt-info">
                    <div class="ao-name">{{ a.name }}</div>
                    <div class="ao-meta mono">
                      {{ a.handle }} · {{ a.videos_count ?? 0 }} vids
                      <span *ngIf="a.youtube_connected" style="color:var(--green)"> · YT</span>
                      <span *ngIf="a.instagram_connected" style="color:var(--cyan)"> · IG</span>
                    </div>
                  </div>
                  <span *ngIf="auth.activeAccount()?.id === a.id" class="check">✓</span>
                </button>

                <div class="acct-divider"></div>
                <button class="acct-add-btn" (click)="showNewAcct.set(!showNewAcct())">+ Create New Channel / Account</button>

                <div class="acct-new-form" *ngIf="showNewAcct()">
                  <input [(ngModel)]="newAcctName" placeholder="Channel name (e.g., Telugu Tech Hub)" />
                  <input [(ngModel)]="newAcctHandle" placeholder="Handle (e.g., @telugutechhub)" />
                  <div style="display:flex;gap:6px;align-items:center">
                    <input type="color" [(ngModel)]="newAcctColor" style="width:36px;height:30px;padding:0;border:none;background:none" />
                    <label style="font-size:11px;display:flex;gap:5px;align-items:center;color:var(--text-muted)">
                      <input type="checkbox" [(ngModel)]="newAcctSeed" /> Add 5 starter tracks
                    </label>
                  </div>
                  <button class="btn btn-primary btn-sm" (click)="createNewAccount()" [disabled]="creatingAcct()">
                    {{ creatingAcct() ? 'Creating...' : 'Create & Switch' }}
                  </button>
                </div>

                <div class="acct-divider"></div>
                <button class="acct-signout" (click)="auth.logout()">⏻ Sign Out / Switch User</button>
              </div>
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
    .acct-switcher { position: relative; }
    .acct-btn {
      display: inline-flex; align-items: center; gap: 9px; padding: 5px 12px 5px 6px;
      border-radius: 12px; border: 1px solid var(--border); background: var(--surface-soft);
      color: var(--text); cursor: pointer; transition: border-color 0.14s ease;
    }
    .acct-btn:hover { border-color: var(--brand); }
    .acct-dot {
      width: 28px; height: 28px; border-radius: 8px; color: #fff; font-weight: 800;
      font-size: 13px; display: grid; place-items: center; flex-shrink: 0;
    }
    .acct-dot.sm { width: 26px; height: 26px; font-size: 12px; }
    .acct-meta { display: flex; flex-direction: column; align-items: flex-start; line-height: 1.15; }
    .acct-name { font-size: 12.5px; font-weight: 700; max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .acct-sub { font-size: 10px; color: var(--text-faint); }
    .plat-dots { display: inline-flex; gap: 3px; margin-left: 2px; }
    .pdot { font-size: 9px; font-weight: 700; padding: 1px 4px; border-radius: 4px; background: rgba(148,163,184,0.16); color: var(--text-faint); }
    .pdot.on { background: rgba(16,185,129,0.2); color: var(--green); }
    .caret { font-size: 11px; color: var(--text-faint); }
    .acct-menu {
      position: absolute; top: calc(100% + 8px); left: 0; width: 290px; z-index: 60;
      background: var(--bg-elevated); border: 1px solid var(--border); border-radius: 14px;
      padding: 8px; box-shadow: 0 18px 40px rgba(0,0,0,0.45); display: flex; flex-direction: column; gap: 4px;
    }
    .acct-menu-hdr { display: flex; flex-direction: column; padding: 6px 8px; font-size: 11.5px; font-weight: 700; color: var(--text); }
    .acct-opt {
      display: flex; align-items: center; gap: 9px; width: 100%; padding: 8px; border-radius: 9px;
      border: none; background: transparent; color: var(--text); cursor: pointer; text-align: left;
    }
    .acct-opt:hover { background: var(--surface-soft); }
    .acct-opt.active { background: var(--brand-soft); }
    .acct-opt-info { flex: 1; min-width: 0; }
    .ao-name { font-size: 12.5px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .ao-meta { font-size: 10px; color: var(--text-faint); }
    .check { color: var(--brand); font-weight: 800; font-size: 13px; }
    .acct-divider { height: 1px; background: var(--border); margin: 4px 0; }
    .acct-add-btn { width: 100%; padding: 7px 10px; border-radius: 8px; border: 1px dashed var(--border); background: transparent; color: var(--cyan); font-size: 12px; font-weight: 600; cursor: pointer; text-align: left; }
    .acct-add-btn:hover { background: var(--surface-soft); }
    .acct-new-form { display: flex; flex-direction: column; gap: 6px; padding: 8px; background: var(--surface-soft); border-radius: 9px; }
    .acct-signout { width: 100%; padding: 7px 10px; border-radius: 8px; border: none; background: transparent; color: var(--red); font-size: 12px; font-weight: 600; cursor: pointer; text-align: left; }
    .acct-signout:hover { background: rgba(239,68,68,0.1); }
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
  private toast = inject(ToastService);

  collapsed = signal(false);
  acctMenuOpen = signal(false);
  showNewAcct = signal(false);
  creatingAcct = signal(false);
  newAcctName = '';
  newAcctHandle = '';
  newAcctColor = '#22D3EE';
  newAcctSeed = true;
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
    this.auth.loadAccounts();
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

  switchTo(accountId: number) {
    this.acctMenuOpen.set(false);
    if (this.auth.activeAccount()?.id === accountId) return;
    this.auth.switchAccount(accountId);
  }

  createNewAccount() {
    if (!this.newAcctName.trim()) return;
    this.creatingAcct.set(true);
    this.auth.createAccount({
      name: this.newAcctName.trim(),
      handle: this.newAcctHandle.trim(),
      accent_color: this.newAcctColor,
      seed_defaults: this.newAcctSeed,
    }).subscribe({
      next: () => {
        this.creatingAcct.set(false);
        this.acctMenuOpen.set(false);
        this.showNewAcct.set(false);
        this.toast.show('New isolated channel account created! Switching...', 'success');
        window.location.reload();
      },
      error: (err) => {
        this.creatingAcct.set(false);
        this.toast.show(err?.error?.detail || 'Could not create account', 'error');
      }
    });
  }
}
