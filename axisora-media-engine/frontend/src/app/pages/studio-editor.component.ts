import { HttpClient } from '@angular/common/http';
import { Component, ElementRef, OnDestroy, OnInit, ViewChild, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-studio-editor',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  template: `
    <div class="nle-root">
      <!-- A. TOP TOOLBAR -->
      <header class="nle-top">
        <div class="tb-group">
          <select class="proj-sel" [ngModel]="project()?.id" (ngModelChange)="selectProject($event)">
            <option *ngFor="let p of projects()" [ngValue]="p.id">#{{ p.id }} — {{ p.title }}</option>
          </select>
          <button class="tbtn" (click)="newBlankProject()">+ Blank</button>
          <select class="proj-sel" [(ngModel)]="seedScriptId" style="max-width:200px">
            <option *ngFor="let s of scripts()" [ngValue]="s.id">From Script #{{ s.id }}</option>
          </select>
          <button class="tbtn" (click)="createFromScript()" [disabled]="!seedScriptId || busy()">Load Script</button>
        </div>

        <div class="tb-group" *ngIf="project() as p">
          <button class="tbtn" (click)="undo()" [disabled]="!p.can_undo" title="Undo">↩ Undo</button>
          <button class="tbtn" (click)="redo()" [disabled]="!p.can_redo" title="Redo">↪ Redo</button>
          <select class="proj-sel sm" [ngModel]="p.aspect_ratio" (ngModelChange)="patchProject({ aspect_ratio: $event })">
            <option value="9:16">9:16 Reels/Shorts</option>
            <option value="16:9">16:9 YouTube</option>
          </select>
          <select class="proj-sel sm" [ngModel]="p.fps" (ngModelChange)="patchProject({ fps: +$event })">
            <option [ngValue]="24">24 FPS</option>
            <option [ngValue]="30">30 FPS</option>
            <option [ngValue]="60">60 FPS</option>
          </select>
          <span class="badge badge-info">{{ p.status }}</span>
          <button class="tbtn primary" (click)="exportMp4()" [disabled]="busy()">
            {{ busy() ? 'Rendering...' : '⬇ Export MP4' }}
          </button>
        </div>
      </header>

      <!-- MIDDLE 3-COLUMN WORKSPACE -->
      <div class="nle-mid">
        <!-- B. LEFT SIDEBAR -->
        <aside class="nle-left">
          <div class="ltabs">
            <button [class.act]="leftTab() === 'media'" (click)="leftTab.set('media')">Media</button>
            <button [class.act]="leftTab() === 'stock'" (click)="leftTab.set('stock')">Stock</button>
            <button [class.act]="leftTab() === 'text'" (click)="leftTab.set('text')">Text</button>
            <button [class.act]="leftTab() === 'ai'" (click)="leftTab.set('ai')">AI</button>
          </div>

          <div class="lbody" *ngIf="leftTab() === 'media'">
            <label class="upload-box">
              ⬆ Upload Video / Image / Audio
              <input type="file" accept="video/mp4,video/quicktime,image/*,audio/*" hidden (change)="uploadAsset($event)" />
            </label>
            <div class="asset-item" *ngFor="let a of mediaAssets()">
              <div class="ameta">
                <strong>{{ a.title }}</strong>
                <span class="mono">{{ a.media_kind }} · {{ a.duration_sec }}s · {{ a.source_type }}</span>
                <span class="lic">{{ a.license_name }}</span>
              </div>
              <button class="tbtn xs primary" (click)="addAssetToTimeline(a)">+ Add</button>
            </div>
            <div class="empty-mini" *ngIf="mediaAssets().length === 0">Upload your own footage or import licensed Pexels/Pixabay clips from the Stock tab.</div>
          </div>

          <div class="lbody" *ngIf="leftTab() === 'stock'">
            <div class="stock-bar">
              <select [(ngModel)]="stockProvider" class="proj-sel sm">
                <option value="pexels">Pexels (₹0)</option>
                <option value="pixabay">Pixabay (₹0)</option>
              </select>
              <input [(ngModel)]="stockQuery" placeholder="office coding..." (keyup.enter)="searchStock()" />
              <button class="tbtn xs primary" (click)="searchStock()">Go</button>
            </div>
            <div class="warn-mini" *ngIf="stockMsg()">
              {{ stockMsg() }}
              <a routerLink="/settings" class="lnk">Settings →</a>
            </div>
            <div class="stock-card" *ngFor="let r of stockResults()">
              <img *ngIf="r.thumbnail_url" [src]="r.thumbnail_url" [alt]="r.title" />
              <div class="ameta">
                <strong>{{ r.title }}</strong>
                <span class="mono">{{ r.duration_sec }}s · {{ r.width }}×{{ r.height }}</span>
                <span class="lic">{{ r.license_name }}</span>
              </div>
              <button class="tbtn xs primary" (click)="importStock(r)">Import</button>
            </div>
          </div>

          <div class="lbody" *ngIf="leftTab() === 'text'">
            <textarea [(ngModel)]="newText" rows="3" placeholder="Enter overlay or Telugu caption (e.g. శుక్రవారం 6 PM...)"></textarea>
            <select [(ngModel)]="newTextKind" class="proj-sel sm mt1">
              <option value="overlay_text">Text Overlay (Top Hook)</option>
              <option value="caption">Caption / Subtitle (Bottom)</option>
            </select>
            <button class="tbtn primary mt1" style="width:100%" (click)="addTextClip()" [disabled]="!project()">+ Add to Playhead ({{ playhead().toFixed(1) }}s)</button>
          </div>

          <div class="lbody" *ngIf="leftTab() === 'ai' && providerStatus() as ps">
            <div class="ai-box">
              <strong>Free Cloud GPU Bundle (₹0)</strong>
              <p>Use LivePortrait, LTX-Video, or Wan 2.2 TI2V-5B via Kaggle T4 x2 / Colab T4.</p>
              <a routerLink="/filmmaker" class="tbtn xs primary">Open Filmmaker AI →</a>
            </div>
            <div class="ai-box mt1">
              <strong>Optional Paid Hero Clips (fal.ai)</strong>
              <span class="badge" [class.badge-success]="ps.fal_ai?.configured" [class.badge-warn]="!ps.fal_ai?.configured">
                {{ ps.fal_ai?.configured ? 'Key Configured' : 'Disabled (No Key)' }}
              </span>
              <p *ngFor="let m of ps.fal_ai?.models" class="mono" style="font-size:10.5px;margin:4px 0">
                {{ m.id }}: ₹{{ m.inr_per_sec }}/s (5s ≈ ₹{{ m.sample_5s_inr }})
              </p>
              <a routerLink="/settings" class="lnk">Configure in Settings →</a>
            </div>
          </div>
        </aside>

        <!-- C. CENTER PREVIEW STAGE -->
        <section class="nle-center">
          <div class="preview-wrap" *ngIf="project() as p">
            <div class="canvas-frame" [class.landscape]="p.aspect_ratio === '16:9'" [style.background]="p.bg_color">
              <ng-container *ngIf="exportUrl() && showExported(); else liveStage">
                <video [src]="exportUrl()!" controls class="stage-media"></video>
              </ng-container>
              <ng-template #liveStage>
                <ng-container *ngIf="activeVideoClip() as vc">
                  <video #stageVideo *ngIf="vc.media_type === 'video' && vc.url" [src]="vc.url" class="stage-media" controls playsinline preload="auto" [style.filter]="clipCssFilter(vc)" [style.transform]="'scale(' + (vc.scale || 1) + ')'" (loadedmetadata)="syncStageVideoTime(vc)" (timeupdate)="onStageVideoTime(vc)"></video>
                  <img *ngIf="vc.media_type === 'image' && vc.url" [src]="vc.url" class="stage-media" [style.filter]="clipCssFilter(vc)" [style.transform]="'scale(' + (vc.scale || 1) + ')'" />
                </ng-container>
                <div class="stage-empty" *ngIf="!activeVideoClip()">
                  <span>No clip at {{ playhead().toFixed(1) }}s</span>
                </div>
                <div class="ov-text top" *ngIf="activeOverlay('overlay_text') as ot">{{ ot.text_content }}</div>
                <div class="ov-text bot" *ngIf="activeOverlay('caption') as ct">{{ ct.text_content }}</div>
              </ng-template>
            </div>
          </div>

          <div class="transport" *ngIf="project() as p">
            <button class="tbtn sm" (click)="playhead.set(0)">⏮</button>
            <button class="tbtn sm primary" (click)="togglePlay()">{{ playing() ? '⏸ Pause' : '▶ Play' }}</button>
            <span class="mono time-read">{{ fmtTime(playhead()) }} / {{ fmtTime(p.duration_sec) }}</span>
            <input type="range" min="0" [max]="p.duration_sec || 10" step="0.1" [ngModel]="playhead()" (ngModelChange)="playhead.set(+$event)" class="scrub" />
            <button *ngIf="exportUrl()" class="tbtn sm" (click)="showExported.set(!showExported())">
              {{ showExported() ? 'Live Timeline' : 'View Exported MP4' }}
            </button>
          </div>
        </section>

        <!-- D. RIGHT PROPERTIES INSPECTOR -->
        <aside class="nle-right">
          <div class="rhead">Inspector</div>
          <div class="rbody" *ngIf="selectedClip() as cl; else noClip">
            <div class="field"><label>Label</label><input [(ngModel)]="cl.label" /></div>
            <div class="rgrid">
              <div class="field"><label>Start (s)</label><input type="number" step="0.1" [(ngModel)]="cl.start_time_sec" /></div>
              <div class="field"><label>Duration (s)</label><input type="number" step="0.1" [(ngModel)]="cl.duration_sec" /></div>
              <div class="field"><label>Trim In (s)</label><input type="number" step="0.1" [(ngModel)]="cl.trim_in_sec" /></div>
              <div class="field"><label>Scale</label><input type="number" step="0.05" min="1" max="2" [(ngModel)]="cl.scale" /></div>
              <div class="field"><label>Volume</label><input type="number" step="0.05" min="0" max="2" [(ngModel)]="cl.volume" /></div>
              <div class="field"><label>Opacity</label><input type="number" step="0.05" min="0.1" max="1" [(ngModel)]="cl.opacity" /></div>
              <div class="field"><label>Fade In (s)</label><input type="number" step="0.1" min="0" [(ngModel)]="cl.fade_in_sec" /></div>
              <div class="field"><label>Fade Out (s)</label><input type="number" step="0.1" min="0" [(ngModel)]="cl.fade_out_sec" /></div>
            </div>

            <div class="field mt1">
              <label>Transition In</label>
              <select [(ngModel)]="cl.transition_in">
                <option value="cut">Cut</option>
                <option value="fade">Fade</option>
                <option value="dissolve">Dissolve</option>
                <option value="wipe">Wipe</option>
                <option value="zoom">Zoom</option>
              </select>
            </div>

            <ng-container *ngIf="cl.media_type === 'video' || cl.media_type === 'image'">
              <div class="sec-lbl">Color &amp; Effects</div>
              <div class="rgrid">
                <div class="field"><label>Exposure</label><input type="range" min="-0.3" max="0.3" step="0.02" [(ngModel)]="cl.effect_config.exposure" /></div>
                <div class="field"><label>Contrast</label><input type="range" min="0.6" max="1.6" step="0.02" [(ngModel)]="cl.effect_config.contrast" /></div>
                <div class="field"><label>Saturation</label><input type="range" min="0" max="2" step="0.05" [(ngModel)]="cl.effect_config.saturation" /></div>
                <div class="field"><label>Blur</label><input type="range" min="0" max="6" step="0.2" [(ngModel)]="cl.effect_config.blur" /></div>
              </div>
              <label class="chk"><input type="checkbox" [(ngModel)]="cl.effect_config.vignette" /> Vignette</label>
            </ng-container>

            <div class="field mt1" *ngIf="cl.media_type === 'text' || cl.media_type === 'caption'">
              <label>Text / Caption Content</label>
              <textarea [(ngModel)]="cl.text_content" rows="3"></textarea>
            </div>

            <div class="lic-note mt1">License: <strong>{{ cl.license_name }}</strong> ({{ cl.source_provider }})</div>

            <div class="act-row mt1">
              <button class="tbtn primary" (click)="saveClip(cl)">Apply</button>
              <button class="tbtn" (click)="splitSelected()">Split</button>
              <button class="tbtn" (click)="dupSelected()">Dup</button>
              <button class="tbtn danger" (click)="delSelected()">Del</button>
            </div>
          </div>
          <ng-template #noClip>
            <div class="empty-mini">Select any clip on the timeline to trim, adjust color/effects, fades, volume, transition, or text.</div>
          </ng-template>
        </aside>
      </div>

      <!-- E. BOTTOM MULTI-TRACK TIMELINE -->
      <section class="nle-timeline" *ngIf="project() as p">
        <div class="tl-bar">
          <strong>Timeline</strong>
          <button class="tbtn xs" (click)="splitSelected()" [disabled]="!selectedClip()">✂ Split at {{ playhead().toFixed(1) }}s</button>
          <button class="tbtn xs" (click)="dupSelected()" [disabled]="!selectedClip()">⧉ Duplicate</button>
          <button class="tbtn xs danger" (click)="delSelected()" [disabled]="!selectedClip()">✕ Delete</button>
          <span class="mono text-faint" style="margin-left:auto;font-size:11px">Zoom:</span>
          <input type="range" min="16" max="80" [(ngModel)]="pxPerSec" style="width:110px" />
        </div>

        <div class="tl-scroll">
          <div class="tl-track" *ngFor="let tr of p.tracks">
            <div class="tr-head">
              <span class="tr-name">{{ tr.name }}</span>
              <div class="tr-btns">
                <button (click)="toggleTrack(tr, 'is_visible')" [class.off]="!tr.is_visible" title="Toggle Visibility">👁</button>
                <button (click)="toggleTrack(tr, 'is_muted')" [class.off]="tr.is_muted" title="Mute">🔇</button>
                <button (click)="toggleTrack(tr, 'is_locked')" [class.off]="tr.is_locked" title="Lock">🔒</button>
              </div>
            </div>
            <div class="tr-lane" [style.width.px]="Math.max(900, (p.duration_sec + 10) * pxPerSec)">
              <div class="playhead-line" [style.left.px]="playhead() * pxPerSec"></div>
              <div
                *ngFor="let cl of tr.clips"
                class="clip-blk"
                [class]="'clip-blk ' + tr.track_type"
                [class.sel]="selectedClip()?.id === cl.id"
                [style.left.px]="cl.start_time_sec * pxPerSec"
                [style.width.px]="Math.max(28, cl.duration_sec * pxPerSec)"
                (click)="pickClip(cl)"
              >
                <span class="clip-lbl">{{ cl.label }}</span>
                <span class="clip-dur">{{ cl.duration_sec.toFixed(1) }}s</span>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  `,
  styles: [`
    .nle-root { display: flex; flex-direction: column; height: calc(100vh - 90px); min-height: 660px; background: #070b14; border: 1px solid var(--border); border-radius: 14px; overflow: hidden; color: #f1f5f9; }
    .nle-top { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 10px 14px; background: #0e1424; border-bottom: 1px solid #1f2a44; flex-wrap: wrap; }
    .tb-group { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .proj-sel { background: #141c31; border: 1px solid #283554; color: #f1f5f9; border-radius: 8px; padding: 6px 9px; font-size: 12px; }
    .proj-sel.sm { padding: 4px 7px; font-size: 11.5px; }
    .tbtn { background: #1a243d; border: 1px solid #2c3b5e; color: #f1f5f9; border-radius: 8px; padding: 6px 11px; font-size: 12px; cursor: pointer; font-weight: 600; }
    .tbtn:hover:not(:disabled) { background: #233154; }
    .tbtn:disabled { opacity: 0.45; cursor: not-allowed; }
    .tbtn.primary { background: #ff6b2b; border-color: #ff6b2b; color: #fff; }
    .tbtn.danger { border-color: #ef4444; color: #fca5a5; }
    .tbtn.sm { padding: 5px 9px; font-size: 11.5px; }
    .tbtn.xs { padding: 4px 8px; font-size: 11px; }
    .nle-mid { flex: 1; display: grid; grid-template-columns: 270px 1fr 270px; min-height: 0; overflow: hidden; }
    .nle-left, .nle-right { background: #0b1020; border-right: 1px solid #1f2a44; display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
    .nle-right { border-right: none; border-left: 1px solid #1f2a44; }
    .ltabs { display: grid; grid-template-columns: repeat(4, 1fr); border-bottom: 1px solid #1f2a44; }
    .ltabs button { background: transparent; border: none; color: #94a3b8; padding: 9px 4px; font-size: 11.5px; font-weight: 600; cursor: pointer; border-bottom: 2px solid transparent; }
    .ltabs button.act { color: #ff6b2b; border-bottom-color: #ff6b2b; }
    .lbody, .rbody { flex: 1; overflow-y: auto; padding: 10px; display: flex; flex-direction: column; gap: 8px; }
    .rhead { padding: 9px 12px; font-size: 12px; font-weight: 700; border-bottom: 1px solid #1f2a44; color: #e2e8f0; }
    .upload-box { display: block; text-align: center; padding: 12px; border: 1.5px dashed #3b4d78; border-radius: 10px; font-size: 12px; cursor: pointer; color: #38bdf8; }
    .asset-item, .stock-card { background: #12192e; border: 1px solid #1f2a44; border-radius: 10px; padding: 8px; display: flex; flex-direction: column; gap: 6px; }
    .stock-card img { width: 100%; height: 90px; object-fit: cover; border-radius: 6px; }
    .ameta { display: flex; flex-direction: column; font-size: 11.5px; gap: 2px; }
    .ameta .lic { color: #2dd4bf; font-size: 10px; }
    .stock-bar { display: flex; gap: 4px; }
    .stock-bar input { flex: 1; min-width: 0; background: #141c31; border: 1px solid #283554; color: #fff; border-radius: 6px; padding: 4px 7px; font-size: 11.5px; }
    .ai-box { background: #12192e; border: 1px solid #233052; border-radius: 10px; padding: 10px; font-size: 11.5px; display: flex; flex-direction: column; gap: 6px; }
    .warn-mini { font-size: 11px; color: #fbbf24; background: rgba(251,191,36,0.1); padding: 8px; border-radius: 8px; }
    .lnk { color: #38bdf8; font-size: 11px; }
    .empty-mini { font-size: 12px; color: #64748b; text-align: center; padding: 20px 10px; }
    .nle-center { display: flex; flex-direction: column; background: #050811; min-width: 0; overflow: hidden; }
    .preview-wrap { flex: 1; display: grid; place-items: center; padding: 12px; min-height: 0; }
    .canvas-frame { position: relative; aspect-ratio: 9 / 16; height: 100%; max-height: 390px; border-radius: 12px; overflow: hidden; border: 1px solid #283554; box-shadow: 0 18px 42px rgba(0,0,0,0.65); }
    .canvas-frame.landscape { aspect-ratio: 16 / 9; width: 100%; height: auto; max-width: 560px; }
    .stage-media { width: 100%; height: 100%; object-fit: cover; display: block; }
    .stage-empty { display: grid; place-items: center; height: 100%; color: #475569; font-size: 12px; }
    .ov-text { position: absolute; left: 8%; right: 8%; text-align: center; background: rgba(5,9,20,0.85); border: 2px solid #ff6b2b; border-radius: 10px; padding: 6px 10px; font-weight: 700; font-size: 12px; }
    .ov-text.top { top: 8%; color: #facc15; }
    .ov-text.bot { bottom: 10%; color: #ffffff; }
    .transport { display: flex; align-items: center; gap: 10px; padding: 8px 14px; background: #0e1424; border-top: 1px solid #1f2a44; }
    .time-read { font-size: 11.5px; color: #38bdf8; min-width: 108px; }
    .scrub { flex: 1; }
    .rgrid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
    .field { display: flex; flex-direction: column; gap: 3px; font-size: 11px; color: #94a3b8; }
    .field input, .field select, .field textarea { background: #141c31; border: 1px solid #283554; color: #f1f5f9; border-radius: 6px; padding: 5px 7px; font-size: 12px; }
    .sec-lbl { font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.05em; color: #ff9248; font-weight: 700; margin-top: 6px; }
    .chk { font-size: 11.5px; display: flex; align-items: center; gap: 6px; color: #cbd5e1; }
    .lic-note { font-size: 11px; color: #2dd4bf; background: rgba(45,212,191,0.08); padding: 6px 8px; border-radius: 6px; }
    .act-row { display: flex; gap: 6px; flex-wrap: wrap; }
    .mt1 { margin-top: 6px; }
    .nle-timeline { height: 225px; background: #0b1020; border-top: 1px solid #1f2a44; display: flex; flex-direction: column; }
    .tl-bar { display: flex; align-items: center; gap: 8px; padding: 7px 12px; border-bottom: 1px solid #1f2a44; font-size: 12px; }
    .tl-scroll { flex: 1; overflow: auto; }
    .tl-track { display: flex; border-bottom: 1px solid #172036; min-height: 28px; }
    .tr-head { width: 155px; flex-shrink: 0; position: sticky; left: 0; z-index: 5; background: #11192d; border-right: 1px solid #1f2a44; padding: 3px 8px; display: flex; justify-content: space-between; align-items: center; font-size: 11px; }
    .tr-name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .tr-btns { display: flex; gap: 2px; }
    .tr-btns button { background: transparent; border: none; cursor: pointer; font-size: 11px; padding: 1px 2px; opacity: 0.9; }
    .tr-btns button.off { opacity: 0.3; }
    .tr-lane { position: relative; background: #080d1a; min-height: 28px; }
    .playhead-line { position: absolute; top: 0; bottom: 0; width: 2px; background: #ff6b2b; z-index: 4; pointer-events: none; }
    .clip-blk { position: absolute; top: 3px; bottom: 3px; border-radius: 5px; padding: 0 6px; display: flex; align-items: center; justify-content: space-between; font-size: 10.5px; cursor: pointer; overflow: hidden; white-space: nowrap; border: 1px solid rgba(255,255,255,0.22); }
    .clip-blk.video_main { background: #1d4ed8; }
    .clip-blk.video_broll { background: #0f766e; }
    .clip-blk.overlay_text { background: #b45309; }
    .clip-blk.caption { background: #6d28d9; }
    .clip-blk.audio_dialogue { background: #047857; }
    .clip-blk.audio_music { background: #be123c; }
    .clip-blk.audio_sfx { background: #a16207; }
    .clip-blk.sel { outline: 2px solid #facc15; z-index: 3; }
    .clip-lbl { overflow: hidden; text-overflow: ellipsis; font-weight: 600; }
    .clip-dur { font-size: 9.5px; opacity: 0.85; margin-left: 4px; }
  `]
})
export class StudioEditorComponent implements OnInit, OnDestroy {
  private http = inject(HttpClient);
  private toast = inject(ToastService);
  @ViewChild('stageVideo') stageVideo?: ElementRef<HTMLVideoElement>;
  Math = Math;

  leftTab = signal<'media' | 'stock' | 'text' | 'ai'>('media');
  projects = signal<any[]>([]);
  project = signal<any | null>(null);
  scripts = signal<any[]>([]);
  mediaAssets = signal<any[]>([]);
  providerStatus = signal<any | null>(null);
  selectedClip = signal<any | null>(null);
  playhead = signal(0);
  playing = signal(false);
  busy = signal(false);
  exportUrl = signal<string | null>(null);
  showExported = signal(false);

  seedScriptId: number | null = null;
  pxPerSec = 32;
  stockProvider = 'pexels';
  stockQuery = 'software developer office';
  stockResults = signal<any[]>([]);
  stockMsg = signal('');
  newText = '';
  newTextKind = 'overlay_text';
  private playTimer: any = null;

  ngOnInit() {
    this.http.get<any[]>('/api/scripts').subscribe((s) => {
      this.scripts.set(s);
      if (s.length) {
        const fri = s.find((x) => (x.title || '').toLowerCase().includes('friday'));
        this.seedScriptId = (fri || s[0]).id;
      }
    });
    this.http.get<any[]>('/api/editor/media').subscribe((r) => this.mediaAssets.set(r));
    this.http.get<any>('/api/editor/providers/status').subscribe((r) => this.providerStatus.set(r));
    this.loadProjects(true);
  }

  ngOnDestroy() {
    this.stopPlay();
  }

  loadProjects(autoSelect = false) {
    this.http.get<any[]>('/api/editor/projects').subscribe((rows) => {
      this.projects.set(rows);
      if (autoSelect && rows.length && !this.project()) {
        this.selectProject(rows[0].id);
      }
    });
  }

  selectProject(id: number) {
    if (!id) return;
    this.http.get<any>(`/api/editor/projects/${id}`).subscribe((p) => {
      this.project.set(p);
      this.selectedClip.set(null);
      this.playhead.set(0);
      this.exportUrl.set(p.last_video_id ? `/api/media/stream/videos/${p.last_video_id}/${p.export_preset}.mp4` : null);
    });
  }

  newBlankProject() {
    this.http.post<any>('/api/editor/projects', { title: 'New Axisora Short', aspect_ratio: '9:16', fps: 30 }).subscribe((p) => {
      this.project.set(p);
      this.loadProjects();
      this.toast.show(`Created Studio Project #${p.id}`, 'success');
    });
  }

  createFromScript() {
    if (!this.seedScriptId) return;
    this.busy.set(true);
    this.http.post<any>(`/api/editor/projects/from-script/${this.seedScriptId}`, {}).subscribe({
      next: (p) => {
        this.busy.set(false);
        this.project.set(p);
        this.loadProjects();
        this.toast.show(`Loaded Script #${this.seedScriptId} into Multi-Track Timeline!`, 'success');
      },
      error: (err) => {
        this.busy.set(false);
        this.toast.show(err?.error?.detail || 'Failed to load script', 'error');
      },
    });
  }

  patchProject(body: any) {
    const p = this.project();
    if (!p) return;
    this.http.patch<any>(`/api/editor/projects/${p.id}`, body).subscribe((u) => this.project.set(u));
  }

  undo() {
    const p = this.project();
    if (!p) return;
    this.http.post<any>(`/api/editor/projects/${p.id}/undo`, {}).subscribe((u) => { this.project.set(u); this.selectedClip.set(null); });
  }

  redo() {
    const p = this.project();
    if (!p) return;
    this.http.post<any>(`/api/editor/projects/${p.id}/redo`, {}).subscribe((u) => { this.project.set(u); this.selectedClip.set(null); });
  }

  pickClip(cl: any) {
    const copy = JSON.parse(JSON.stringify(cl));
    copy.effect_config = copy.effect_config || { exposure: 0, contrast: 1, saturation: 1, temperature: 0, blur: 0, vignette: false };
    this.selectedClip.set(copy);
    this.playhead.set(cl.start_time_sec);
  }

  saveClip(cl: any) {
    this.http.patch<any>(`/api/editor/clips/${cl.id}`, {
      label: cl.label, start_time_sec: +cl.start_time_sec, duration_sec: +cl.duration_sec,
      trim_in_sec: +cl.trim_in_sec, scale: +cl.scale, opacity: +cl.opacity, volume: +cl.volume,
      fade_in_sec: +cl.fade_in_sec, fade_out_sec: +cl.fade_out_sec,
      transition_in: cl.transition_in, effect_config: cl.effect_config, text_content: cl.text_content,
    }).subscribe((u) => { this.project.set(u); this.toast.show('Clip updated (Undo ready)', 'success'); });
  }

  splitSelected() {
    const cl = this.selectedClip();
    if (!cl) return;
    this.http.post<any>(`/api/editor/clips/${cl.id}/split`, { at_time_sec: this.playhead() }).subscribe({
      next: (u) => { this.project.set(u); this.toast.show('Clip split at playhead', 'success'); },
      error: (err) => this.toast.show(err?.error?.detail || 'Move playhead inside the clip to split', 'error'),
    });
  }

  dupSelected() {
    const cl = this.selectedClip();
    if (!cl) return;
    this.http.post<any>(`/api/editor/clips/${cl.id}/duplicate`, {}).subscribe((u) => { this.project.set(u); this.toast.show('Clip duplicated', 'success'); });
  }

  delSelected() {
    const cl = this.selectedClip();
    if (!cl) return;
    this.http.delete<any>(`/api/editor/clips/${cl.id}`).subscribe((u) => { this.project.set(u); this.selectedClip.set(null); this.toast.show('Clip deleted', 'info'); });
  }

  toggleTrack(tr: any, field: string) {
    this.http.patch<any>(`/api/editor/tracks/${tr.id}`, { [field]: !tr[field] }).subscribe((u) => this.project.set(u));
  }

  uploadAsset(event: Event) {
    const f = (event.target as HTMLInputElement).files?.[0];
    if (!f) return;
    const fd = new FormData();
    fd.append('file', f);
    this.http.post<any>('/api/editor/media/upload', fd).subscribe({
      next: () => {
        this.http.get<any[]>('/api/editor/media').subscribe((r) => this.mediaAssets.set(r));
        this.toast.show('Uploaded to Media Library', 'success');
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Upload failed', 'error'),
    });
  }

  addAssetToTimeline(a: any) {
    const p = this.project();
    if (!p) {
      // Auto-create a project so users are never blocked from adding an uploaded clip!
      this.http.post<any>('/api/editor/projects', { title: `${a.title || 'Axisora Edit'}`, aspect_ratio: '9:16', fps: 30 }).subscribe({
        next: (created) => {
          this.project.set(created);
          this.loadProjects();
          this.attachAssetToProject(created, a);
        },
        error: (err) => this.toast.show(err?.error?.detail || 'Could not create project', 'error'),
      });
      return;
    }
    this.attachAssetToProject(p, a);
  }

  private attachAssetToProject(p: any, a: any) {
    let tr: any = null;
    if (a.media_kind === 'audio') {
      tr = (p.tracks || []).find((t: any) => t.track_type === 'audio_music' && !t.is_locked) || p.tracks?.[0];
    } else {
      const mainTr = (p.tracks || []).find((t: any) => t.track_type === 'video_main' && !t.is_locked);
      const brollTr = (p.tracks || []).find((t: any) => t.track_type === 'video_broll' && !t.is_locked);
      // Put uploaded videos directly onto Main Video when Main Video is empty (so playback works right away!)
      tr = (mainTr && !(mainTr.clips || []).length) ? mainTr : (brollTr || mainTr || p.tracks?.[0]);
    }
    if (!tr) {
      this.toast.show('Unlock a track before adding clips.', 'warning');
      return;
    }
    this.http.post<any>(`/api/editor/projects/${p.id}/clips`, {
      track_id: tr.id, media_asset_id: a.id, label: a.title, media_type: a.media_kind,
      start_time_sec: this.playhead(), duration_sec: a.duration_sec || 4.0,
    }).subscribe({
      next: (u) => {
        this.project.set(u);
        this.showExported.set(false);
        this.toast.show(`Added '${a.title}' to ${tr.name}!`, 'success');
        setTimeout(() => {
          const vc = this.activeVideoClip();
          if (vc) this.syncStageVideoTime(vc);
        }, 120);
      },
      error: (err) => this.toast.show(err?.error?.detail || 'Could not add clip to track', 'error'),
    });
  }

  searchStock() {
    const orient = this.project()?.aspect_ratio === '16:9' ? 'landscape' : 'portrait';
    this.http.get<any>(`/api/editor/stock/search?provider=${this.stockProvider}&query=${encodeURIComponent(this.stockQuery)}&orientation=${orient}`).subscribe((res) => {
      this.stockResults.set(res.results || []);
      this.stockMsg.set(res.configured ? '' : (res.message || 'API key needed.'));
    });
  }

  importStock(r: any) {
    this.http.post<any>('/api/editor/stock/import', r).subscribe(() => {
      this.http.get<any[]>('/api/editor/media').subscribe((m) => this.mediaAssets.set(m));
      this.leftTab.set('media');
      this.toast.show('Imported licensed stock clip into Media Library!', 'success');
    });
  }

  addTextClip() {
    const p = this.project();
    if (!p || !this.newText.trim()) return;
    const tr = (p.tracks || []).find((t: any) => t.track_type === this.newTextKind);
    if (!tr) return;
    this.http.post<any>(`/api/editor/projects/${p.id}/clips`, {
      track_id: tr.id, label: this.newText.slice(0, 28),
      media_type: this.newTextKind === 'caption' ? 'caption' : 'text',
      start_time_sec: this.playhead(), duration_sec: 3.5, text_content: this.newText.trim(),
    }).subscribe((u) => { this.project.set(u); this.newText = ''; this.toast.show('Added text overlay', 'success'); });
  }

  exportMp4() {
    const p = this.project();
    if (!p) return;
    this.busy.set(true);
    this.http.post<any>(`/api/editor/projects/${p.id}/export`, {}).subscribe({
      next: (res) => {
        this.busy.set(false);
        this.exportUrl.set(res.video_url);
        this.showExported.set(true);
        this.selectProject(p.id);
        this.toast.show(`Exported Video #${res.video_id} (${res.duration_sec}s, QA ${res.qa_score}/100)!`, 'success');
      },
      error: (err) => {
        this.busy.set(false);
        this.toast.show(err?.error?.detail || 'Export failed', 'error');
      },
    });
  }

  activeVideoClip(): any | null {
    const p = this.project();
    if (!p) return null;
    const t = this.playhead();
    for (const ttype of ['video_broll', 'video_main']) {
      const tr = (p.tracks || []).find((x: any) => x.track_type === ttype && x.is_visible);
      const hit = (tr?.clips || []).find((c: any) => t >= c.start_time_sec && t <= c.start_time_sec + c.duration_sec);
      if (hit) return hit;
    }
    return null;
  }

  activeOverlay(ttype: string): any | null {
    const p = this.project();
    if (!p) return null;
    const t = this.playhead();
    const tr = (p.tracks || []).find((x: any) => x.track_type === ttype && x.is_visible);
    return (tr?.clips || []).find((c: any) => t >= c.start_time_sec && t <= c.start_time_sec + c.duration_sec) || null;
  }

  clipCssFilter(cl: any): string {
    const fx = cl.effect_config || {};
    const b = 1 + (fx.exposure || 0);
    return `brightness(${b}) contrast(${fx.contrast || 1}) saturate(${fx.saturation ?? 1}) blur(${fx.blur || 0}px)`;
  }

  syncStageVideoTime(vc: any) {
    const el = this.stageVideo?.nativeElement;
    if (!el || !vc) return;
    const offset = Math.max(0, this.playhead() - (vc.start_time_sec || 0) + (vc.trim_in_sec || 0));
    if (Math.abs(el.currentTime - offset) > 0.35) {
      try { el.currentTime = offset; } catch {}
    }
  }

  onStageVideoTime(vc: any) {
    const el = this.stageVideo?.nativeElement;
    if (!el || !vc || !this.playing()) return;
    const nextPos = (vc.start_time_sec || 0) + Math.max(0, el.currentTime - (vc.trim_in_sec || 0));
    if (Math.abs(nextPos - this.playhead()) > 0.08) this.playhead.set(nextPos);
  }

  togglePlay() {
    if (this.playing()) { this.stopPlay(); return; }
    this.playing.set(true);
    const el = this.stageVideo?.nativeElement;
    if (el) {
      const vc = this.activeVideoClip();
      if (vc) this.syncStageVideoTime(vc);
      el.muted = false;
      el.play().catch(() => { el.muted = true; el.play().catch(() => {}); });
    }
    this.playTimer = setInterval(() => {
      const p = this.project();
      if (!p) return;
      const vEl = this.stageVideo?.nativeElement;
      if (vEl && !vEl.paused) {
        const vc = this.activeVideoClip();
        if (vc) this.onStageVideoTime(vc);
        if (this.playhead() >= (p.duration_sec || 10)) { this.playhead.set(0); this.stopPlay(); }
        return;
      }
      const nxt = this.playhead() + 0.1;
      if (nxt >= (p.duration_sec || 10)) { this.playhead.set(0); this.stopPlay(); }
      else this.playhead.set(nxt);
    }, 100);
  }

  stopPlay() {
    this.playing.set(false);
    const el = this.stageVideo?.nativeElement;
    if (el) { try { el.pause(); } catch {} }
    if (this.playTimer) { clearInterval(this.playTimer); this.playTimer = null; }
  }

  fmtTime(sec: number): string {
    const s = Math.max(0, sec || 0);
    const m = Math.floor(s / 60);
    const r = (s - m * 60).toFixed(1).padStart(4, '0');
    return `${String(m).padStart(2, '0')}:${r}`;
  }
}
