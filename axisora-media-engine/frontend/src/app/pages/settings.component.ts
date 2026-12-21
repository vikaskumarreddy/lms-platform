import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-settings',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Settings &amp; Security</h1>
        <p class="page-desc">Manage YouTube, Instagram, AI, TTS, Search, Storage &amp; SMTP credentials encrypted inside PostgreSQL — no .env editing required.</p>
      </div>
    </div>

    <div class="tabs">
      <button class="tab" [class.active]="tab() === 'credentials'" (click)="tab.set('credentials')">Account &amp; API Credentials</button>
      <button class="tab" [class.active]="tab() === 'brand'" (click)="tab.set('brand')">Brand &amp; Providers</button>
      <button class="tab" [class.active]="tab() === 'notifications'" (click)="tab.set('notifications')">Notifications ({{ notifications().length }})</button>
      <button class="tab" [class.active]="tab() === 'audit'" (click)="tab.set('audit')">Audit Logs</button>
    </div>

    <!-- Encrypted DB Credentials Vault -->
    <div *ngIf="tab() === 'credentials'">
      <div class="vault-banner mb-3">
        <div>
          <strong>Encrypted Database Credential Vault (Fernet + PostgreSQL)</strong>
          <div class="text-muted" style="font-size:12.5px">
            Secrets are encrypted at rest inside PostgreSQL <code>system_settings</code>. Only masked previews are ever returned to the browser. Empty fields leave existing saved keys untouched.
          </div>
        </div>
        <button class="btn btn-primary btn-sm" (click)="saveAllCredentials()" [disabled]="savingCreds()">
          {{ savingCreds() ? 'Saving...' : 'Save All Changes' }}
        </button>
      </div>

      <div class="grid grid-2" *ngIf="credGroups().length > 0">
        <div class="card" *ngFor="let g of credGroups()">
          <div class="card-header">
            <div class="card-title">{{ g.label }}</div>
            <button class="btn btn-sm" (click)="saveGroup(g)" [disabled]="savingCreds()">Save</button>
          </div>
          <div class="cred-field" *ngFor="let f of g.fields">
            <div class="cred-label-row">
              <label [for]="f.key">{{ f.label }} <span class="mono text-faint" style="font-size:10.5px">{{ f.key }}</span></label>
              <div class="cred-badges">
                <span class="badge" [class.badge-success]="f.source === 'database'" [class.badge-info]="f.source === 'env'" [class.badge-warn]="f.source === 'unset'">
                  {{ f.source === 'database' ? 'DB Encrypted' : (f.source === 'env' ? '.env Fallback' : 'Not Set') }}
                </span>
                <button *ngIf="f.source === 'database'" class="clear-btn" (click)="clearCredential(f.key)" title="Remove from database">✕</button>
              </div>
            </div>
            <input
              [id]="f.key"
              [type]="f.secret ? 'password' : 'text'"
              [(ngModel)]="credDraft[f.key]"
              [placeholder]="f.configured && f.secret ? ('Saved: ' + f.value_preview + '  (enter new to replace)') : f.placeholder"
              autocomplete="new-password"
            />
          </div>
        </div>
      </div>

      <div class="card" *ngIf="credError()">
        <div class="text-muted">{{ credError() }}</div>
      </div>
    </div>

    <div *ngIf="tab() === 'brand'" class="grid grid-2">
      <div class="card">
        <div class="card-title mb-2">Axisora Forge Brand Identity</div>
        <div class="field mb-2"><label>Brand Name</label><input [(ngModel)]="brand.name" /></div>
        <div class="field mb-2"><label>Tagline</label><input [(ngModel)]="brand.tagline" /></div>
        <div class="field mb-2"><label>Website</label><input [(ngModel)]="brand.website" /></div>
        <div class="field mb-2"><label>Social Handle</label><input [(ngModel)]="brand.social_handle" /></div>
        <div class="grid grid-2">
          <div class="field"><label>Primary Color</label><input [(ngModel)]="brand.primary_color" /></div>
          <div class="field"><label>Default Language</label>
            <select [(ngModel)]="brand.default_language">
              <option value="telugu-english">Telugu-English Mixed</option>
              <option value="english">English</option>
              <option value="telugu">Telugu</option>
            </select>
          </div>
        </div>
        <button class="btn btn-primary btn-sm mt-2" (click)="saveBrand()">Save Brand Settings</button>
      </div>

      <div class="card" *ngIf="providers() as p">
        <div class="card-title mb-2">Provider Readiness Matrix</div>
        <div class="group-title">AI Text Providers</div>
        <div class="row-item" *ngFor="let i of p.ai">
          <span>{{ i.name }}</span>
          <span class="badge" [class.badge-success]="i.configured" [class.badge-warn]="!i.configured">{{ i.configured ? 'Configured' : 'Not Set' }}</span>
        </div>
        <div class="group-title mt-2">Voice / TTS</div>
        <div class="row-item" *ngFor="let i of p.tts">
          <span>{{ i.name }}</span>
          <span class="badge" [class.badge-success]="i.configured" [class.badge-warn]="!i.configured">{{ i.configured ? 'Configured' : 'Not Set' }}</span>
        </div>
        <div class="group-title mt-2">Search Providers</div>
        <div class="row-item" *ngFor="let i of p.search">
          <span>{{ i.name }}</span>
          <span class="badge" [class.badge-success]="i.configured" [class.badge-warn]="!i.configured">{{ i.configured ? 'Configured' : 'Not Set' }}</span>
        </div>
        <div class="group-title mt-2">Social Publishing</div>
        <div class="row-item" *ngFor="let i of p.publishing">
          <span>{{ i.name }}</span>
          <span class="badge" [class.badge-success]="i.configured" [class.badge-warn]="!i.configured">{{ i.configured ? 'Configured' : 'Not Set' }}</span>
        </div>
        <div class="group-title mt-2">Media Storage</div>
        <div class="row-item">
          <span class="mono">{{ p.storage.backend }}</span>
          <span class="badge badge-info">{{ p.storage.s3_configured ? 'S3 Active' : 'Local Persistent' }}</span>
        </div>
      </div>
    </div>

    <div class="card" *ngIf="tab() === 'notifications'">
      <div class="card-header">
        <div class="card-title">System &amp; Pipeline Notifications</div>
        <button class="btn btn-sm" (click)="markAllRead()">Mark All Read</button>
      </div>
      <div class="empty-state" *ngIf="notifications().length === 0"><strong>No notifications</strong>Alerts for budget caps, QA checks, research, and publishing appear here.</div>
      <div class="note-row" *ngFor="let n of notifications()">
        <span class="badge" [class.badge-danger]="n.level === 'error'" [class.badge-warn]="n.level === 'warning'" [class.badge-success]="n.level === 'success'" [class.badge-info]="n.level === 'info'">{{ n.level }}</span>
        <div style="flex:1">
          <strong>{{ n.title }}</strong>
          <div class="text-muted" style="font-size:12.5px">{{ n.message }}</div>
        </div>
        <span class="text-faint" style="font-size:11.5px">{{ n.created_at | date:'short' }}</span>
      </div>
    </div>

    <div class="card" *ngIf="tab() === 'audit'">
      <div class="card-title mb-2">Security Audit Logs</div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Time</th><th>Action</th><th>Entity</th><th>IP</th><th>Details</th></tr></thead>
          <tbody>
            <tr *ngFor="let a of audits()">
              <td class="text-faint">{{ a.created_at | date:'short' }}</td>
              <td class="mono"><strong>{{ a.action }}</strong></td>
              <td class="mono">{{ a.entity_type }} #{{ a.entity_id }}</td>
              <td class="mono text-faint">{{ a.ip_address }}</td>
              <td class="mono text-faint" style="font-size:11px">{{ a.details | json }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  `,
  styles: [`
    .group-title { font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-faint); font-weight: 700; margin-bottom: 6px; }
    .row-item { display: flex; justify-content: space-between; align-items: center; padding: 7px 0; border-bottom: 1px solid var(--border); font-size: 13px; }
    .note-row { display: flex; align-items: center; gap: 12px; padding: 11px 0; border-bottom: 1px solid var(--border); }
    .vault-banner { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 14px 18px; border-radius: 12px; border: 1px solid rgba(45,212,191,0.35); background: rgba(45,212,191,0.08); }
    .cred-field { margin-bottom: 12px; }
    .cred-label-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 5px; font-size: 12.5px; font-weight: 600; }
    .cred-badges { display: inline-flex; align-items: center; gap: 6px; }
    .clear-btn { border: 1px solid var(--border); background: var(--surface-soft); color: var(--text-muted); border-radius: 6px; padding: 1px 6px; cursor: pointer; font-size: 11px; }
    .clear-btn:hover { color: #ef4444; border-color: #ef4444; }
  `]
})
export class SettingsComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);

  tab = signal<'credentials' | 'brand' | 'notifications' | 'audit'>('credentials');
  brand: any = { name: 'Axisora Forge', tagline: 'Learn. Build. Laugh. Grow.', website: 'https://axisoraforge.in', social_handle: '@axisoraforge', primary_color: '#FF6B2B', default_language: 'telugu-english' };
  providers = signal<any | null>(null);
  notifications = signal<any[]>([]);
  audits = signal<any[]>([]);

  credGroups = signal<any[]>([]);
  credDraft: Record<string, string> = {};
  savingCreds = signal(false);
  credError = signal('');

  ngOnInit() {
    this.loadOverview();
    this.loadCredentials();
    this.http.get<any[]>('/api/settings/notifications').subscribe((r) => this.notifications.set(r));
    this.http.get<any[]>('/api/settings/audit-logs').subscribe({ next: (r) => this.audits.set(r), error: () => {} });
  }

  loadOverview() {
    this.http.get<any>('/api/settings').subscribe((res) => {
      if (res.settings?.brand) this.brand = res.settings.brand;
      this.providers.set(res.providers);
    });
  }

  loadCredentials() {
    this.http.get<any>('/api/settings/credentials').subscribe({
      next: (res) => {
        this.credGroups.set(res.groups || []);
        this.credError.set('');
        const nextDraft: Record<string, string> = {};
        for (const g of res.groups || []) {
          for (const f of g.fields || []) {
            nextDraft[f.key] = f.secret ? '' : (f.value_preview || '');
          }
        }
        this.credDraft = nextDraft;
      },
      error: (err) => this.credError.set(err?.error?.detail || 'Admin role required to manage credentials.'),
    });
  }

  saveGroup(g: any) {
    const payload: Record<string, string> = {};
    for (const f of g.fields || []) {
      const val = (this.credDraft[f.key] || '').trim();
      if (val) payload[f.key] = val;
    }
    this.persistCredentials(payload, g.label);
  }

  saveAllCredentials() {
    const payload: Record<string, string> = {};
    for (const [k, v] of Object.entries(this.credDraft)) {
      const val = (v || '').trim();
      if (val) payload[k] = val;
    }
    this.persistCredentials(payload, 'all groups');
  }

  private persistCredentials(payload: Record<string, string>, label: string) {
    if (Object.keys(payload).length === 0) {
      this.toast.show('No new values entered to save.', 'info');
      return;
    }
    this.savingCreds.set(true);
    this.http.put<any>('/api/settings/credentials', payload).subscribe({
      next: (res) => {
        this.savingCreds.set(false);
        this.toast.show(`Saved ${(res.updated_keys || []).length} key(s) encrypted in DB (${label})`, 'success');
        this.loadCredentials();
        this.loadOverview();
        this.http.get<any[]>('/api/settings/audit-logs').subscribe({ next: (r) => this.audits.set(r), error: () => {} });
      },
      error: (err) => {
        this.savingCreds.set(false);
        this.toast.show(err?.error?.detail || 'Failed to save credentials', 'error');
      },
    });
  }

  clearCredential(key: string) {
    this.http.delete<any>(`/api/settings/credentials/${key}`).subscribe({
      next: () => {
        this.toast.show(`Removed ${key} from database vault`, 'info');
        this.loadCredentials();
        this.loadOverview();
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Failed to remove credential', 'error'),
    });
  }

  saveBrand() {
    this.http.put<any>('/api/settings/brand', this.brand).subscribe(() => this.toast.show('Brand settings saved', 'success'));
  }

  markAllRead() {
    this.http.post<any>('/api/settings/notifications/read-all', {}).subscribe(() => {
      this.http.get<any[]>('/api/settings/notifications').subscribe((r) => this.notifications.set(r));
    });
  }
}
