import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-tracks',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">5-Track Daily Content Calendar</h1>
        <p class="page-desc">Configure daily IST slots, visual mode (No Persons Diagram / Code Focus / Animated Cast), language, and edit your D01–D14 episode roadmap.</p>
      </div>
      <div class="btn-row">
        <button class="btn btn-cyan" (click)="runBatchRender()" [disabled]="batching()">
          {{ batching() ? 'Queuing 5 Videos...' : '⚡ Render 1 Batch (All 5 Tracks)' }}
        </button>
        <button class="btn" (click)="showAdd.set(!showAdd())">+ Add Episode</button>
        <button class="btn btn-primary" (click)="saveSchedule()" [disabled]="savingSched()">
          {{ savingSched() ? 'Saving...' : '💾 Save Daily Schedule' }}
        </button>
      </div>
    </div>

    <div class="tracks-grid mb-3">
      <div
        class="card track-card"
        *ngFor="let t of tracks()"
        [class.selected]="selectedSlug() === t.slug"
        [style.border-top]="'4px solid ' + trackColor(t.slug)"
        (click)="selectTrack(t)"
      >
        <div class="tc-top">
          <span class="badge mono" [style.background]="trackColor(t.slug) + '22'" [style.color]="trackColor(t.slug)">
            {{ t.time_ist }} IST
          </span>
          <label class="toggle" (click)="$event.stopPropagation()">
            <input type="checkbox" [(ngModel)]="t.enabled" />
            <span>{{ t.enabled ? 'Active' : 'Paused' }}</span>
          </label>
        </div>
        <h3 class="tc-title">{{ t.name }}</h3>
        <div class="tc-mode-badge">
          <span class="badge" [class.badge-info]="t.visual_mode === 'diagram_only'" [class.badge-violet]="t.visual_mode === 'code_focus'" [class.badge-brand]="t.visual_mode === 'sitcom_cast'">
            {{ modeLabel(t.visual_mode) }}
          </span>
          <span class="text-faint mono" style="font-size:11px">{{ t.topics_count }} episodes</span>
        </div>

        <div class="tc-controls" (click)="$event.stopPropagation()">
          <div class="field">
            <label>Visual Mode</label>
            <select [(ngModel)]="t.visual_mode" (change)="updateSeriesConfig(t)">
              <option value="diagram_only">Diagram Only (No Persons)</option>
              <option value="code_focus">Code Focus (No Persons)</option>
              <option value="sitcom_cast">Animated Cast (Colleagues)</option>
            </select>
          </div>
          <div class="grid grid-2">
            <div class="field">
              <label>Time (IST)</label>
              <input type="time" [(ngModel)]="t.time_ist" />
            </div>
            <div class="field">
              <label>Language</label>
              <select [(ngModel)]="t.language" (change)="updateSeriesConfig(t)">
                <option value="telugu-english">Telugu-Eng</option>
                <option value="english">English</option>
                <option value="telugu">Telugu</option>
              </select>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="card mb-3" *ngIf="showAdd()">
      <div class="card-header">
        <div class="card-title">Add New Episode to {{ activeTrack()?.name || 'Track' }}</div>
      </div>
      <div class="grid grid-3">
        <div class="field">
          <label>Episode Title</label>
          <input [(ngModel)]="newEp.title" placeholder="e.g., D15 — Docker Healthchecks Visually" />
        </div>
        <div class="field">
          <label>Track</label>
          <select [(ngModel)]="newEp.series_id">
            <option *ngFor="let t of tracks()" [ngValue]="t.series_id">{{ t.name }}</option>
          </select>
        </div>
        <div class="field">
          <label>Summary / Visual Flow</label>
          <input [(ngModel)]="newEp.summary" placeholder="Visual flow + key takeaway" />
        </div>
      </div>
      <div class="btn-row mt-2">
        <button class="btn btn-primary btn-sm" (click)="addEpisode()">Save Episode</button>
        <button class="btn btn-sm" (click)="showAdd.set(false)">Cancel</button>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">{{ activeTrack()?.name || 'Curriculum' }} — Episodes ({{ episodes().length }})</div>
          <div class="card-subtitle">
            Mode: <strong>{{ modeLabel(activeTrack()?.visual_mode || 'diagram_only') }}</strong> ·
            Click Edit to rename/customize any concept, or Generate Script to create a 6-scene storyboard in Content Studio.
          </div>
        </div>
        <div class="btn-row">
          <input [(ngModel)]="search" placeholder="Filter episodes..." style="width: 220px" />
        </div>
      </div>

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th style="width: 34%">Episode Title</th>
              <th style="width: 36%">Visual Flow &amp; Key Takeaway</th>
              <th style="width: 10%">Status</th>
              <th style="width: 20%">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let ep of filteredEpisodes()">
              <td>
                <ng-container *ngIf="editingId() !== ep.id; else editTitleTpl">
                  <strong>{{ ep.title }}</strong>
                </ng-container>
                <ng-template #editTitleTpl>
                  <input [(ngModel)]="editDraft.title" />
                </ng-template>
              </td>
              <td>
                <ng-container *ngIf="editingId() !== ep.id; else editSumTpl">
                  <span class="text-muted" style="font-size:12.5px">{{ ep.summary }}</span>
                </ng-container>
                <ng-template #editSumTpl>
                  <textarea [(ngModel)]="editDraft.summary" rows="2"></textarea>
                </ng-template>
              </td>
              <td>
                <span class="badge" [class.badge-success]="ep.status === 'approved'" [class.badge-violet]="ep.status === 'scripted'" [class.badge-danger]="ep.status === 'rejected'">
                  {{ ep.status }}
                </span>
              </td>
              <td>
                <div class="btn-row" *ngIf="editingId() !== ep.id; else editBtnsTpl">
                  <button class="btn btn-primary btn-sm" (click)="generateScript(ep)" [disabled]="generatingId() === ep.id">
                    {{ generatingId() === ep.id ? 'Writing...' : '✎ Script' }}
                  </button>
                  <button class="btn btn-sm" (click)="startEdit(ep)">Edit</button>
                </div>
                <ng-template #editBtnsTpl>
                  <div class="btn-row">
                    <button class="btn btn-success btn-sm" (click)="saveEdit(ep)">Save</button>
                    <button class="btn btn-sm" (click)="editingId.set(null)">Cancel</button>
                  </div>
                </ng-template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="empty-state" *ngIf="episodes().length === 0">
        <strong>No episodes found for this track yet</strong>
        Use "+ Add Episode" above to create one.
      </div>
    </div>
  `,
  styles: [`
    .tracks-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px; }
    .track-card { cursor: pointer; display: flex; flex-direction: column; gap: 10px; transition: transform 0.14s ease, border-color 0.14s ease; }
    .track-card:hover { transform: translateY(-2px); }
    .track-card.selected { box-shadow: 0 0 0 2px rgba(255,107,43,0.45); background: var(--surface-soft); }
    .tc-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .tc-title { font-size: 14.5px; font-weight: 700; margin: 0; line-height: 1.25; }
    .tc-mode-badge { display: flex; flex-direction: column; gap: 4px; align-items: flex-start; }
    .tc-controls { display: flex; flex-direction: column; gap: 8px; padding-top: 6px; border-top: 1px solid var(--border); }
    .toggle { display: inline-flex; align-items: center; gap: 5px; font-size: 11px; color: var(--text-muted); cursor: pointer; }
    @media (max-width: 1280px) { .tracks-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    @media (max-width: 720px) { .tracks-grid { grid-template-columns: 1fr; } }
  `]
})
export class TracksComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);
  private router = inject(Router);

  tracks = signal<any[]>([]);
  episodes = signal<any[]>([]);
  selectedSlug = signal<string>('');
  activeTrack = signal<any | null>(null);
  savingSched = signal(false);
  batching = signal(false);
  showAdd = signal(false);
  search = '';
  editingId = signal<number | null>(null);
  editDraft: any = { title: '', summary: '' };
  generatingId = signal<number | null>(null);
  newEp: any = { title: '', summary: '', series_id: null };

  private readonly trackOrder = ['docker-visual', 'java-basics', 'spring-boot-basics', 'mysql-basics', 'office-memes'];

  ngOnInit() {
    this.loadData();
  }

  loadData() {
    this.http.get<any[]>('/api/categories/series').subscribe((allSeries) => {
      this.http.get<any>('/api/settings').subscribe((sRes) => {
        const schedTracks: any[] = sRes?.settings?.daily_track_schedule?.tracks || [];
        const schedMap = new Map(schedTracks.map((x) => [x.series_slug, x]));
        const tracked = allSeries
          .filter((s) => this.trackOrder.includes(s.slug) || schedMap.has(s.slug))
          .sort((a, b) => {
            const ia = this.trackOrder.indexOf(a.slug);
            const ib = this.trackOrder.indexOf(b.slug);
            return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
          })
          .map((s) => {
            const sc = schedMap.get(s.slug) || {};
            return {
              series_id: s.id,
              category_id: s.category_id,
              slug: s.slug,
              name: s.name,
              time_ist: sc.time_ist || '09:00',
              visual_mode: s.visual_mode || sc.visual_mode || 'diagram_only',
              language: s.default_language || sc.language || 'telugu-english',
              duration_sec: s.default_duration_sec || sc.duration_sec || 55,
              enabled: sc.enabled !== undefined ? sc.enabled : s.is_active,
              topics_count: s.topics_count || 0,
            };
          });
        this.tracks.set(tracked);
        if (tracked.length) {
          const cur = tracked.find((x) => x.slug === this.selectedSlug()) || tracked[0];
          this.selectTrack(cur);
        }
      });
    });
  }

  selectTrack(t: any) {
    this.selectedSlug.set(t.slug);
    this.activeTrack.set(t);
    this.newEp.series_id = t.series_id;
    this.http.get<any[]>('/api/research/topics', { params: { series_id: t.series_id, limit: 200 } }).subscribe((rows) => {
      this.episodes.set(rows);
    });
  }

  filteredEpisodes() {
    const q = this.search.trim().toLowerCase();
    if (!q) return this.episodes();
    return this.episodes().filter((e) => (e.title || '').toLowerCase().includes(q) || (e.summary || '').toLowerCase().includes(q));
  }

  trackColor(slug: string): string {
    return ({
      'docker-visual': '#0EA5E9',
      'java-basics': '#F59E0B',
      'spring-boot-basics': '#10B981',
      'mysql-basics': '#8B5CF6',
      'office-memes': '#FF6B2B',
    } as any)[slug] || '#22D3EE';
  }

  modeLabel(mode: string): string {
    if (mode === 'diagram_only') return 'Diagram Only • No Persons';
    if (mode === 'code_focus') return 'Code Focus • No Persons';
    return 'Animated Cast • Dialogues';
  }

  updateSeriesConfig(t: any) {
    this.http.patch<any>(`/api/categories/series/${t.series_id}`, {
      visual_mode: t.visual_mode,
      default_language: t.language,
      is_active: t.enabled,
    }).subscribe({
      next: () => this.toast.show(`Updated ${t.name} → ${this.modeLabel(t.visual_mode)}`, 'success'),
      error: (err) => this.toast.show(err?.error?.detail || 'Update failed', 'error'),
    });
  }

  saveSchedule() {
    this.savingSched.set(true);
    const payload = {
      timezone: 'Asia/Kolkata',
      videos_per_day: this.tracks().filter((x) => x.enabled).length,
      tracks: this.tracks().map((t) => ({
        series_slug: t.slug,
        name: t.name,
        time_ist: t.time_ist,
        visual_mode: t.visual_mode,
        language: t.language,
        duration_sec: t.duration_sec,
        enabled: t.enabled,
      })),
    };
    this.http.put<any>('/api/settings/daily_track_schedule', payload).subscribe({
      next: () => {
        this.savingSched.set(false);
        this.toast.show('Daily 5-track schedule saved!', 'success');
      },
      error: (err) => {
        this.savingSched.set(false);
        this.toast.show(err?.error?.detail || 'Failed to save schedule', 'error');
      },
    });
  }

  startEdit(ep: any) {
    this.editingId.set(ep.id);
    this.editDraft = { title: ep.title, summary: ep.summary };
  }

  saveEdit(ep: any) {
    this.http.patch<any>(`/api/research/topics/${ep.id}`, this.editDraft).subscribe({
      next: () => {
        this.editingId.set(null);
        this.toast.show('Episode updated!', 'success');
        if (this.activeTrack()) this.selectTrack(this.activeTrack());
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Save failed', 'error'),
    });
  }

  addEpisode() {
    if (!this.newEp.title.trim()) return;
    const t = this.tracks().find((x) => x.series_id === this.newEp.series_id) || this.activeTrack();
    this.http.post<any>('/api/research/topics', {
      title: this.newEp.title,
      summary: this.newEp.summary || this.newEp.title,
      category_id: t?.category_id || null,
      series_id: t?.series_id || null,
      source_name: `Axisora Forge Curriculum (${t?.name || 'Custom'})`,
    }).subscribe({
      next: () => {
        this.toast.show('New episode added to track!', 'success');
        this.newEp = { title: '', summary: '', series_id: t?.series_id || null };
        this.showAdd.set(false);
        this.loadData();
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Add failed', 'error'),
    });
  }

  runBatchRender() {
    if (!confirm('Generate scripts and queue 1 video from EACH of the 5 active tracks (Docker, Java, Spring Boot, MySQL, Office Comedy)?')) return;
    this.batching.set(true);
    this.toast.show('Generating scripts & queuing 5-track batch render...', 'info');
    this.http.post<any>('/api/videos/batch-render-tracks?format_preset=reels_9x16&include_bgm=true', {}).subscribe({
      next: (res) => {
        this.batching.set(false);
        this.toast.show(`Queued ${res.queued_count} videos across all 5 tracks! Opening Video Studio...`, 'success');
        this.router.navigate(['/videos']);
      },
      error: (err) => {
        this.batching.set(false);
        this.toast.show(err?.error?.detail || 'Batch render failed', 'error');
      },
    });
  }

  generateScript(ep: any) {
    const t = this.activeTrack();
    this.generatingId.set(ep.id);
    this.toast.show(`Generating ${this.modeLabel(t?.visual_mode || 'diagram_only')} script...`, 'info');
    this.http.post<any>(`/api/research/topics/${ep.id}/generate-script`, {
      series_id: t?.series_id || ep.series_id,
      language: t?.language || 'telugu-english',
      target_duration_sec: t?.duration_sec || 55,
    }).subscribe({
      next: (res) => {
        this.generatingId.set(null);
        this.toast.show(`Generated ${res.scenes_count}-scene script via ${res.ai_provider_used}!`, 'success');
        this.router.navigate(['/content'], { queryParams: { scriptId: res.script_id } });
      },
      error: (err) => {
        this.generatingId.set(null);
        this.toast.show(err?.error?.detail || 'Script generation failed', 'error');
      },
    });
  }
}
