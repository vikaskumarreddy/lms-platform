import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-automation',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Automation &amp; n8n Orchestration</h1>
        <p class="page-desc">HMAC-signed n8n webhook coordination, daily IST schedule, manual pipeline triggers, and execution audit history.</p>
      </div>
      <div class="btn-row">
        <a href="http://localhost:5678" target="_blank" class="btn">Open n8n UI ↗</a>
        <button class="btn btn-primary" (click)="trigger('daily_pipeline')">▶ Trigger Daily Pipeline</button>
      </div>
    </div>

    <div class="grid grid-2 mb-3">
      <div class="card">
        <div class="card-title mb-2">Daily Schedule (Asia/Kolkata IST)</div>
        <div class="grid grid-2">
          <div class="field"><label>Videos per Day</label><input type="number" [(ngModel)]="schedule.videos_per_day" min="1" max="5" /></div>
          <div class="field"><label>Default Export Format</label>
            <select [(ngModel)]="schedule.default_format_preset">
              <option value="reels_9x16">Instagram Reels (9:16)</option>
              <option value="shorts_9x16">YouTube Shorts (9:16)</option>
              <option value="youtube_16x9">YouTube Landscape (16:9)</option>
            </select>
          </div>
          <div class="field"><label>Research Time (IST)</label><input [(ngModel)]="schedule.research_time_ist" /></div>
          <div class="field"><label>Generation Time (IST)</label><input [(ngModel)]="schedule.generation_time_ist" /></div>
          <div class="field"><label>Render Time (IST)</label><input [(ngModel)]="schedule.render_time_ist" /></div>
          <div class="field"><label>Publish Time (IST)</label><input [(ngModel)]="schedule.publish_time_ist" /></div>
        </div>
        <div class="btn-row mt-2">
          <label style="display:flex; gap:6px; align-items:center; font-size:13px"><input type="checkbox" style="width:auto" [(ngModel)]="schedule.enabled" /> Automation Enabled</label>
          <label style="display:flex; gap:6px; align-items:center; font-size:13px"><input type="checkbox" style="width:auto" [(ngModel)]="schedule.require_human_approval" /> Require Human Approval</label>
          <button class="btn btn-primary btn-sm" (click)="saveSchedule()">Save Schedule</button>
        </div>
      </div>

      <div class="card">
        <div class="card-title mb-2">Quick Manual Triggers</div>
        <p class="text-muted" style="font-size: 13px">Dispatches jobs directly into Redis RQ queues processed by background workers.</p>
        <div class="trigger-stack">
          <button class="btn" (click)="trigger('research_cycle')">◎ Run Research Cycle (Queue: research)</button>
          <button class="btn" (click)="trigger('daily_pipeline')">◈ Run Full Autonomous Pipeline (Research → Script → Render → QA)</button>
          <button class="btn" (click)="trigger('analytics_sync')">◔ Sync Platform Analytics (Queue: analytics)</button>
        </div>
        <div class="alert-box info mt-3">
          Import ready-to-use workflows from <code>n8n/workflows/</code> into n8n at <code>localhost:5678</code>.
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div class="card-title">Execution History ({{ executions().length }})</div>
        <button class="btn btn-sm" (click)="load()">⟳ Refresh</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Workflow</th><th>Trigger</th><th>Status</th><th>Started</th><th>Error / Summary</th></tr></thead>
          <tbody>
            <tr *ngFor="let e of executions()">
              <td class="mono">#{{ e.id }}</td>
              <td class="mono"><strong>{{ e.workflow_name }}</strong></td>
              <td><span class="badge">{{ e.trigger_source }}</span></td>
              <td>
                <span class="badge" [class.badge-success]="e.status === 'succeeded'" [class.badge-danger]="e.status === 'failed'" [class.badge-info]="e.status === 'running' || e.status === 'queued'">
                  {{ e.status }}
                </span>
              </td>
              <td class="text-faint">{{ e.created_at | date:'short' }}</td>
              <td class="mono text-faint" style="font-size:11.5px">{{ e.error_message || shortJson(e.result_payload) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  `,
  styles: [`
    .trigger-stack { display: flex; flex-direction: column; gap: 10px; margin-top: 12px; }
  `]
})
export class AutomationComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);

  executions = signal<any[]>([]);
  schedule: any = { enabled: false, videos_per_day: 1, research_time_ist: '07:00', generation_time_ist: '08:30', render_time_ist: '10:00', publish_time_ist: '18:30', default_format_preset: 'reels_9x16', require_human_approval: true };

  ngOnInit() {
    this.load();
  }

  load() {
    this.http.get<any[]>('/api/workflows/executions').subscribe((r) => this.executions.set(r));
    this.http.get<any>('/api/workflows/schedule').subscribe((s) => { if (s && Object.keys(s).length) this.schedule = s; });
  }

  saveSchedule() {
    this.http.put<any>('/api/workflows/schedule', this.schedule).subscribe(() => this.toast.show('Automation schedule saved', 'success'));
  }

  trigger(name: string) {
    this.http.post<any>(`/api/workflows/trigger/${name}`, {}).subscribe({
      next: (res) => {
        this.toast.show(`Queued ${name} (execution #${res.execution_id})`, 'success');
        this.load();
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Trigger failed', 'error')
    });
  }

  shortJson(val: any): string {
    try {
      const s = JSON.stringify(val || {});
      return s.length > 90 ? s.slice(0, 90) + '…' : s;
    } catch {
      return '';
    }
  }
}
