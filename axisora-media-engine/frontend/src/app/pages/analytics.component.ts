import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-analytics',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Analytics &amp; Learning Engine</h1>
        <p class="page-desc">Live YouTube &amp; Instagram performance metrics plus transparent, non-causal recommendations requiring admin approval.</p>
      </div>
      <div class="btn-row">
        <button class="btn" (click)="buildWeekly()">Generate Weekly Report</button>
        <button class="btn btn-primary" (click)="syncNow()">⟳ Sync Live Analytics</button>
      </div>
    </div>

    <div *ngIf="data() as d">
      <div class="alert-box info" *ngIf="!d.has_live_data">
        No live analytics records yet. Axisora Forge never injects simulated metrics — connect authorized YouTube/Instagram accounts and publish videos to see real audience performance.
      </div>

      <div class="grid grid-2 mb-3">
        <div class="card">
          <div class="card-title mb-2">Platform Comparison</div>
          <div class="empty-state" *ngIf="d.platform_comparison.length === 0"><strong>Awaiting published videos</strong>Sync will populate views, likes, comments, shares, retention &amp; subscribers.</div>
          <table *ngIf="d.platform_comparison.length > 0">
            <thead><tr><th>Platform</th><th>Views</th><th>Likes</th><th>Comments</th><th>Shares</th><th>Retention</th></tr></thead>
            <tbody>
              <tr *ngFor="let p of d.platform_comparison">
                <td><span class="badge badge-info">{{ p.platform }}</span></td>
                <td class="mono">{{ p.views }}</td>
                <td class="mono">{{ p.likes }}</td>
                <td class="mono">{{ p.comments }}</td>
                <td class="mono">{{ p.shares }}</td>
                <td class="mono">{{ p.avg_retention_pct }}%</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="card">
          <div class="card-title mb-2">Category &amp; Series Performance</div>
          <div class="empty-state" *ngIf="d.category_performance.length === 0"><strong>No category data yet</strong>Will update automatically as platform analytics arrive.</div>
          <div class="bar-row" *ngFor="let c of d.category_performance">
            <span>{{ c.name }}</span>
            <div class="bar-track" style="flex:1"><div class="bar-fill" [style.width.%]="pct(c.views, d.category_performance)"></div></div>
            <span class="mono">{{ c.views }}</span>
          </div>
        </div>
      </div>

      <div class="card mb-3">
        <div class="card-header">
          <div>
            <div class="card-title">Learning Recommendations</div>
            <div class="card-subtitle">Correlations only — strategy &amp; brand identity never change without your authorization</div>
          </div>
          <button class="btn btn-sm" (click)="refreshRecs()">Refresh Signals</button>
        </div>
        <div class="empty-state" *ngIf="d.recommendations.length === 0"><strong>Not enough historical records yet</strong>Collect at least 2 analytics snapshots to unlock correlation signals.</div>
        <div class="rec-item" *ngFor="let r of d.recommendations">
          <div>
            <div class="btn-row">
              <span class="badge badge-violet">{{ r.dimension }}</span>
              <strong>{{ r.title }}</strong>
              <span class="text-faint mono" style="font-size:11px">conf {{ (r.confidence * 100).toFixed(0) }}% • n={{ r.sample_size }}</span>
            </div>
            <div class="text-muted mt-1" style="font-size: 12.5px">{{ r.insight }}</div>
            <div style="font-size: 12.5px; margin-top: 3px"><em>Suggested action:</em> {{ r.action }}</div>
          </div>
          <div class="btn-row">
            <span class="badge badge-success" *ngIf="r.status === 'accepted'">Accepted</span>
            <button class="btn btn-success btn-sm" *ngIf="r.status === 'proposed'" (click)="setRec(r.id, 'accepted')">Accept</button>
            <button class="btn btn-sm" *ngIf="r.status === 'proposed'" (click)="setRec(r.id, 'dismissed')">Dismiss</button>
          </div>
        </div>
      </div>

      <div class="card" *ngIf="d.weekly_reports.length > 0">
        <div class="card-title mb-2">Weekly Performance Reports</div>
        <div class="rep-item" *ngFor="let w of d.weekly_reports">
          <div class="mono" style="font-size:12px; color: var(--brand)">{{ w.week_start }} → {{ w.week_end }}</div>
          <p class="mt-1" style="margin: 4px 0 0">{{ w.summary }}</p>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .bar-row { display: flex; align-items: center; gap: 12px; margin-bottom: 10px; font-size: 13px; }
    .rec-item { display: flex; justify-content: space-between; align-items: center; gap: 14px; padding: 12px 0; border-bottom: 1px solid var(--border); flex-wrap: wrap; }
    .rec-item:last-child { border-bottom: none; }
    .rep-item { padding: 12px 0; border-bottom: 1px solid var(--border); }
    .rep-item:last-child { border-bottom: none; }
  `]
})
export class AnalyticsComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);

  data = signal<any | null>(null);

  ngOnInit() {
    this.load();
  }

  load() {
    this.http.get<any>('/api/analytics/overview').subscribe((r) => this.data.set(r));
  }

  syncNow() {
    this.http.post<any>('/api/analytics/sync', {}).subscribe((res) => {
      this.toast.show(`Synced ${res.synced} job(s), skipped ${res.skipped_disconnected} disconnected.`, 'info');
      this.load();
    });
  }

  buildWeekly() {
    this.http.post<any>('/api/analytics/weekly-report', {}).subscribe(() => {
      this.toast.show('Weekly report generated', 'success');
      this.load();
    });
  }

  refreshRecs() {
    this.http.post<any>('/api/analytics/recommendations/refresh', {}).subscribe((res) => {
      this.toast.show(`Generated ${res.generated} recommendation(s)`, 'info');
      this.load();
    });
  }

  setRec(id: number, status: string) {
    this.http.patch<any>(`/api/analytics/recommendations/${id}?status=${status}`, {}).subscribe(() => this.load());
  }

  pct(v: number, arr: any[]) {
    const m = Math.max(1, ...arr.map((x) => x.views || 0));
    return (v / m) * 100;
  }
}
