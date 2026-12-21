import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterLink } from '@angular/router';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [CommonModule, RouterLink],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Production Command Center</h1>
        <p class="page-desc">Live overview of Axisora Forge research, scripts, video rendering, QA, publishing, and budget.</p>
      </div>
      <div class="btn-row">
        <a routerLink="/research" class="btn">◎ Research Studio</a>
        <a routerLink="/content" class="btn">✎ Content Studio</a>
        <button class="btn btn-primary" (click)="runResearchNow()" [disabled]="running()">
          {{ running() ? 'Researching...' : '⟳ Discover Topics Now' }}
        </button>
      </div>
    </div>

    <div class="grid grid-kpis mb-3" *ngIf="data() as d">
      <div class="kpi">
        <div class="kpi-label">Topics Researched <span>◎</span></div>
        <div class="kpi-value">{{ d.kpis.total_topics }}</div>
        <div class="kpi-meta">Verified permitted sources</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Scripts Generated <span>✎</span></div>
        <div class="kpi-value">{{ d.kpis.scripts_generated }}</div>
        <div class="kpi-meta">Versioned episodes</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Videos Rendered <span>▶</span></div>
        <div class="kpi-value">{{ d.kpis.videos_generated }}</div>
        <div class="kpi-meta">Local FFmpeg H.264</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Published Live <span>↗</span></div>
        <div class="kpi-value">{{ d.kpis.videos_published }}</div>
        <div class="kpi-meta">YouTube &amp; Instagram</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Pending Approval <span>◷</span></div>
        <div class="kpi-value" style="color: var(--amber)">{{ d.kpis.pending_approvals }}</div>
        <div class="kpi-meta">Passed QA gate</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Failed Jobs <span>⚠</span></div>
        <div class="kpi-value" [style.color]="d.kpis.failed_jobs > 0 ? 'var(--red)' : 'var(--green)'">{{ d.kpis.failed_jobs }}</div>
        <div class="kpi-meta">Bounded retries</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">YouTube Views <span>YT</span></div>
        <div class="kpi-value">{{ d.kpis.youtube_views }}</div>
        <div class="kpi-meta">+{{ d.kpis.subscribers_gained }} subscribers</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Instagram Views <span>IG</span></div>
        <div class="kpi-value">{{ d.kpis.instagram_views }}</div>
        <div class="kpi-meta">Synced from Graph API</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">AI Spend (Month) <span>₹</span></div>
        <div class="kpi-value mono">₹{{ d.kpis.monthly_spend_inr.toFixed(2) }}</div>
        <div class="kpi-meta">₹{{ d.kpis.remaining_budget_inr.toFixed(2) }} left of ₹{{ d.kpis.monthly_limit_inr }}</div>
      </div>
    </div>

    <div class="grid grid-2 mb-3" *ngIf="data() as d">
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">14-Day Platform Views Trend</div>
            <div class="card-subtitle">Real synced data from YouTube Data API &amp; Instagram Insights</div>
          </div>
          <div class="btn-row">
            <span class="badge badge-brand">YouTube</span>
            <span class="badge badge-info">Instagram</span>
          </div>
        </div>
        <svg viewBox="0 0 600 190" class="chart-svg">
          <line x1="36" y1="20" x2="585" y2="20" stroke="currentColor" stroke-opacity="0.08"/>
          <line x1="36" y1="85" x2="585" y2="85" stroke="currentColor" stroke-opacity="0.08"/>
          <line x1="36" y1="150" x2="585" y2="150" stroke="currentColor" stroke-opacity="0.14"/>
          <polyline [attr.points]="linePoints(d.views_trend, 'youtube')" fill="none" stroke="#ff6b2b" stroke-width="3" stroke-linejoin="round"/>
          <polyline [attr.points]="linePoints(d.views_trend, 'instagram')" fill="none" stroke="#22d3ee" stroke-width="3" stroke-linejoin="round"/>
          <text x="310" y="96" text-anchor="middle" fill="var(--text-faint)" font-size="13" *ngIf="!hasViews(d.views_trend)">
            Connect YouTube / Instagram OAuth to populate live view trends
          </text>
        </svg>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">AI Provider &amp; Publishing Readiness</div>
            <div class="card-subtitle">Transparent live configuration status (₹1,000/month hard cap)</div>
          </div>
        </div>
        <div class="prov-list">
          <div class="prov-item" *ngFor="let p of d.ai_providers">
            <div>
              <strong>{{ p.name }}</strong>
              <div class="text-faint" style="font-size: 11.5px">{{ p.tier_note }}</div>
            </div>
            <span class="badge" [class.badge-success]="p.configured" [class.badge-warn]="!p.configured">
              {{ p.configured ? 'Ready' : 'Key Missing' }}
            </span>
          </div>
        </div>
      </div>
    </div>

    <div class="grid grid-2" *ngIf="data() as d">
      <div class="card">
        <div class="card-header">
          <div class="card-title">Recent Videos</div>
          <a routerLink="/videos" class="btn btn-sm">Open Studio</a>
        </div>
        <div class="empty-state" *ngIf="d.recent_videos.length === 0">
          <strong>No rendered videos yet</strong>
          Discover a topic, generate a script, and hit Render in Video Studio.
        </div>
        <div class="vid-row" *ngFor="let v of d.recent_videos">
          <img *ngIf="v.thumbnail_url" [src]="v.thumbnail_url" class="v-thumb" alt="thumbnail" />
          <div class="v-thumb placeholder" *ngIf="!v.thumbnail_url">▶</div>
          <div class="v-info">
            <div class="v-title truncate">{{ v.title }}</div>
            <div class="text-faint" style="font-size: 11.5px">
              {{ v.format_preset }} • {{ v.duration_sec.toFixed(1) }}s • QA {{ v.qa_score }}/100
            </div>
          </div>
          <span class="badge" [class.badge-success]="v.qa_passed" [class.badge-danger]="v.status === 'Failed'" [class.badge-warn]="v.status === 'Generating'">
            {{ v.status }}
          </span>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div class="card-title">Recent Workflow Executions</div>
          <a routerLink="/automation" class="btn btn-sm">View All</a>
        </div>
        <div class="empty-state" *ngIf="d.recent_workflows.length === 0">
          <strong>No workflow runs yet</strong>
          Trigger research or connect n8n cron workflows to begin autonomous runs.
        </div>
        <div class="table-wrap" *ngIf="d.recent_workflows.length > 0">
          <table>
            <thead><tr><th>Workflow</th><th>Trigger</th><th>Status</th><th>Time</th></tr></thead>
            <tbody>
              <tr *ngFor="let w of d.recent_workflows">
                <td class="mono">{{ w.workflow_name }}</td>
                <td>{{ w.trigger_source }}</td>
                <td>
                  <span class="badge" [class.badge-success]="w.status === 'succeeded'" [class.badge-danger]="w.status === 'failed'" [class.badge-info]="w.status === 'running' || w.status === 'queued'">
                    {{ w.status }}
                  </span>
                </td>
                <td class="text-faint">{{ w.created_at | date:'short' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .chart-svg { width: 100%; height: 190px; display: block; color: var(--text); }
    .prov-list { display: flex; flex-direction: column; gap: 10px; }
    .prov-item { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 10px; background: var(--surface-soft); border: 1px solid var(--border); }
    .vid-row { display: flex; align-items: center; gap: 12px; padding: 10px 0; border-bottom: 1px solid var(--border); }
    .vid-row:last-child { border-bottom: none; }
    .v-thumb { width: 46px; height: 64px; border-radius: 8px; object-fit: cover; flex-shrink: 0; border: 1px solid var(--border); }
    .v-thumb.placeholder { display: grid; place-items: center; background: var(--surface-soft); color: var(--text-faint); }
    .v-info { flex: 1; min-width: 0; }
    .v-title { font-weight: 600; font-size: 13px; }
  `]
})
export class DashboardComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);

  data = signal<any | null>(null);
  running = signal(false);

  ngOnInit() {
    this.load();
  }

  load() {
    this.http.get<any>('/api/dashboard/overview').subscribe({
      next: (res) => this.data.set(res),
      error: () => this.toast.show('Failed to load dashboard overview', 'error')
    });
  }

  runResearchNow() {
    this.running.set(true);
    this.http.post<any>('/api/research/run?max_per_source=5', {}).subscribe({
      next: (res) => {
        this.running.set(false);
        this.toast.show(`Discovered ${res.topics_created} new topic(s) from ${res.sources_checked} permitted sources!`, 'success');
        this.load();
      },
      error: () => {
        this.running.set(false);
        this.toast.show('Research run failed', 'error');
      }
    });
  }

  hasViews(rows: any[]): boolean {
    return rows.some((r) => (r.youtube || 0) + (r.instagram || 0) > 0);
  }

  linePoints(rows: any[], key: string): string {
    if (!rows.length) return '';
    const maxVal = Math.max(10, ...rows.map((r) => Math.max(r.youtube || 0, r.instagram || 0)));
    return rows
      .map((r, i) => {
        const x = 40 + (i / Math.max(1, rows.length - 1)) * 540;
        const y = 148 - ((r[key] || 0) / maxVal) * 124;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  }
}
