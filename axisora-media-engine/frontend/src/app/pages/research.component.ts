import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-research',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Research Studio</h1>
        <p class="page-desc">Autonomous discovery from permitted public APIs &amp; RSS feeds with cross-source fact verification and duplicate checks.</p>
      </div>
      <div class="btn-row">
        <button class="btn" (click)="showAdd.set(!showAdd())">+ Manual Topic</button>
        <button class="btn btn-primary" (click)="runResearch()" [disabled]="running()">
          {{ running() ? 'Fetching live feeds...' : '⟳ Run Live Research' }}
        </button>
      </div>
    </div>

    <div class="card mb-3" *ngIf="showAdd()">
      <div class="card-header"><div class="card-title">Add Original Topic Idea</div></div>
      <div class="grid grid-2">
        <div class="field"><label>Topic Title</label><input [(ngModel)]="newTopic.title" placeholder="e.g., Java NullPointerException vs Junior Dev on Friday 6 PM" /></div>
        <div class="field">
          <label>Category</label>
          <select [(ngModel)]="newTopic.category_id">
            <option *ngFor="let c of categories()" [ngValue]="c.id">{{ c.name }}</option>
          </select>
        </div>
        <div class="field"><label>Summary / Angle</label><textarea [(ngModel)]="newTopic.summary" placeholder="Core takeaway or comedic conflict"></textarea></div>
        <div class="field"><label>Reference URL (optional)</label><input [(ngModel)]="newTopic.source_url" placeholder="https://..." /></div>
      </div>
      <div class="btn-row mt-2">
        <button class="btn btn-primary btn-sm" (click)="saveTopic()">Save &amp; Approve Topic</button>
        <button class="btn btn-sm" (click)="showAdd.set(false)">Cancel</button>
      </div>
    </div>

    <div class="tabs">
      <button class="tab" [class.active]="tab() === 'topics'" (click)="tab.set('topics')">Discovered Topics ({{ topics().length }})</button>
      <button class="tab" [class.active]="tab() === 'sources'" (click)="tab.set('sources')">Permitted Sources ({{ sources().length }})</button>
    </div>

    <div *ngIf="tab() === 'topics'">
      <div class="card mb-2">
        <div class="filter-bar">
          <input [(ngModel)]="search" (keyup.enter)="loadTopics()" placeholder="Search topics..." style="max-width: 240px" />
          <select [(ngModel)]="filterSeriesId" (change)="loadTopics()" style="max-width: 230px">
            <option value="">All Tracks / Series</option>
            <option *ngFor="let s of seriesList()" [value]="s.id">{{ s.name }} ({{ s.topics_count || 0 }})</option>
          </select>
          <select [(ngModel)]="filterStatus" (change)="loadTopics()" style="max-width: 170px">
            <option value="">All Statuses</option>
            <option value="discovered">Discovered</option>
            <option value="approved">Approved</option>
            <option value="scripted">Scripted</option>
            <option value="duplicate">Duplicate</option>
            <option value="rejected">Rejected</option>
          </select>
          <button class="btn btn-sm" (click)="loadTopics()">Filter</button>
        </div>
      </div>

      <div class="topic-grid">
        <div class="card topic-card" *ngFor="let t of topics()">
          <div class="t-top">
            <span class="score-badge mono">{{ t.score_total.toFixed(0) }}</span>
            <div class="t-badges">
              <span class="badge" [class.badge-success]="t.verification_status === 'verified'" [class.badge-info]="t.verification_status === 'partial' || t.verification_status === 'evergreen'" [class.badge-warn]="t.verification_status === 'unverified'">
                {{ t.verification_status }}
              </span>
              <span class="badge" [class.badge-brand]="t.status === 'approved'" [class.badge-danger]="t.status === 'duplicate'" [class.badge-violet]="t.status === 'scripted'">
                {{ t.status }}
              </span>
            </div>
          </div>

          <h3 class="t-title">{{ t.title }}</h3>
          <p class="t-summary">{{ t.summary }}</p>

          <div class="t-scores">
            <div class="mini-bar"><span>Relevance</span><div class="bar-track"><div class="bar-fill" [style.width.%]="t.score_relevance"></div></div></div>
            <div class="mini-bar"><span>Education</span><div class="bar-track"><div class="bar-fill" [style.width.%]="t.score_educational"></div></div></div>
            <div class="mini-bar"><span>Comedy/Fun</span><div class="bar-track"><div class="bar-fill" [style.width.%]="t.score_entertainment"></div></div></div>
            <div class="mini-bar"><span>Timeliness</span><div class="bar-track"><div class="bar-fill" [style.width.%]="t.score_timeliness"></div></div></div>
          </div>

          <div class="t-meta text-faint">
            <span>{{ t.source_name }}</span>
            <a *ngIf="t.source_url" [href]="t.source_url" target="_blank" rel="noopener">Source ↗</a>
            <span *ngIf="t.duplicate_similarity > 0.35" style="color: var(--amber)">Dup sim: {{ (t.duplicate_similarity * 100).toFixed(0) }}%</span>
          </div>

          <div class="btn-row mt-2">
            <button class="btn btn-primary btn-sm" (click)="generateScript(t)">✎ Generate Script</button>
            <button class="btn btn-success btn-sm" *ngIf="t.status !== 'approved'" (click)="setStatus(t.id, 'approved')">Approve</button>
            <button class="btn btn-danger btn-sm" *ngIf="t.status !== 'rejected'" (click)="setStatus(t.id, 'rejected')">Reject</button>
          </div>
        </div>
      </div>
      <div class="card empty-state" *ngIf="topics().length === 0">
        <strong>No topics discovered yet</strong>
        Click "Run Live Research" to fetch real articles from Hacker News, Dev.to, GitHub, Spring, InfoQ, Python &amp; AWS blogs.
      </div>
    </div>

    <div class="card" *ngIf="tab() === 'sources'">
      <div class="table-wrap">
        <table>
          <thead><tr><th>Source</th><th>Type</th><th>Credibility</th><th>Last Fetch</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>
            <tr *ngFor="let s of sources()">
              <td>
                <strong>{{ s.name }}</strong>
                <div class="text-faint mono" style="font-size: 11px">{{ s.url }}</div>
                <div style="color: var(--red); font-size: 11px" *ngIf="s.last_error">{{ s.last_error }}</div>
              </td>
              <td><span class="badge badge-info mono">{{ s.source_type }}</span></td>
              <td class="mono">{{ (s.credibility_score * 100).toFixed(0) }}%</td>
              <td class="text-faint">{{ s.last_fetched_at ? (s.last_fetched_at | date:'short') : 'Never' }}</td>
              <td><span class="badge" [class.badge-success]="s.is_active" [class.badge-warn]="!s.is_active">{{ s.is_active ? 'Active' : 'Paused' }}</span></td>
              <td><button class="btn btn-sm" (click)="toggleSource(s)">{{ s.is_active ? 'Pause' : 'Enable' }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  `,
  styles: [`
    .filter-bar { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
    .topic-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 16px; }
    .topic-card { display: flex; flex-direction: column; gap: 10px; }
    .t-top { display: flex; justify-content: space-between; align-items: center; }
    .score-badge { width: 42px; height: 42px; border-radius: 12px; display: grid; place-items: center; font-weight: 700; font-size: 15px; background: var(--brand-soft); color: var(--brand); border: 1px solid rgba(255,107,43,0.35); }
    .t-badges { display: flex; gap: 6px; }
    .t-title { font-size: 15.5px; line-height: 1.35; }
    .t-summary { font-size: 12.5px; color: var(--text-muted); margin: 0; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
    .t-scores { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
    .mini-bar { font-size: 11px; color: var(--text-faint); display: flex; flex-direction: column; gap: 3px; }
    .t-meta { display: flex; gap: 12px; font-size: 11.5px; flex-wrap: wrap; }
  `]
})
export class ResearchComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);
  private router = inject(Router);

  tab = signal<'topics' | 'sources'>('topics');
  topics = signal<any[]>([]);
  sources = signal<any[]>([]);
  categories = signal<any[]>([]);
  seriesList = signal<any[]>([]);
  running = signal(false);
  showAdd = signal(false);
  search = '';
  filterStatus = '';
  filterSeriesId = '';
  newTopic: any = { title: '', summary: '', source_url: '', category_id: null };

  ngOnInit() {
    this.loadTopics();
    this.loadSources();
    this.http.get<any[]>('/api/categories').subscribe((c) => {
      this.categories.set(c);
      if (c.length) this.newTopic.category_id = c[0].id;
    });
    this.http.get<any[]>('/api/categories/series').subscribe((s) => this.seriesList.set(s));
  }

  loadTopics() {
    const params: any = { limit: 200 };
    if (this.search) params.search = this.search;
    if (this.filterStatus) params.status = this.filterStatus;
    if (this.filterSeriesId) params.series_id = this.filterSeriesId;
    this.http.get<any[]>('/api/research/topics', { params }).subscribe((r) => this.topics.set(r));
  }

  loadSources() {
    this.http.get<any[]>('/api/research/sources').subscribe((r) => this.sources.set(r));
  }

  runResearch() {
    this.running.set(true);
    this.http.post<any>('/api/research/run?max_per_source=6', {}).subscribe({
      next: (res) => {
        this.running.set(false);
        this.toast.show(`Created ${res.topics_created} new topics (${res.duplicate_flagged} dup flagged, ${res.source_errors?.length || 0} feed errors).`, 'success');
        this.loadTopics();
        this.loadSources();
      },
      error: () => {
        this.running.set(false);
        this.toast.show('Research run failed', 'error');
      }
    });
  }

  saveTopic() {
    if (!this.newTopic.title.trim()) return;
    this.http.post<any>('/api/research/topics', this.newTopic).subscribe({
      next: () => {
        this.toast.show('Manual topic created & approved', 'success');
        this.newTopic = { title: '', summary: '', source_url: '', category_id: this.categories()[0]?.id || null };
        this.showAdd.set(false);
        this.loadTopics();
      },
      error: () => this.toast.show('Failed to save topic', 'error')
    });
  }

  setStatus(id: number, status: string) {
    this.http.patch<any>(`/api/research/topics/${id}/status?status=${status}`, {}).subscribe(() => {
      this.toast.show(`Topic marked ${status}`, 'info');
      this.loadTopics();
    });
  }

  generateScript(topic: any) {
    this.toast.show('Generating original Axisora Forge script...', 'info');
    this.http.post<any>(`/api/research/topics/${topic.id}/generate-script`, {
      language: 'telugu-english',
      target_duration_sec: 55
    }).subscribe({
      next: (res) => {
        this.toast.show(`Script created (${res.scenes_count} scenes via ${res.ai_provider_used})`, 'success');
        this.router.navigate(['/content'], { queryParams: { scriptId: res.script_id } });
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Script generation failed', 'error')
    });
  }

  toggleSource(s: any) {
    this.http.patch<any>(`/api/research/sources/${s.id}?is_active=${!s.is_active}`, {}).subscribe(() => {
      this.loadSources();
    });
  }
}
