import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-content',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Content &amp; Storyboard Studio</h1>
        <p class="page-desc">Story consistency validation, animated actions, shot framing, camera direction, subtitle styles, and scene-by-scene direction.</p>
      </div>
      <div class="btn-row">
        <button class="btn btn-cyan btn-sm" (click)="createSampleEpisode()">⚡ Load "Friday 6 PM" Test Episode</button>
      </div>
    </div>

    <div class="tabs">
      <button class="tab" [class.active]="tab() === 'scripts'" (click)="tab.set('scripts')">Scripts &amp; Storyboard ({{ scripts().length }})</button>
      <button class="tab" [class.active]="tab() === 'hooks'" (click)="tab.set('hooks')">Hook Studio ({{ selected()?.hook_candidates?.length || 0 }})</button>
      <button class="tab" [class.active]="tab() === 'categories'" (click)="tab.set('categories')">Categories &amp; Series ({{ categories().length }})</button>
    </div>

    <div class="studio-split" *ngIf="tab() === 'scripts'">
      <aside class="card script-list">
        <div class="card-title mb-2">All Scripts</div>
        <div class="empty-state" *ngIf="scripts().length === 0">
          <strong>No scripts yet</strong>
          Generate one from Research Studio.
        </div>
        <button *ngFor="let s of scripts()" class="script-item" [class.active]="selected()?.id === s.id" (click)="selectScript(s.id)">
          <div class="si-title truncate">{{ s.title }}</div>
          <div class="si-meta">
            <span class="badge badge-info">{{ s.language }}</span>
            <span>v{{ s.current_version }}</span>
            <span>{{ s.scenes_count }} scenes</span>
          </div>
        </button>
      </aside>

      <section class="editor-col" *ngIf="selected() as sc; else pickPrompt">
        <div class="card mb-2">
          <div class="card-header">
            <div style="flex: 1; min-width: 240px">
              <input [(ngModel)]="sc.title" class="title-input" />
              <div class="btn-row mt-1">
                <span class="badge badge-brand">{{ sc.status }}</span>
                <span class="badge badge-violet mono">{{ sc.ai_provider_used }}</span>
                <span class="text-faint" style="font-size: 12px">Version {{ sc.current_version }}</span>
              </div>
            </div>
            <div class="btn-row">
              <select [(ngModel)]="renderPreset" style="width: 190px">
                <option value="reels_9x16">IG Reels (1080×1920)</option>
                <option value="shorts_9x16">YT Shorts (1080×1920)</option>
                <option value="youtube_16x9">YT Landscape (1920×1080)</option>
              </select>
              <button class="btn btn-sm" (click)="saveScript()">Save v{{ sc.current_version + 1 }}</button>
              <button class="btn btn-success btn-sm" (click)="approveScript()">Approve</button>
              <button class="btn btn-primary btn-sm" (click)="renderVideo()" [disabled]="rendering()">
                {{ rendering() ? 'Queuing...' : '▶ Render Video' }}
              </button>
            </div>
          </div>

          <div class="grid grid-3">
            <div class="field">
              <label>Language</label>
              <select [(ngModel)]="sc.language">
                <option value="telugu-english">Telugu-English Mixed</option>
                <option value="english">Indian English</option>
                <option value="telugu">Telugu</option>
              </select>
            </div>
            <div class="field">
              <label>Target Duration (sec)</label>
              <select [(ngModel)]="sc.target_duration_sec">
                <option [ngValue]="15">15s (Teaser)</option>
                <option [ngValue]="30">30s (Quick Short)</option>
                <option [ngValue]="45">45s</option>
                <option [ngValue]="55">55s (Default Short)</option>
                <option [ngValue]="60">60s</option>
                <option [ngValue]="90">90s (Deep Dive)</option>
                <option [ngValue]="180">180s (Explainer)</option>
              </select>
            </div>
            <div class="field">
              <label>Opening Hook</label>
              <input [(ngModel)]="sc.hook" />
            </div>
          </div>
          <div class="grid grid-3 mt-2">
            <div class="field">
              <label>Subtitle Style</label>
              <select [(ngModel)]="sc.subtitle_style">
                <option value="comedy">Dynamic Comedy (Highlighted)</option>
                <option value="educational">Clean Educational</option>
                <option value="word_emphasis">Word-by-Word Emphasis</option>
                <option value="character_dialogue">Character Dialogue Captions</option>
              </select>
            </div>
            <div class="field">
              <label>Story Consistency Score</label>
              <div style="display:flex; align-items:center; gap:8px; height:38px">
                <span class="badge mono" [class.badge-success]="sc.story_validation?.passed" [class.badge-warn]="!sc.story_validation?.passed">
                  {{ sc.story_validation?.score ?? '—' }}/100 {{ sc.story_validation?.passed ? 'COHERENT' : 'NEEDS REVIEW' }}
                </span>
                <button class="btn btn-sm" (click)="validateStory()">Validate</button>
              </div>
            </div>
            <div class="field">
              <label>Audio Mix (Dialogue / BGM / SFX)</label>
              <div class="mono text-muted" style="font-size:12px; padding-top:10px">
                D: {{ sc.audio_mix?.dialogue_gain ?? 1.0 }} · B: {{ sc.audio_mix?.bgm_gain ?? 0.16 }} · S: {{ sc.audio_mix?.sfx_gain ?? 0.42 }}
              </div>
            </div>
          </div>
          <div class="btn-row mt-2">
            <button class="btn btn-sm" (click)="regenerate()">⟳ Regenerate Variant</button>
            <button class="btn btn-sm" (click)="showVersions.set(!showVersions())">Version History ({{ sc.versions?.length || 0 }})</button>
          </div>
          <div class="ver-box mt-2" *ngIf="showVersions()">
            <div class="ver-item" *ngFor="let v of sc.versions">
              <strong class="mono">v{{ v.version_number }}</strong> — {{ v.change_summary }}
              <span class="text-faint">by {{ v.created_by }} • {{ v.created_at | date:'short' }}</span>
            </div>
          </div>
        </div>

        <div class="scene-list">
          <div class="card scene-card" *ngFor="let scene of sc.scenes">
            <div class="card-header">
              <div class="btn-row">
                <span class="badge badge-brand mono">SCENE {{ scene.scene_order }}</span>
                <input [(ngModel)]="scene.heading" style="width: 240px; font-weight: 600" />
              </div>
              <button class="btn btn-sm" (click)="saveScene(scene)">Save Scene</button>
            </div>
            <div class="grid grid-4 mb-2">
              <div class="field">
                <label>Character</label>
                <select [(ngModel)]="scene.character_slug">
                  <option *ngFor="let c of characters()" [value]="c.slug">{{ c.name }}</option>
                </select>
              </div>
              <div class="field">
                <label>Expression</label>
                <select [(ngModel)]="scene.expression">
                  <option *ngFor="let e of expressions" [value]="e">{{ e }}</option>
                </select>
              </div>
              <div class="field">
                <label>Background</label>
                <select [(ngModel)]="scene.background_slug">
                  <option *ngFor="let b of backgrounds()" [value]="b.slug">{{ b.name }}</option>
                </select>
              </div>
              <div class="field">
                <label>Visual / SFX</label>
                <div style="display:flex; gap:6px">
                  <select [(ngModel)]="scene.visual_type">
                    <option value="character">Character</option>
                    <option value="title_card">Title Card</option>
                    <option value="code">Code Editor</option>
                    <option value="terminal">Terminal</option>
                    <option value="browser">Browser</option>
                    <option value="diagram">Diagram</option>
                  </select>
                  <select [(ngModel)]="scene.sound_effect">
                    <option value="none">No SFX</option>
                    <option value="whoosh">Whoosh</option>
                    <option value="pop">Pop</option>
                    <option value="typing">Typing</option>
                    <option value="error_buzz">Error Buzz</option>
                    <option value="laugh_sting">Comedy Sting</option>
                    <option value="ding">Ding</option>
                  </select>
                </div>
              </div>
            </div>
            <div class="grid grid-4 mb-2">
              <div class="field">
                <label>Animation Action</label>
                <select [(ngModel)]="scene.character_action">
                  <option *ngFor="let a of actions" [value]="a">{{ a }}</option>
                </select>
              </div>
              <div class="field">
                <label>Shot Framing</label>
                <select [(ngModel)]="scene.shot_type">
                  <option *ngFor="let st of shotTypes" [value]="st">{{ st }}</option>
                </select>
              </div>
              <div class="field">
                <label>Camera Move</label>
                <select [(ngModel)]="scene.camera_direction">
                  <option *ngFor="let cm of cameraMoves" [value]="cm">{{ cm }}</option>
                </select>
              </div>
              <div class="field">
                <label>Emotion / Sticker Text</label>
                <div style="display:flex; gap:6px">
                  <select [(ngModel)]="scene.emotion" style="width:120px">
                    <option *ngFor="let em of emotions" [value]="em">{{ em }}</option>
                  </select>
                  <input [(ngModel)]="scene.on_screen_text" placeholder="FRIDAY 6 PM" />
                </div>
              </div>
            </div>
            <div class="grid grid-2">
              <div class="field"><label>Spoken Dialogue</label><textarea [(ngModel)]="scene.dialogue_text"></textarea></div>
              <div class="field"><label>On-Screen Subtitle</label><textarea [(ngModel)]="scene.subtitle_text"></textarea></div>
            </div>
            <div class="field mt-2" *ngIf="scene.visual_type === 'code' || scene.visual_type === 'terminal' || scene.visual_type === 'diagram' || scene.visual_type === 'browser'">
              <label>Code / Terminal / Architecture Card Text</label>
              <textarea [(ngModel)]="scene.code_snippet" class="mono"></textarea>
            </div>
          </div>
        </div>
      </section>

      <ng-template #pickPrompt>
        <div class="card empty-state"><strong>Select a script on the left</strong>Edit scenes, dialogue, characters, expressions, SFX, and send directly to the FFmpeg renderer.</div>
      </ng-template>
    </div>

    <div *ngIf="tab() === 'hooks'">
      <div class="card mb-3" *ngIf="selected() as sc; else hookEmpty">
        <div class="card-header">
          <div>
            <div class="card-title">Hook-First Opening Studio — {{ sc.title }}</div>
            <div class="card-subtitle">Start directly in the crisis (0–3s), trigger curiosity (3–6s), rewind (6–9s). Never open with a static logo.</div>
          </div>
          <div class="btn-row">
            <select [(ngModel)]="preferredHookStyle" style="width: 190px">
              <option value="problem_first">Problem First</option>
              <option value="unexpected_incident">Unexpected Incident</option>
              <option value="funny_reaction">Funny Reaction</option>
              <option value="question_based">Question Based</option>
              <option value="common_mistake">Common Mistake</option>
              <option value="dramatic_failure">Dramatic Failure</option>
            </select>
            <button class="btn btn-primary btn-sm" (click)="generateHooks()">⟳ Generate 3 Hook Options</button>
          </div>
        </div>
        <div class="grid grid-3" *ngIf="sc.hook_candidates?.length">
          <div class="card" *ngFor="let h of sc.hook_candidates" [style.border-color]="sc.selected_hook_index === h.index ? 'var(--brand)' : 'var(--border)'">
            <div class="btn-row" style="justify-content:space-between">
              <span class="badge badge-brand">{{ h.label }}</span>
              <span class="badge badge-success mono">{{ h.score_total }}/100</span>
            </div>
            <h3 class="mt-2" style="font-size:15px">{{ h.headline }}</h3>
            <p class="mt-1" style="font-size:13px"><strong>0–3s:</strong> "{{ h.opening_dialogue }}"</p>
            <p class="text-muted" style="font-size:12px"><strong>3–6s:</strong> {{ h.curiosity_line }}</p>
            <p class="text-faint" style="font-size:12px"><strong>6–9s:</strong> {{ h.rewind_line }}</p>
            <div class="btn-row mt-2">
              <button class="btn btn-sm" [class.btn-primary]="sc.selected_hook_index === h.index" (click)="selectHook(h.index)">
                {{ sc.selected_hook_index === h.index ? '✓ Selected Hook' : 'Use This Hook' }}
              </button>
            </div>
          </div>
        </div>
        <div class="empty-state" *ngIf="!sc.hook_candidates?.length">
          <strong>No hook candidates yet</strong>
          Click "Generate 3 Hook Options" above to evaluate scroll-stopping openings.
        </div>
      </div>
      <ng-template #hookEmpty>
        <div class="card empty-state"><strong>Select a script first</strong>Open the Scripts &amp; Storyboard tab or click "Load Friday 6 PM Test Episode".</div>
      </ng-template>
    </div>

    <div class="grid grid-2" *ngIf="tab() === 'categories'">
      <div class="card" *ngFor="let c of categories()">
        <div class="card-header">
          <div>
            <div class="card-title" [style.color]="c.color_hex">{{ c.name }}</div>
            <div class="card-subtitle">{{ c.description }}</div>
          </div>
          <span class="badge">{{ c.series_count }} series</span>
        </div>
        <div class="series-item" *ngFor="let s of c.series">
          <div>
            <strong>{{ s.name }}</strong>
            <div class="btn-row mt-1">
              <span class="badge" [class.badge-info]="s.visual_mode === 'diagram_only'" [class.badge-violet]="s.visual_mode === 'code_focus'" [class.badge-brand]="s.visual_mode === 'sitcom_cast'">
                {{ s.visual_mode === 'diagram_only' ? 'DIAGRAM ONLY • NO PERSONS' : (s.visual_mode === 'code_focus' ? 'CODE FOCUS • NO PERSONS' : 'ANIMATED CAST') }}
              </span>
              <span class="text-faint mono" style="font-size: 11px">{{ s.topics_count || 0 }} episodes</span>
            </div>
            <div class="text-faint mt-1" style="font-size: 12px">{{ s.description }}</div>
            <div class="text-muted mt-1" style="font-size: 11.5px"><em>Template:</em> {{ s.prompt_template }}</div>
          </div>
          <span class="badge badge-info">{{ s.default_language }}</span>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .studio-split { display: grid; grid-template-columns: 290px minmax(0, 1fr); gap: 16px; align-items: start; }
    .script-list { display: flex; flex-direction: column; gap: 6px; position: sticky; top: 80px; max-height: calc(100vh - 110px); overflow-y: auto; }
    .script-item { text-align: left; width: 100%; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--border); background: transparent; color: var(--text); cursor: pointer; font-family: inherit; }
    .script-item.active { background: var(--brand-soft); border-color: rgba(255,107,43,0.4); }
    .si-title { font-weight: 600; font-size: 13px; }
    .si-meta { display: flex; gap: 8px; align-items: center; margin-top: 4px; font-size: 11px; color: var(--text-faint); }
    .title-input { font-family: 'Space Grotesk', sans-serif; font-size: 18px; font-weight: 700; }
    .scene-list { display: flex; flex-direction: column; gap: 12px; }
    .ver-box { background: var(--surface-soft); padding: 10px 12px; border-radius: 10px; display: flex; flex-direction: column; gap: 6px; font-size: 12px; }
    .series-item { display: flex; justify-content: space-between; gap: 12px; align-items: start; padding: 10px 0; border-bottom: 1px solid var(--border); }
    .series-item:last-child { border-bottom: none; }
    @media (max-width: 960px) { .studio-split { grid-template-columns: 1fr; } }
  `]
})
export class ContentComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);

  tab = signal<'scripts' | 'hooks' | 'categories'>('scripts');
  preferredHookStyle = 'problem_first';
  scripts = signal<any[]>([]);
  categories = signal<any[]>([]);
  characters = signal<any[]>([]);
  backgrounds = signal<any[]>([]);
  selected = signal<any | null>(null);
  showVersions = signal(false);
  rendering = signal(false);
  renderPreset = 'reels_9x16';
  expressions = ['neutral', 'happy', 'shocked', 'angry', 'thinking', 'confused', 'proud', 'panic', 'cry'];
  actions = ['idle', 'talk', 'wave', 'celebrate', 'jump', 'point', 'facepalm', 'shake_head', 'angry', 'shocked', 'laugh', 'walk', 'run', 'think', 'confused', 'cry'];
  shotTypes = ['wide_establishing', 'medium', 'closeup_reaction', 'over_shoulder', 'code_closeup', 'two_char', 'split_screen', 'dramatic_zoom', 'pan_shot', 'reaction_cut'];
  cameraMoves = ['static', 'zoom_in', 'zoom_out', 'pan_left', 'pan_right', 'shake', 'punch_zoom'];
  emotions = ['neutral', 'excited', 'calm', 'sarcastic', 'angry', 'panicked', 'shocked', 'confused', 'proud', 'happy', 'sad'];

  ngOnInit() {
    this.http.get<any[]>('/api/categories').subscribe((r) => this.categories.set(r));
    this.http.get<any[]>('/api/characters').subscribe((r) => this.characters.set(r));
    this.http.get<any[]>('/api/characters/backgrounds/list').subscribe((r) => this.backgrounds.set(r));
    this.loadScripts();
  }

  loadScripts() {
    this.http.get<any[]>('/api/scripts').subscribe((rows) => {
      this.scripts.set(rows);
      const qid = Number(this.route.snapshot.queryParamMap.get('scriptId'));
      if (qid) this.selectScript(qid);
      else if (rows.length && !this.selected()) this.selectScript(rows[0].id);
    });
  }

  selectScript(id: number) {
    this.http.get<any>(`/api/scripts/${id}`).subscribe((res) => this.selected.set(res));
  }

  saveScript() {
    const sc = this.selected();
    if (!sc) return;
    this.http.patch<any>(`/api/scripts/${sc.id}`, {
      title: sc.title, language: sc.language, target_duration_sec: sc.target_duration_sec, hook: sc.hook,
      subtitle_style: sc.subtitle_style,
      change_summary: 'Updated script metadata from Content Studio'
    }).subscribe((res) => {
      this.selected.set(res);
      this.toast.show(`Saved version v${res.current_version}`, 'success');
      this.loadScripts();
    });
  }

  validateStory() {
    const sc = this.selected();
    if (!sc) return;
    this.http.post<any>(`/api/scripts/${sc.id}/validate-story`, {}).subscribe((res) => {
      this.toast.show(`Story score: ${res.score}/100 (${res.passed ? 'COHERENT' : 'NEEDS REVIEW'})`, res.passed ? 'success' : 'warning');
      this.selectScript(sc.id);
    });
  }

  createSampleEpisode() {
    this.toast.show('Creating hook-first cinematic Friday 6 PM episode...', 'info');
    this.http.post<any>('/api/scripts/create-sample-friday-episode', {}).subscribe({
      next: (res) => {
        this.toast.show('Loaded hook-first "Friday 6 PM — The Developer\'s Worst Nightmare"!', 'success');
        this.selected.set(res);
        this.loadScripts();
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Failed to create test episode', 'error')
    });
  }

  generateHooks() {
    const sc = this.selected();
    if (!sc) return;
    this.http.post<any>(`/api/scripts/${sc.id}/hooks/generate?preferred_style=${this.preferredHookStyle}`, {}).subscribe((res) => {
      this.toast.show(`Generated ${res.hook_candidates.length} ranked hook candidates!`, 'success');
      this.selectScript(sc.id);
    });
  }

  selectHook(index: number) {
    const sc = this.selected();
    if (!sc) return;
    this.http.post<any>(`/api/scripts/${sc.id}/hooks/select?index=${index}`, {}).subscribe(() => {
      this.toast.show('Opening hook updated in Scene 1!', 'success');
      this.selectScript(sc.id);
    });
  }

  saveScene(scene: any) {
    const sc = this.selected();
    if (!sc) return;
    this.http.patch<any>(`/api/scripts/${sc.id}/scenes/${scene.id}`, scene).subscribe(() => {
      this.toast.show(`Scene ${scene.scene_order} saved`, 'success');
      this.selectScript(sc.id);
    });
  }

  approveScript() {
    const sc = this.selected();
    if (!sc) return;
    this.http.post<any>(`/api/scripts/${sc.id}/approve`, {}).subscribe(() => {
      this.toast.show('Script approved!', 'success');
      this.selectScript(sc.id);
    });
  }

  regenerate() {
    const sc = this.selected();
    if (!sc) return;
    this.http.post<any>(`/api/scripts/${sc.id}/regenerate`, {
      language: sc.language, target_duration_sec: sc.target_duration_sec
    }).subscribe((res) => {
      this.toast.show(`Generated new variant #${res.id}`, 'success');
      this.selected.set(res);
      this.loadScripts();
    });
  }

  renderVideo() {
    const sc = this.selected();
    if (!sc) return;
    this.rendering.set(true);
    this.http.post<any>('/api/videos/render', {
      script_id: sc.id, format_preset: this.renderPreset, include_bgm: true, async_mode: true
    }).subscribe({
      next: (res) => {
        this.rendering.set(false);
        this.toast.show(`Video #${res.video_id} queued for rendering!`, 'success');
        this.router.navigate(['/videos']);
      },
      error: (err) => {
        this.rendering.set(false);
        this.toast.show(err?.error?.detail || 'Render queue failed', 'error');
      }
    });
  }
}
