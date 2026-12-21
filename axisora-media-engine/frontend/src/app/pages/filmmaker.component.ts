import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-filmmaker',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Free AI Filmmaker Studio</h1>
        <p class="page-desc">₹0.00/video open-source filmmaking workflow: Multi-view Reference Sheets, Dense Chronological Prompts, Voice-Lock, Last-Frame Chaining &amp; Free Kaggle/Colab GPU Bundles.</p>
      </div>
      <span class="badge badge-success" style="font-size:12px;padding:7px 14px">Cost Policy: ₹0.00 / Video (Free Only)</span>
    </div>

    <div class="tabs">
      <button class="tab" [class.active]="tab() === 'planner'" (click)="tab.set('planner')">Shot Planner &amp; GPU Bundle</button>
      <button class="tab" [class.active]="tab() === 'sheets'" (click)="tab.set('sheets')">Reference Sheets ({{ sheets().length }})</button>
      <button class="tab" [class.active]="tab() === 'stack'" (click)="tab.set('stack')">Free Models &amp; Hardware</button>
    </div>

    <!-- TAB 1: SHOT PLANNER, PROMPTS, FREE GPU BUNDLE & CLIP IMPORTER -->
    <div *ngIf="tab() === 'planner'">
      <div class="card mb-3">
        <div class="card-header">
          <div class="card-title">Create or Select a Free AI Film Project</div>
        </div>
        <div class="grid grid-4" style="align-items:end">
          <div class="field">
            <label>Source Script</label>
            <select [(ngModel)]="newProj.script_id">
              <option *ngFor="let s of scripts()" [ngValue]="s.id">#{{ s.id }} — {{ s.title }}</option>
            </select>
          </div>
          <div class="field">
            <label>Anti-AI Look Preset</label>
            <select [(ngModel)]="newProj.look_preset">
              <option value="handheld_phone">Handheld Phone (Most Realistic)</option>
              <option value="cinematic_3d">Cinematic 3D Animated</option>
              <option value="cinematic_film">Cinematic 35mm Live-Action</option>
            </select>
          </div>
          <div class="field">
            <label>Free Target Model</label>
            <select [(ngModel)]="newProj.target_model">
              <option value="wan22_ti2v_5b_free">Wan 2.2 TI2V-5B (Kaggle T4 x2)</option>
              <option value="ltx_video_free">LTX-Video (Colab T4 Fast)</option>
              <option value="liveportrait_free">LivePortrait (Fastest Face Rig)</option>
              <option value="local_cpu_rig">Axisora Local 3D Rig (CPU)</option>
            </select>
          </div>
          <button class="btn btn-primary" (click)="createProject()" [disabled]="!newProj.script_id || busy()">
            + Build Shot Plan (₹0)
          </button>
        </div>

        <div class="proj-pills mt-3" *ngIf="projects().length > 0">
          <button
            *ngFor="let p of projects()"
            class="pill-btn"
            [class.active]="selected()?.id === p.id"
            (click)="selectProject(p.id)"
          >
            #{{ p.id }} {{ p.title }} <span class="mono text-faint">({{ p.imported_count }}/{{ p.shot_count }})</span>
          </button>
        </div>
      </div>

      <div *ngIf="selected() as p">
        <div class="card mb-3">
          <div class="card-header">
            <div>
              <div class="card-title">{{ p.title }}</div>
              <div class="text-muted" style="font-size:12.5px">
                Look: <strong>{{ p.look_preset }}</strong> · Model: <strong class="mono">{{ p.target_model }}</strong> · Aspect: <strong>{{ p.aspect_ratio }}</strong> · Imported: <strong>{{ p.imported_count }}/{{ p.shot_count }} clips</strong> · Est. Cost: <strong style="color:var(--green)">₹0.00</strong>
              </div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn btn-sm" (click)="recompileWithPreset('handheld_phone')">Phone Look</button>
              <button class="btn btn-sm" (click)="recompileWithPreset('cinematic_3d')">3D Look</button>
              <button class="btn btn-primary btn-sm" (click)="downloadBundle(p.id)">⬇ Download Free Kaggle/Colab Bundle (.zip)</button>
              <button class="btn btn-sm" style="border-color:var(--green);color:var(--green)" (click)="assemble(p.id)" [disabled]="busy()">
                {{ busy() ? 'Assembling...' : '🎬 Auto-Assemble Episode (FFmpeg)' }}
              </button>
            </div>
          </div>
          <div *ngIf="p.assembled_video_id" class="assembled-bar mt-2">
            Assembled into <strong>Video #{{ p.assembled_video_id }}</strong> (QA checked, Approval-First locked).
            <a routerLink="/videos" class="btn btn-sm" style="margin-left:auto">Open in Video Studio →</a>
          </div>
        </div>

        <div class="shot-card card mb-2" *ngFor="let sh of p.shots">
          <div class="shot-head">
            <div>
              <span class="badge badge-info mono">SHOT {{ sh.shot_order }}</span>
              <strong style="margin-left:8px">{{ sh.title }}</strong>
              <span class="text-faint mono" style="margin-left:8px;font-size:11.5px">{{ sh.duration_sec }}s · {{ sh.speaker_slug }}</span>
              <span *ngIf="sh.voice_ref_shot_order" class="badge badge-warn" style="margin-left:6px">&#64;shot{{ sh.voice_ref_shot_order }} Voice Lock</span>
              <span *ngIf="sh.chain_from_last_frame" class="badge badge-info" style="margin-left:6px">Last-Frame Chain</span>
              <span class="badge" [class.badge-success]="sh.status === 'clip_imported'" [class.badge-warn]="sh.status !== 'clip_imported'" style="margin-left:6px">
                {{ sh.status === 'clip_imported' ? 'GPU Clip Imported' : (sh.clip_source === 'local_cpu' ? 'Local Fallback' : 'Awaiting Clip') }}
              </span>
            </div>
            <div style="display:flex;gap:8px;align-items:center">
              <label class="btn btn-sm upload-lbl">
                ⬆ Upload .mp4
                <input type="file" accept="video/mp4" hidden (change)="uploadClip(p.id, sh.id, $event)" />
              </label>
              <button class="btn btn-sm" (click)="copyPrompt(sh.dense_prompt)">Copy Prompt</button>
            </div>
          </div>

          <div class="shot-body mt-2">
            <div style="flex:1;min-width:0">
              <div class="text-faint mono" style="font-size:11px;margin-bottom:4px">
                STRICT REF ORDER: {{ (sh.reference_indices || []).length ? ('Image ' + (sh.reference_indices || []).join(', Image ')) : 'None' }}
              </div>
              <pre class="prompt-box">{{ sh.dense_prompt }}</pre>
              <div class="text-faint mono" style="font-size:10.5px;margin-top:4px"><strong>NEGATIVE:</strong> {{ sh.negative_prompt }}</div>
            </div>
            <div class="shot-media" *ngIf="sh.last_frame_url || sh.clip_url">
              <div *ngIf="sh.last_frame_url" class="lf-wrap">
                <div class="text-faint" style="font-size:10.5px;margin-bottom:3px">Extracted Last Frame (→ Next Shot)</div>
                <img [src]="sh.last_frame_url" alt="Last frame" />
              </div>
              <video *ngIf="sh.clip_url" [src]="sh.clip_url" controls style="width:180px;border-radius:8px;margin-top:6px"></video>
            </div>
          </div>
        </div>
      </div>

      <div class="card empty-state" *ngIf="!selected()">
        <strong>No Free Film Project Yet</strong>
        Pick Script #3 ("Friday 6 PM") above and click <em>Build Shot Plan (₹0)</em> to generate dense chronological prompts, ordered reference sheets, and your free Kaggle/Colab bundle.
      </div>
    </div>

    <!-- TAB 2: MULTI-VIEW REFERENCE SHEETS -->
    <div *ngIf="tab() === 'sheets'">
      <div class="card mb-3">
        <div class="card-header">
          <div class="card-title">Create Reference Sheet (Sheet Maker Rules)</div>
          <button class="btn btn-sm" (click)="seedDefaults()">Seed Default Cast &amp; Sets</button>
        </div>
        <div class="grid grid-4" style="align-items:end">
          <div class="field">
            <label>Type</label>
            <select [(ngModel)]="newSheet.kind">
              <option value="character">Character (3 views, Single-Face Lock)</option>
              <option value="prop">Prop (3 views, Exact Count / No Text)</option>
              <option value="location">Location (2 views, No Characters)</option>
            </select>
          </div>
          <div class="field"><label>Name</label><input [(ngModel)]="newSheet.name" placeholder="e.g. Office Coffee Mug" /></div>
          <div class="field"><label>Lighting Mood</label><input [(ngModel)]="newSheet.lighting_mood" placeholder="dusk_office_warm_teal" /></div>
          <button class="btn btn-primary" (click)="createSheet()">+ Create Sheet</button>
        </div>
        <div class="field mt-2">
          <label>Locked Outfit / Exact Prop Count / Location Rules</label>
          <input [(ngModel)]="newSheet.outfit_or_prop_rules" placeholder="e.g. 1 solid matte black ceramic coffee mug, no logo, no text, neutral warm desk light" />
        </div>
      </div>

      <div class="grid grid-2">
        <div class="card" *ngFor="let s of sheets()">
          <div class="card-header">
            <div>
              <span class="badge" [class.badge-info]="s.kind === 'location'" [class.badge-warn]="s.kind === 'prop'" [class.badge-success]="s.kind === 'character'">{{ s.kind | uppercase }} · {{ s.view_count }} VIEWS</span>
              <strong style="margin-left:8px">{{ s.name }}</strong>
            </div>
            <span *ngIf="s.single_face_lock" class="badge badge-info">Single-Face Lock</span>
          </div>
          <img *ngIf="s.image_url" [src]="s.image_url" [alt]="s.name" class="sheet-img mb-2" />
          <div class="text-muted" style="font-size:12px"><strong>Locked Rules:</strong> {{ s.outfit_or_prop_rules }}</div>
          <div class="text-faint mono mt-1" style="font-size:10.5px">Lighting: {{ s.lighting_mood }} · Style: {{ s.style_preset }}</div>
        </div>
      </div>
    </div>

    <!-- TAB 3: HONEST FREE STACK & HARDWARE -->
    <div *ngIf="tab() === 'stack' && freeStack() as st">
      <div class="card mb-3">
        <div class="card-title mb-1">100% Free Generation Policy</div>
        <div class="text-muted" style="font-size:13px">{{ st.cost_policy }}</div>
      </div>
      <div class="grid grid-2">
        <div class="card">
          <div class="card-title mb-2">Open-Source Video Models (₹0 API Cost)</div>
          <div class="row-item" *ngFor="let m of st.models" style="flex-direction:column;align-items:flex-start;gap:4px">
            <div style="display:flex;justify-content:space-between;width:100%">
              <strong>{{ m.name }}</strong>
              <span class="badge badge-success">₹0.00</span>
            </div>
            <div class="text-muted" style="font-size:12px">{{ m.best_for }}</div>
            <div class="text-faint mono" style="font-size:11px">{{ m.runtime_note }}</div>
          </div>
        </div>
        <div class="card">
          <div class="card-title mb-2">Free Compute Environments</div>
          <div class="row-item" *ngFor="let c of st.cloud_gpu_options" style="flex-direction:column;align-items:flex-start;gap:4px">
            <div style="display:flex;justify-content:space-between;width:100%">
              <strong>{{ c.provider }}</strong>
              <span class="badge badge-info">{{ c.gpu }}</span>
            </div>
            <div class="text-muted" style="font-size:12px">Best for: {{ c.best_model }}</div>
          </div>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .proj-pills { display: flex; flex-wrap: wrap; gap: 8px; }
    .pill-btn { padding: 7px 12px; border-radius: 999px; border: 1px solid var(--border); background: var(--surface-soft); color: var(--text); font-size: 12px; cursor: pointer; }
    .pill-btn.active { border-color: var(--brand); background: var(--brand-soft); color: var(--brand); font-weight: 600; }
    .shot-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
    .shot-body { display: flex; gap: 16px; flex-wrap: wrap; }
    .prompt-box { background: rgba(6,10,20,0.65); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; font-size: 11.5px; white-space: pre-wrap; margin: 0; max-height: 220px; overflow-y: auto; color: var(--text); }
    .sheet-img { width: 100%; border-radius: 10px; border: 1px solid var(--border); }
    .lf-wrap img { width: 180px; border-radius: 8px; border: 1px solid var(--cyan); }
    .assembled-bar { display: flex; align-items: center; gap: 12px; padding: 10px 14px; border-radius: 10px; background: rgba(16,185,129,0.12); border: 1px solid rgba(16,185,129,0.4); font-size: 13px; }
    .upload-lbl { cursor: pointer; display: inline-flex; align-items: center; }
    .row-item { display: flex; padding: 10px 0; border-bottom: 1px solid var(--border); }
  `]
})
export class FilmmakerComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);

  tab = signal<'planner' | 'sheets' | 'stack'>('planner');
  scripts = signal<any[]>([]);
  sheets = signal<any[]>([]);
  projects = signal<any[]>([]);
  selected = signal<any | null>(null);
  freeStack = signal<any | null>(null);
  busy = signal(false);

  newProj = { script_id: null as number | null, look_preset: 'handheld_phone', target_model: 'wan22_ti2v_5b_free', aspect_ratio: '9:16', voice_lock_enabled: true };
  newSheet = { kind: 'prop', name: '', lighting_mood: 'dusk_office_warm_teal', outfit_or_prop_rules: '', style_preset: 'photorealistic' };

  ngOnInit() {
    this.http.get<any[]>('/api/scripts').subscribe((s) => {
      this.scripts.set(s);
      if (s.length && !this.newProj.script_id) {
        const fri = s.find((x) => (x.title || '').toLowerCase().includes('friday'));
        this.newProj.script_id = (fri || s[0]).id;
      }
    });
    this.http.get<any[]>('/api/filmmaker/sheets').subscribe((r) => this.sheets.set(r));
    this.http.get<any>('/api/filmmaker/free-stack').subscribe((r) => this.freeStack.set(r));
    this.loadProjects(true);
  }

  loadProjects(autoSelect = false) {
    this.http.get<any[]>('/api/filmmaker/projects').subscribe((rows) => {
      this.projects.set(rows);
      if (autoSelect && rows.length && !this.selected()) {
        this.selectProject(rows[0].id);
      }
    });
  }

  selectProject(id: number) {
    this.http.get<any>(`/api/filmmaker/projects/${id}`).subscribe((p) => this.selected.set(p));
  }

  createProject() {
    if (!this.newProj.script_id) return;
    this.busy.set(true);
    this.http.post<any>('/api/filmmaker/projects/from-script', this.newProj).subscribe({
      next: (p) => {
        this.busy.set(false);
        this.selected.set(p);
        this.loadProjects();
        this.toast.show(`Created Free AI Film Project #${p.id} (${p.shot_count} shots, ₹0.00)`, 'success');
      },
      error: (err) => {
        this.busy.set(false);
        this.toast.show(err?.error?.detail || 'Failed to create project', 'error');
      },
    });
  }

  recompileWithPreset(look: string) {
    const p = this.selected();
    if (!p) return;
    this.http.post<any>(`/api/filmmaker/projects/${p.id}/recompile`, { look_preset: look }).subscribe((updated) => {
      this.selected.set(updated);
      this.toast.show(`Recompiled all prompts for '${look}' look`, 'success');
    });
  }

  downloadBundle(projectId: number) {
    this.http.get(`/api/filmmaker/projects/${projectId}/export-bundle`, { responseType: 'blob' }).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `axisora_free_gpu_bundle_p${projectId}.zip`;
        a.click();
        URL.revokeObjectURL(url);
        this.toast.show('Downloaded Free Kaggle/Colab GPU Bundle (.zip)', 'success');
        this.selectProject(projectId);
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Bundle export failed', 'error'),
    });
  }

  uploadClip(projectId: number, shotId: number, event: Event) {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    this.http.post<any>(`/api/filmmaker/projects/${projectId}/shots/${shotId}/upload-clip`, fd).subscribe({
      next: () => {
        this.toast.show('MP4 clip validated, imported & last frame extracted for next shot!', 'success');
        this.selectProject(projectId);
        this.loadProjects();
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Clip upload failed', 'error'),
    });
    input.value = '';
  }

  assemble(projectId: number) {
    this.busy.set(true);
    this.http.post<any>(`/api/filmmaker/projects/${projectId}/assemble`, {}).subscribe({
      next: (res) => {
        this.busy.set(false);
        this.toast.show(`Assembled Video #${res.video_id} (QA ${res.qa_score}/100, ₹0.00)!`, 'success');
        this.selectProject(projectId);
        this.loadProjects();
      },
      error: (err) => {
        this.busy.set(false);
        this.toast.show(err?.error?.detail || 'Assembly failed', 'error');
      },
    });
  }

  copyPrompt(text: string) {
    navigator.clipboard?.writeText(text || '');
    this.toast.show('Dense prompt copied to clipboard', 'info');
  }

  seedDefaults() {
    this.http.post<any>('/api/filmmaker/sheets/seed-defaults', {}).subscribe((res) => {
      this.sheets.set(res.sheets || []);
      this.toast.show(`Synced ${res.seeded} default reference sheets`, 'success');
    });
  }

  createSheet() {
    if (!this.newSheet.name.trim()) return;
    this.http.post<any>('/api/filmmaker/sheets', this.newSheet).subscribe({
      next: () => {
        this.newSheet.name = '';
        this.newSheet.outfit_or_prop_rules = '';
        this.http.get<any[]>('/api/filmmaker/sheets').subscribe((r) => this.sheets.set(r));
        this.toast.show('Created multi-view reference sheet', 'success');
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Failed to create sheet', 'error'),
    });
  }
}
