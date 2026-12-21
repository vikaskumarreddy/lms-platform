import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-publishing',
  standalone: true,
  imports: [CommonModule, RouterLink],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Publishing Studio</h1>
        <p class="page-desc">Official YouTube Data API v3 &amp; Instagram Graph API publishing with OAuth authorization and idempotent duplicate protection.</p>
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
            <div class="card-subtitle">Eligible Professional/Business account linked to a Facebook Page</div>
          </div>
          <span class="badge" [class.badge-success]="igConfigured()" [class.badge-warn]="!igConfigured()">
            {{ igConfigured() ? 'OAuth Ready' : 'Credentials Missing' }}
          </span>
        </div>
        <div class="alert-box info" *ngIf="!igConfigured()">
          Add <code>INSTAGRAM_APP_ID</code> and <code>INSTAGRAM_APP_SECRET</code> in <a routerLink="/settings">Settings → Account &amp; API Credentials</a> plus an HTTPS video URL (S3 or reverse proxy).
        </div>
        <div class="acct-row" *ngFor="let a of accountsBy('instagram')">
          <div><strong>{{ a.account_name }}</strong><div class="text-faint mono" style="font-size:11px">Token exp: {{ a.token_expires_at | date:'shortDate' }}</div></div>
          <span class="badge" [class.badge-success]="a.status === 'connected'" [class.badge-danger]="a.status !== 'connected'">{{ a.status }}</span>
        </div>
        <button class="btn btn-cyan btn-sm mt-2" (click)="connectOAuth('instagram')">Connect Instagram Account</button>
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
  `]
})
export class PublishingComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);

  accounts = signal<any[]>([]);
  jobs = signal<any[]>([]);
  ytConfigured = signal(false);
  igConfigured = signal(false);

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

  connectOAuth(platform: string) {
    this.http.get<any>(`/api/publishing/oauth/${platform}/start`).subscribe((res) => {
      if (res.configured && res.auth_url) {
        window.location.href = res.auth_url;
      } else {
        this.toast.show(res.message || `Configure ${platform} OAuth credentials first`, 'warning', 7000);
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
