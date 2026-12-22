import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-publishing',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Publishing Studio</h1>
        <p class="page-desc">Official YouTube Data API v3 &amp; Instagram Graph API (Unified Login Token / config_id) publishing with idempotent duplicate protection.</p>
      </div>
      <button class="btn btn-sm" (click)="load()">⟳ Refresh</button>
    </div>

    <div class="grid grid-2 mb-3">
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">YouTube Data API v3</div>
            <div class="card-subtitle">OAuth 2.0 resumable upload, thumbnails, privacy &amp; scheduled publish</div>
          </div>
          <span class="badge" [class.badge-success]="ytConfigured()" [class.badge-warn]="!ytConfigured()">
            {{ ytConfigured() ? 'OAuth Ready' : 'Credentials Missing' }}
          </span>
        </div>
        <div class="alert-box info" *ngIf="!ytConfigured()">
          Add <code>YOUTUBE_CLIENT_ID</code> and <code>YOUTUBE_CLIENT_SECRET</code> in <a routerLink="/settings">Settings → Account &amp; API Credentials</a> (stored encrypted in PostgreSQL). No fake uploads are performed without real authorization.
        </div>
        <div class="acct-row" *ngFor="let a of accountsBy('youtube')">
          <div><strong>{{ a.account_name }}</strong><div class="text-faint mono" style="font-size:11px">{{ a.external_account_id }}</div></div>
          <span class="badge" [class.badge-success]="a.status === 'connected'" [class.badge-danger]="a.status !== 'connected'">{{ a.status }}</span>
        </div>
        <button class="btn btn-primary btn-sm mt-2" (click)="connectOAuth('youtube')">Connect YouTube Channel</button>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Instagram Graph API (Reels)</div>
            <div class="card-subtitle">Meta Unified Login — connect directly with Access Token &amp; Configuration ID</div>
          </div>
          <span class="badge" [class.badge-success]="igConfigured()" [class.badge-warn]="!igConfigured()">
            {{ igConfigured() ? 'Ready' : 'Token Needed' }}
          </span>
        </div>
        <div class="acct-row" *ngFor="let a of accountsBy('instagram')">
          <div><strong>{{ a.account_name }}</strong><div class="text-faint mono" style="font-size:11px">ID: {{ a.external_account_id }} · Check: {{ a.token_expires_at | date:'shortDate' }}</div></div>
          <span class="badge" [class.badge-success]="a.status === 'connected'" [class.badge-danger]="a.status !== 'connected'">{{ a.status }}</span>
        </div>

        <div class="ig-token-box">
          <div class="text-faint" style="font-size:11.5px; margin-bottom:6px">
            <strong>Direct Token Connect (Meta Unified Login):</strong> Paste your System User / long-lived token below — we verify it live and auto-discover your IG Professional Account ID.
          </div>
          <input class="input" type="password" placeholder="Access Token (EAA...)" [(ngModel)]="igToken" style="margin-bottom:6px; width:100%" />
          <div class="ig-row">
            <input class="input" type="text" placeholder="Configuration ID (config_id, optional)" [(ngModel)]="igConfigId" />
            <input class="input" type="text" placeholder="IG Account ID (optional)" [(ngModel)]="igAccountId" />
          </div>
          <div class="btn-row mt-2">
            <button class="btn btn-cyan btn-sm" [disabled]="igConnecting()" (click)="connectIgToken()">
              {{ igConnecting() ? 'Verifying…' : 'Connect with Token' }}
            </button>
            <button class="btn btn-sm" (click)="connectOAuth('instagram')">Unified Login Redirect</button>
          </div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">Publishing Queue ({{ jobs().length }})</div>
          <div class="card-subtitle">Every job carries a SHA-256 idempotency key preventing duplicate uploads across retries</div>
        </div>
      </div>
      <div class="empty-state" *ngIf="jobs().length === 0">
        <strong>Queue is empty</strong>
        Approve a QA-passed video in Video Studio and click "Queue YouTube" or "Queue Instagram".
      </div>
      <div class="table-wrap" *ngIf="jobs().length > 0">
        <table>
          <thead><tr><th>Title</th><th>Platform</th><th>Privacy</th><th>Status</th><th>Attempts</th><th>Idempotency</th><th>Actions</th></tr></thead>
          <tbody>
            <tr *ngFor="let j of jobs()">
              <td>
                <strong>{{ j.title }}</strong>
                <div style="color: var(--amber); font-size: 11.5px" *ngIf="j.last_error">{{ j.last_error }}</div>
                <a *ngIf="j.external_url" [href]="j.external_url" target="_blank" style="font-size:11.5px">View Live ↗</a>
              </td>
              <td><span class="badge badge-info">{{ j.platform }}</span></td>
              <td class="mono">{{ j.privacy_status }}</td>
              <td>
                <span class="badge" [class.badge-success]="j.status === 'Published'" [class.badge-danger]="j.status === 'Failed'" [class.badge-warn]="j.status === 'Awaiting Authorization' || j.status === 'Paused'">
                  {{ j.status }}
                </span>
              </td>
              <td class="mono">{{ j.attempts }}/{{ j.max_attempts }}</td>
              <td class="mono text-faint" style="font-size:11px">{{ j.idempotency_key.slice(0, 12) }}…</td>
              <td>
                <div class="btn-row">
                  <button class="btn btn-sm btn-primary" *ngIf="j.status !== 'Published' && j.status !== 'Cancelled'" (click)="executeNow(j.id)">Run</button>
                  <button class="btn btn-sm" *ngIf="j.status === 'Scheduled' || j.status === 'Paused'" (click)="togglePause(j)">{{ j.paused ? 'Resume' : 'Pause' }}</button>
                  <button class="btn btn-sm btn-danger" *ngIf="j.status !== 'Published' && j.status !== 'Cancelled'" (click)="cancel(j.id)">Cancel</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  `,
  styles: [`
    .acct-row { display: flex; justify-content: space-between; align-items: center; padding: 8px 10px; border-radius: 10px; background: var(--surface-soft); margin-top: 8px; }
    .ig-token-box { margin-top: 10px; padding: 10px; border-radius: 10px; background: var(--surface-soft); border: 1px solid var(--border); }
    .ig-row { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  `]
})
export class PublishingComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);

  accounts = signal<any[]>([]);
  jobs = signal<any[]>([]);
  ytConfigured = signal(false);
  igConfigured = signal(false);
  igConnecting = signal(false);

  igToken = '';
  igConfigId = '';
  igAccountId = '';

  ngOnInit() {
    this.load();
  }

  load() {
    this.http.get<any>('/api/publishing/accounts').subscribe((r) => {
      this.accounts.set(r.accounts || []);
      this.ytConfigured.set(!!r.youtube_oauth_configured);
      this.igConfigured.set(!!r.instagram_oauth_configured);
    });
    this.http.get<any[]>('/api/publishing/jobs').subscribe((r) => this.jobs.set(r));
  }

  accountsBy(p: string) {
    return this.accounts().filter((a) => a.platform === p);
  }

  connectIgToken() {
    if (!this.igToken.trim() && !this.igConfigured()) {
      this.toast.show('Paste your Meta Access Token (EAA...) first', 'warning');
      return;
    }
    this.igConnecting.set(true);
    this.http.post<any>('/api/publishing/instagram/connect-token', {
      access_token: this.igToken.trim(),
      config_id: this.igConfigId.trim(),
      account_id: this.igAccountId.trim(),
    }).subscribe({
      next: (res) => {
        this.igConnecting.set(false);
        this.igToken = '';
        this.toast.show(`Connected Instagram: ${res.account.account_name}`, 'success');
        this.load();
      },
      error: (err) => {
        this.igConnecting.set(false);
        this.toast.show(err?.error?.detail || 'Failed to verify Instagram token', 'danger', 8000);
      },
    });
  }

  connectOAuth(platform: string) {
    this.http.get<any>(`/api/publishing/oauth/${platform}/start`).subscribe((res) => {
      if (res.configured && res.auth_url) {
        window.location.href = res.auth_url;
      } else {
        this.toast.show(res.message || `Configure ${platform} credentials first`, 'warning', 7000);
      }
    });
  }

  executeNow(id: number) {
    this.http.post<any>(`/api/publishing/jobs/${id}/execute`, {}).subscribe((res) => {
      this.toast.show(`Job #${id}: ${res.job.status}`, res.job.status === 'Published' ? 'success' : 'warning');
      this.load();
    });
  }

  togglePause(j: any) {
    this.http.post<any>(`/api/publishing/jobs/${j.id}/pause?paused=${!j.paused}`, {}).subscribe(() => this.load());
  }

  cancel(id: number) {
    this.http.post<any>(`/api/publishing/jobs/${id}/cancel`, {}).subscribe(() => {
      this.toast.show('Job cancelled', 'info');
      this.load();
    });
  }
}
