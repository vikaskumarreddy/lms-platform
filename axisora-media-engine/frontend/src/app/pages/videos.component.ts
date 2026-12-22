import { HttpClient } from '@angular/common/http';
import { Component, OnDestroy, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-videos',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Video Studio &amp; Approval Gate</h1>
        <p class="page-desc">Animated MP4 preview, live render progress, weighted Technical + Creative QA (80/100 threshold), and strict Approval-First publishing lock.</p>
      </div>
      <div class="btn-row">
        <button class="btn btn-sm" (click)="loadVideos()">⟳ Refresh</button>
      </div>
    </div>

    <div class="studio-split">
      <aside class="card vid-list">
        <div class="card-title mb-2">Rendered Videos ({{ videos().length }})</div>
        <div class="empty-state" *ngIf="videos().length === 0">
          <strong>No videos yet</strong>
          Open Content &amp; Storyboard Studio and click "Render Video".
        </div>
        <button *ngFor="let v of videos()" class="vid-item" [class.active]="selected()?.id === v.id" (click)="selectVideo(v.id)">
          <img *ngIf="v.thumbnail_url" [src]="v.thumbnail_url" class="vi-thumb" alt="thumb" />
          <div class="vi-thumb ph" *ngIf="!v.thumbnail_url">▶</div>
          <div style="flex:1; min-width:0">
            <div class="vi-title truncate">{{ v.title }}</div>
            <div class="vi-meta">
              <span class="badge" [class.badge-success]="v.approval_status === 'Approved'" [class.badge-warn]="v.approval_status === 'Pending Review' || v.approval_status === 'Invalidated'" [class.badge-danger]="v.approval_status === 'Rejected' || v.status === 'Failed'">
                {{ v.status === 'Generating' ? 'Rendering' : v.approval_status }}
              </span>
              <span class="mono">{{ v.qa_score }}/100</span>
            </div>
          </div>
        </button>
      </aside>

      <section *ngIf="selected() as v; else emptyDetail">
        <div class="card mb-3">
          <div class="card-header">
            <div>
              <h2 style="font-size: 20px">{{ v.title }}</h2>
              <div class="btn-row mt-1">
                <span class="badge badge-info mono">v{{ v.version_number }} · {{ v.width }}×{{ v.height }}</span>
                <span class="badge">{{ v.duration_sec }}s</span>
                <span class="badge mono" [class.badge-success]="v.qa_passed" [class.badge-danger]="!v.qa_passed && v.status !== 'Generating'">
                  QA {{ v.qa_score }}/100 (Tech {{ v.technical_qa_score }} · Creative {{ v.creative_qa_score }})
                </span>
                <span class="badge" [class.badge-success]="v.approval_status === 'Approved'" [class.badge-warn]="v.approval_status !== 'Approved' && v.approval_status !== 'Rejected'" [class.badge-danger]="v.approval_status === 'Rejected'">
                  {{ v.approval_status }}
                </span>
                <span class="badge badge-brand mono">Cost: ₹{{ v.render_cost_inr.toFixed(2) }}</span>
              </div>
            </div>
            <div class="btn-row">
              <button class="btn btn-sm" (click)="rerunQA(v.id)">Re-run QA</button>
              <button class="btn btn-primary btn-sm" [disabled]="v.approval_status !== 'Approved'" [title]="v.approval_status !== 'Approved' ? 'Approval-First: Explicitly approve this version before publishing.' : 'Queue for YouTube'" (click)="schedule(v.id, 'youtube')">↗ Queue YouTube</button>
              <button class="btn btn-cyan btn-sm" [disabled]="v.approval_status !== 'Approved'" [title]="v.approval_status !== 'Approved' ? 'Approval-First: Explicitly approve this version before publishing.' : 'Queue for Instagram'" (click)="schedule(v.id, 'instagram')">↗ Queue Instagram</button>
            </div>
          </div>

          <div class="mb-2" *ngIf="v.status === 'Generating'">
            <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:4px">
              <span>{{ v.render_stage || 'Rendering animated scenes...' }}</span>
              <span class="mono">{{ v.render_progress_pct?.toFixed(0) || 0 }}%</span>
            </div>
            <div class="bar-track"><div class="bar-fill" [style.width.%]="v.render_progress_pct || 5"></div></div>
          </div>

          <div class="alert-box warn" *ngIf="v.approval_status === 'Invalidated'">
            <strong>Approval Invalidated:</strong> The video or its metadata changed after prior approval. Review and explicitly re-approve before publishing.
          </div>
          <div class="alert-box warn" *ngIf="v.script_provider === 'template_offline'">
            <strong>Generic Offline Script Detected:</strong> The live AI provider hit a temporary rate limit when generating this script. Type your notes below and click <strong>"Re-Script &amp; Re-Render"</strong> to regenerate with real AI content!
          </div>
          <div class="alert-box danger" *ngIf="v.error_message">{{ v.error_message }}</div>

          <div class="preview-grid">
            <div class="player-box">
              <video *ngIf="v.video_url" [src]="v.video_url + '?v=' + v.version_number" controls playsinline preload="metadata" [poster]="v.thumbnail_url || ''"></video>
              <div class="empty-state" *ngIf="!v.video_url">
                <strong>{{ v.status === 'Generating' ? 'Rendering animated characters & lip-sync...' : 'No video file available' }}</strong>
                Auto-refreshing every 4s while rendering.
              </div>
            </div>
            <div class="assets-col">
              <div class="approval-panel">
                <div class="card-title mb-1">Approval-First Review</div>
                <div class="text-faint mb-2" style="font-size:12px">Publishing stays locked until an explicit approval matches this exact version hash.</div>
                <textarea [(ngModel)]="reviewNotes" placeholder="Tell the AI what to improve (e.g., Show real plain Java vs @SpringBootApplication code, explain embedded Tomcat & auto-config clearly in Telugu-English)..."></textarea>
                <div class="btn-row mt-2" style="flex-wrap:wrap">
                  <button class="btn btn-success btn-sm" [disabled]="!v.qa_passed" (click)="decide(v.id, 'approve')">✓ Approve v{{ v.version_number }}</button>
                  <button class="btn btn-primary btn-sm" [disabled]="rescripting()" (click)="rescriptAndRerender(v.id)">
                    {{ rescripting() ? 'Re-scripting...' : '↻ Re-Script & Re-Render' }}
                  </button>
                  <button class="btn btn-sm" (click)="decide(v.id, 'request-changes')">Note Only</button>
                  <button class="btn btn-danger btn-sm" (click)="decide(v.id, 'reject')">✕ Reject</button>
                </div>
                <div class="text-faint mono mt-2" style="font-size:10.5px" *ngIf="v.script_provider">
                  Script AI: <strong [style.color]="v.script_provider === 'template_offline' ? 'var(--red)' : 'var(--green)'">{{ v.script_provider }}</strong>
                </div>
                <div class="text-faint mono mt-2" style="font-size:10.5px" *ngIf="v.video_version_hash">
                  Hash: {{ v.video_version_hash.slice(0, 14) }}… · Meta: {{ (v.metadata_hash || '').slice(0, 10) }}…
                </div>
              </div>

              <div class="btn-row mt-2">
                <a *ngIf="v.video_url" [href]="v.video_url" target="_blank" class="btn btn-sm">⬇ MP4</a>
                <a *ngIf="v.subtitle_url" [href]="v.subtitle_url" target="_blank" class="btn btn-sm">⬇ SRT</a>
                <a *ngIf="v.audio_url" [href]="v.audio_url" target="_blank" class="btn btn-sm">⬇ Audio</a>
              </div>

              <div class="meta-pack mt-2" *ngIf="v.metadata_pack?.youtube_title">
                <div class="text-faint" style="font-size: 11px; text-transform: uppercase">Generated SEO Metadata</div>
                <div style="font-weight: 600; margin-top: 4px">{{ v.metadata_pack.youtube_title }}</div>
                <div class="text-muted mt-1" style="font-size: 12px">{{ (v.metadata_pack.hashtags || []).join(' ') }}</div>
              </div>
            </div>
          </div>
        </div>

        <div class="card mb-3">
          <div class="card-header">
            <div>
              <div class="card-title">Cover Studio — Reel Cover (1080×1920) &amp; YouTube Thumbnail (1280×720)</div>
              <div class="card-subtitle">Separate promotional deliverables with 3 ranked concepts per platform</div>
            </div>
            <button class="btn btn-primary btn-sm" (click)="generateCovers(v.id)">⟳ Generate Cover Concepts</button>
          </div>
          <div class="empty-state" *ngIf="!v.covers?.length">
            <strong>No covers generated yet</strong>
            Click "Generate Cover Concepts" to create 3 Instagram Reel Covers &amp; 3 YouTube Thumbnails.
          </div>
          <div *ngIf="v.covers?.length">
            <div class="cover-section-title">Instagram Reel Covers (9:16 — 1080×1920)</div>
            <div class="cover-grid">
              <div class="cover-card" *ngFor="let c of coversBy(v, 'reel_cover_9x16')" [class.selected]="c.is_selected">
                <img [src]="c.image_url" [alt]="c.concept_name" class="cover-img-reel" />
                <div class="cover-meta">
                  <div class="btn-row" style="justify-content:space-between">
                    <strong>{{ c.concept_name }}</strong>
                    <span class="badge badge-success mono">{{ c.score_total }}</span>
                  </div>
                  <input [(ngModel)]="c.headline" class="mt-1" />
                  <div class="btn-row mt-1">
                    <button class="btn btn-sm" [class.btn-primary]="c.is_selected" (click)="selectCover(c.id)">{{ c.is_selected ? 'Selected' : 'Select' }}</button>
                    <button class="btn btn-sm" (click)="saveCover(c)">Save &amp; Regen</button>
                    <a [href]="c.image_url" target="_blank" class="btn btn-sm">⬇</a>
                  </div>
                </div>
              </div>
            </div>
            <div class="cover-section-title mt-3">YouTube Thumbnails (16:9 — 1280×720)</div>
            <div class="cover-grid">
              <div class="cover-card" *ngFor="let c of coversBy(v, 'youtube_thumb_16x9')" [class.selected]="c.is_selected">
                <img [src]="c.image_url" [alt]="c.concept_name" class="cover-img-yt" />
                <div class="cover-meta">
                  <div class="btn-row" style="justify-content:space-between">
                    <strong>{{ c.concept_name }}</strong>
                    <span class="badge badge-success mono">{{ c.score_total }}</span>
                  </div>
                  <input [(ngModel)]="c.headline" class="mt-1" />
                  <div class="btn-row mt-1">
                    <button class="btn btn-sm" [class.btn-primary]="c.is_selected" (click)="selectCover(c.id)">{{ c.is_selected ? 'Selected' : 'Select' }}</button>
                    <button class="btn btn-sm" (click)="saveCover(c)">Save &amp; Regen</button>
                    <a [href]="c.image_url" target="_blank" class="btn btn-sm">⬇</a>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="card mb-3" *ngIf="v.quality_reports?.length">
          <div class="card-header">
            <div>
              <div class="card-title">Automated Technical + Creative QA Report</div>
              <div class="card-subtitle">Story (20) · Animation (20) · Audio (15) · Variety (15) · Subtitles (10) · Technical (10) · Branding (10)</div>
            </div>
            <span class="badge mono" [class.badge-success]="v.quality_reports[0].passed" [class.badge-danger]="!v.quality_reports[0].passed">
              {{ v.quality_reports[0].overall_score }} / 100 (Threshold 80)
            </span>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Category</th><th>Check</th><th>Status</th><th>Weight</th><th>Detail</th></tr></thead>
              <tbody>
                <tr *ngFor="let ch of v.quality_reports[0].checks">
                  <td><span class="badge badge-info">{{ ch.category || 'technical' }}</span></td>
                  <td class="mono">{{ ch.name }}</td>
                  <td><span class="badge" [class.badge-success]="ch.passed" [class.badge-danger]="!ch.passed">{{ ch.passed ? 'PASS' : 'FAIL' }}</span></td>
                  <td class="mono">{{ ch.weight }}</td>
                  <td class="text-muted">{{ ch.detail }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="card" *ngIf="v.approvals?.length">
          <div class="card-title mb-2">Approval Audit History</div>
          <div class="appr-row" *ngFor="let a of v.approvals">
            <span class="badge" [class.badge-success]="a.decision === 'approved'" [class.badge-danger]="a.decision === 'rejected'" [class.badge-warn]="a.decision === 'invalidated' || a.decision === 'changes_requested'">
              {{ a.decision }} (v{{ a.version_number }})
            </span>
            <span style="flex:1; font-size:12.5px">{{ a.notes || '—' }}</span>
            <span class="text-faint mono" style="font-size:11px">{{ a.decided_by }} · {{ a.decided_at | date:'short' }}</span>
          </div>
        </div>
      </section>

      <ng-template #emptyDetail>
        <div class="card empty-state"><strong>Select a video to review</strong>Preview animation, inspect QA scoring, and record explicit approval before publishing.</div>
      </ng-template>
    </div>
  `,
  styles: [`
    .studio-split { display: grid; grid-template-columns: 310px minmax(0, 1fr); gap: 16px; align-items: start; }
    .vid-list { display: flex; flex-direction: column; gap: 8px; }
    .vid-item { display: flex; gap: 10px; align-items: center; text-align: left; width: 100%; padding: 8px; border-radius: 10px; border: 1px solid var(--border); background: transparent; color: var(--text); cursor: pointer; font-family: inherit; }
    .vid-item.active { background: var(--brand-soft); border-color: rgba(255,107,43,0.45); }
    .vi-thumb { width: 42px; height: 58px; border-radius: 7px; object-fit: cover; flex-shrink: 0; }
    .vi-thumb.ph { display: grid; place-items: center; background: var(--surface-soft); }
    .vi-title { font-size: 13px; font-weight: 600; }
    .vi-meta { display: flex; gap: 8px; align-items: center; margin-top: 4px; font-size: 11px; color: var(--text-faint); }
    .preview-grid { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 0.9fr); gap: 18px; align-items: start; }
    .player-box { background: #000; border-radius: 14px; overflow: hidden; border: 1px solid var(--border); display: grid; place-items: center; min-height: 360px; }
    .player-box video { width: 100%; max-height: 560px; display: block; }
    .approval-panel { padding: 14px; border-radius: 12px; background: var(--surface-soft); border: 1px solid var(--border-strong); }
    .meta-pack { padding: 12px; border-radius: 10px; background: var(--surface-soft); border: 1px solid var(--border); }
    .appr-row { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px solid var(--border); flex-wrap: wrap; }
    .appr-row:last-child { border-bottom: none; }
    .cover-section-title { font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: var(--brand); margin-bottom: 10px; }
    .cover-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
    .cover-card { border: 2px solid var(--border); border-radius: 12px; overflow: hidden; background: var(--surface-soft); display: flex; flex-direction: column; }
    .cover-card.selected { border-color: var(--brand); }
    .cover-img-reel { width: 100%; aspect-ratio: 9 / 16; object-fit: cover; max-height: 300px; background: #000; }
    .cover-img-yt { width: 100%; aspect-ratio: 16 / 9; object-fit: cover; background: #000; }
    .cover-meta { padding: 10px; }
    @media (max-width: 980px) { .studio-split, .preview-grid, .cover-grid { grid-template-columns: 1fr; } }
  `]
})
export class VideosComponent implements OnInit, OnDestroy {
  private http = inject(HttpClient);
  private toast = inject(ToastService);

  videos = signal<any[]>([]);
  selected = signal<any | null>(null);
  rescripting = signal(false);
  reviewNotes = '';
  private timer: any;

  ngOnInit() {
    this.loadVideos();
    this.timer = setInterval(() => {
      if (this.videos().some((v) => v.status === 'Generating')) {
        this.loadVideos();
      }
    }, 4000);
  }

  ngOnDestroy() {
    if (this.timer) clearInterval(this.timer);
  }

  loadVideos() {
    this.http.get<any[]>('/api/videos').subscribe((rows) => {
      this.videos.set(rows);
      const cur = this.selected();
      if (cur) this.selectVideo(cur.id);
      else if (rows.length) this.selectVideo(rows[0].id);
    });
  }

  selectVideo(id: number) {
    this.http.get<any>(`/api/videos/${id}`).subscribe((res) => this.selected.set(res));
  }

  rerunQA(id: number) {
    this.http.post<any>(`/api/videos/${id}/qa`, {}).subscribe((res) => {
      this.toast.show(`QA: ${res.overall_score}/100 (Tech ${res.technical_qa_score} · Creative ${res.creative_qa_score})`, res.passed ? 'success' : 'warning');
      this.loadVideos();
    });
  }

  rescriptAndRerender(id: number) {
    this.rescripting.set(true);
    this.toast.show('Rewriting script with AI using your feedback & queuing re-render...', 'info');
    this.http.post<any>(`/api/videos/${id}/rescript-and-rerender`, { notes: this.reviewNotes }).subscribe({
      next: (res) => {
        this.rescripting.set(false);
        this.reviewNotes = '';
        this.toast.show(`Fresh AI script #${res.new_script_id} (${res.ai_provider_used}) queued for render v${res.version_number}!`, 'success');
        this.loadVideos();
      },
      error: (err) => {
        this.rescripting.set(false);
        this.toast.show(err?.error?.detail || 'Re-script failed', 'error');
      }
    });
  }

  decide(id: number, action: 'approve' | 'reject' | 'request-changes') {
    this.http.post<any>(`/api/videos/${id}/${action}`, { notes: this.reviewNotes }).subscribe({
      next: (res) => {
        this.reviewNotes = '';
        this.selected.set(res);
        this.toast.show(`Recorded decision: ${res.approval_status}`, action === 'approve' ? 'success' : 'info');
        this.loadVideos();
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Decision failed', 'error')
    });
  }

  schedule(videoId: number, platform: 'youtube' | 'instagram') {
    this.http.post<any>('/api/publishing/jobs', { video_id: videoId, platform, privacy_status: 'private' }).subscribe({
      next: (res) => {
        const msg = res.created ? `Queued for ${platform} (${res.job.status})` : `Already queued (idempotency prevented duplicate upload)`;
        this.toast.show(msg, res.created ? 'success' : 'info');
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Publishing blocked by Approval-First gate', 'error')
    });
  }

  coversBy(v: any, fmt: string): any[] {
    return (v.covers || []).filter((c: any) => c.platform_format === fmt);
  }

  generateCovers(videoId: number) {
    this.toast.show('Generating 3 Reel Covers & 3 YouTube Thumbnails...', 'info');
    this.http.post<any>(`/api/videos/${videoId}/covers/generate`, {}).subscribe(() => {
      this.toast.show('Cover suite generated!', 'success');
      this.selectVideo(videoId);
    });
  }

  selectCover(coverId: number) {
    this.http.post<any>(`/api/videos/covers/${coverId}/select`, {}).subscribe(() => {
      const cur = this.selected();
      if (cur) this.selectVideo(cur.id);
    });
  }

  saveCover(c: any) {
    this.http.patch<any>(`/api/videos/covers/${c.id}`, { headline: c.headline, subline: c.subline }).subscribe(() => {
      this.toast.show('Cover regenerated with new headline!', 'success');
      const cur = this.selected();
      if (cur) this.selectVideo(cur.id);
    });
  }
}
