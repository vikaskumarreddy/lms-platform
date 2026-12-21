import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-budget',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Budget Guardrails (₹1,000 / Month)</h1>
        <p class="page-desc">Hard operational cap enforcing zero runaway AI spending across LLM, TTS, and search providers.</p>
      </div>
    </div>

    <div *ngIf="summary() as s">
      <div class="alert-box danger" *ngIf="s.is_paused">
        <strong>Pipeline Paused:</strong> Monthly AI spend has reached the hard cap (₹{{ s.monthly_spend_inr.toFixed(2) }} / ₹{{ s.monthly_limit_inr }}).
      </div>

      <div class="grid grid-kpis mb-3">
        <div class="kpi"><div class="kpi-label">Monthly Limit</div><div class="kpi-value mono">₹{{ s.monthly_limit_inr.toFixed(0) }}</div><div class="kpi-meta">Hard stop: {{ s.hard_stop ? 'ON' : 'OFF' }}</div></div>
        <div class="kpi"><div class="kpi-label">Spent This Month</div><div class="kpi-value mono">₹{{ s.monthly_spend_inr.toFixed(4) }}</div><div class="kpi-meta">{{ s.percent_used.toFixed(2) }}% used</div></div>
        <div class="kpi"><div class="kpi-label">Remaining Budget</div><div class="kpi-value mono" style="color: var(--green)">₹{{ s.remaining_monthly_inr.toFixed(2) }}</div><div class="kpi-meta">Alert at {{ s.alert_threshold_pct }}%</div></div>
        <div class="kpi"><div class="kpi-label">Today's Spend</div><div class="kpi-value mono">₹{{ s.daily_spend_inr.toFixed(4) }}</div><div class="kpi-meta">Daily cap: ₹{{ s.daily_limit_inr }}</div></div>
        <div class="kpi"><div class="kpi-label">Cost / Video</div><div class="kpi-value mono">₹{{ s.cost_per_video_inr.toFixed(4) }}</div><div class="kpi-meta">{{ s.videos_this_month }} video(s) this month</div></div>
      </div>

      <div class="grid grid-2 mb-3">
        <div class="card">
          <div class="card-title mb-2">Provider Breakdown (Current Month)</div>
          <div class="empty-state" *ngIf="s.provider_breakdown.length === 0"><strong>₹0.00 spent</strong>All local FFmpeg, RSS, and free-tier operations are tracked here.</div>
          <table *ngIf="s.provider_breakdown.length > 0">
            <thead><tr><th>Provider</th><th>Calls</th><th>Tokens (In/Out)</th><th>Units</th><th>Cost (INR)</th></tr></thead>
            <tbody>
              <tr *ngFor="let p of s.provider_breakdown">
                <td class="mono"><strong>{{ p.provider }}</strong></td>
                <td class="mono">{{ p.calls }}</td>
                <td class="mono">{{ p.tokens_in }} / {{ p.tokens_out }}</td>
                <td class="mono">{{ p.units }}</td>
                <td class="mono">₹{{ p.cost_inr.toFixed(4) }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="card">
          <div class="card-title mb-2">Update Budget Cap</div>
          <div class="grid grid-2">
            <div class="field"><label>Scope</label><select [(ngModel)]="editLim.scope"><option value="global">global</option><option value="openai">openai</option><option value="azure">azure</option><option value="elevenlabs">elevenlabs</option></select></div>
            <div class="field"><label>Monthly Limit (₹)</label><input type="number" [(ngModel)]="editLim.monthly_limit_inr" /></div>
            <div class="field"><label>Daily Limit (₹)</label><input type="number" [(ngModel)]="editLim.daily_limit_inr" /></div>
            <div class="field"><label>Alert Threshold (%)</label><input type="number" [(ngModel)]="editLim.alert_threshold_pct" /></div>
          </div>
          <div class="btn-row mt-2">
            <label style="display:flex; align-items:center; gap:6px; font-size:12.5px"><input type="checkbox" style="width:auto" [(ngModel)]="editLim.hard_stop" /> Hard stop automated paid calls</label>
            <button class="btn btn-primary btn-sm" (click)="saveLimit()">Save Limit</button>
          </div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-title mb-2">Recent API &amp; Engine Usage Log</div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Time</th><th>Provider</th><th>Service</th><th>Operation</th><th>Model</th><th>Cost (INR)</th></tr></thead>
          <tbody>
            <tr *ngFor="let u of usage()">
              <td class="text-faint">{{ u.created_at | date:'short' }}</td>
              <td class="mono">{{ u.provider }}</td>
              <td><span class="badge badge-info">{{ u.service_type }}</span></td>
              <td>{{ u.operation }}</td>
              <td class="mono text-faint">{{ u.model }}</td>
              <td class="mono">₹{{ u.cost_inr.toFixed(4) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  `
})
export class BudgetComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);

  summary = signal<any | null>(null);
  usage = signal<any[]>([]);
  editLim = { scope: 'global', monthly_limit_inr: 1000, daily_limit_inr: 50, alert_threshold_pct: 80, hard_stop: true };

  ngOnInit() {
    this.load();
  }

  load() {
    this.http.get<any>('/api/budget/summary').subscribe((s) => {
      this.summary.set(s);
      this.editLim.monthly_limit_inr = s.monthly_limit_inr;
      this.editLim.daily_limit_inr = s.daily_limit_inr;
    });
    this.http.get<any[]>('/api/budget/usage?limit=50').subscribe((u) => this.usage.set(u));
  }

  saveLimit() {
    this.http.put<any>('/api/budget/limits', this.editLim).subscribe({
      next: () => {
        this.toast.show('Budget limit updated', 'success');
        this.load();
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Update failed', 'error')
    });
  }
}
