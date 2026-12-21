import { HttpClient } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-characters',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page-header">
      <div>
        <h1 class="page-title">Characters, Backgrounds &amp; Voice Lab</h1>
        <p class="page-desc">Consistent original Axisora Forge SVG characters, reusable vector sets, and Indian English / Telugu voice synthesis preview.</p>
      </div>
      <div class="btn-row">
        <span class="text-faint" style="font-size: 12px">Preview expression:</span>
        <select [(ngModel)]="previewExpr" style="width: 150px">
          <option *ngFor="let e of expressions" [value]="e">{{ e }}</option>
        </select>
      </div>
    </div>

    <div class="tabs">
      <button class="tab" [class.active]="tab() === 'characters'" (click)="tab.set('characters')">Characters ({{ characters().length }})</button>
      <button class="tab" [class.active]="tab() === 'backgrounds'" (click)="tab.set('backgrounds')">Backgrounds ({{ backgrounds().length }})</button>
      <button class="tab" [class.active]="tab() === 'voices'" (click)="tab.set('voices')">Voice Profiles ({{ voices().length }})</button>
    </div>

    <div class="char-grid" *ngIf="tab() === 'characters'">
      <div class="card char-card" *ngFor="let c of characters()">
        <div class="char-stage">
          <img [src]="'/api/characters/' + c.slug + '/svg?expression=' + previewExpr + '&size=220'" [alt]="c.name" />
        </div>
        <h3>{{ c.name }}</h3>
        <p class="text-muted" style="font-size: 12.5px; margin: 4px 0">{{ c.description }}</p>
        <div class="btn-row mt-1">
          <span class="badge badge-brand mono">{{ c.slug }}</span>
          <span class="badge badge-info">{{ c.voice_name || 'Default voice' }}</span>
        </div>
      </div>
    </div>

    <div class="bg-grid" *ngIf="tab() === 'backgrounds'">
      <div class="card" *ngFor="let b of backgrounds()">
        <img [src]="'/api/characters/backgrounds/' + b.slug + '/svg?width=360&height=220'" class="bg-preview" [alt]="b.name" />
        <h3 class="mt-2">{{ b.name }}</h3>
        <p class="text-muted" style="font-size: 12.5px; margin: 4px 0 0">{{ b.description }}</p>
        <span class="badge badge-violet mono mt-1">{{ b.slug }}</span>
      </div>
    </div>

    <div *ngIf="tab() === 'voices'">
      <div class="card mb-3">
        <div class="card-title mb-2">Live Voice Synthesis Preview</div>
        <div class="grid grid-3">
          <div class="field">
            <label>Voice Profile</label>
            <select [(ngModel)]="previewVoiceId">
              <option *ngFor="let v of voices()" [ngValue]="v.id">{{ v.name }}</option>
            </select>
          </div>
          <div class="field">
            <label>Speed Rate</label>
            <select [(ngModel)]="previewRate">
              <option value="-10%">Slow (-10%)</option>
              <option value="+0%">Normal (+0%)</option>
              <option value="+4%">Conversational (+4%)</option>
              <option value="+10%">Energetic (+10%)</option>
            </select>
          </div>
          <div class="field">
            <label>Pitch</label>
            <select [(ngModel)]="previewPitch">
              <option value="-12Hz">Deep / Compiler (-12Hz)</option>
              <option value="-4Hz">Slightly Low (-4Hz)</option>
              <option value="+0Hz">Neutral (+0Hz)</option>
              <option value="+4Hz">Upbeat (+4Hz)</option>
            </select>
          </div>
        </div>
        <div class="field mt-2">
          <label>Dialogue / Pronunciation Test Text</label>
          <textarea [(ngModel)]="previewText" placeholder="Namaskaram! Welcome to Axisora Forge. Learn, Build, Laugh, Grow!"></textarea>
        </div>
        <div class="btn-row mt-2">
          <button class="btn btn-primary" (click)="synthesizePreview()" [disabled]="synthesizing()">
            {{ synthesizing() ? 'Synthesizing...' : '♪ Generate & Preview Audio' }}
          </button>
          <audio *ngIf="previewUrl()" [src]="previewUrl()" controls style="height: 38px"></audio>
          <span class="text-faint mono" *ngIf="previewMeta()">{{ previewMeta() }}</span>
        </div>
      </div>

      <div class="grid grid-2">
        <div class="card" *ngFor="let v of voices()">
          <div class="card-header">
            <div>
              <div class="card-title">{{ v.name }}</div>
              <div class="card-subtitle mono">{{ v.provider }} • {{ v.voice_id }} • {{ v.language }}</div>
            </div>
            <span class="badge badge-success" *ngIf="v.consent_verified">Ready</span>
          </div>
          <p class="text-muted" style="font-size: 12.5px; margin: 0">{{ v.style_notes }}</p>
          <div class="btn-row mt-2">
            <span class="badge">Rate: {{ v.speaking_rate }}</span>
            <span class="badge">Pitch: {{ v.pitch }}</span>
          </div>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .char-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(245px, 1fr)); gap: 16px; }
    .char-card { display: flex; flex-direction: column; gap: 6px; }
    .char-stage { height: 220px; border-radius: 12px; display: grid; place-items: center; background: radial-gradient(circle, rgba(255,107,43,0.12), rgba(15,23,42,0.5)); border: 1px solid var(--border); overflow: hidden; }
    .char-stage img { max-height: 205px; }
    .bg-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 16px; }
    .bg-preview { width: 100%; height: 185px; object-fit: cover; border-radius: 10px; border: 1px solid var(--border); }
  `]
})
export class CharactersComponent implements OnInit {
  private http = inject(HttpClient);
  private toast = inject(ToastService);

  tab = signal<'characters' | 'backgrounds' | 'voices'>('characters');
  characters = signal<any[]>([]);
  backgrounds = signal<any[]>([]);
  voices = signal<any[]>([]);
  previewExpr = 'happy';
  expressions = ['neutral', 'happy', 'shocked', 'angry', 'thinking', 'confused', 'proud', 'panic'];

  previewVoiceId: number | null = null;
  previewRate = '+4%';
  previewPitch = '+0Hz';
  previewText = 'Namaskaram! Welcome to Axisora Forge. Production lo Friday bug vaste situation ento telusa? Learn, Build, Laugh, Grow!';
  synthesizing = signal(false);
  previewUrl = signal<string | null>(null);
  previewMeta = signal('');

  ngOnInit() {
    this.http.get<any[]>('/api/characters').subscribe((r) => this.characters.set(r));
    this.http.get<any[]>('/api/characters/backgrounds/list').subscribe((r) => this.backgrounds.set(r));
    this.http.get<any[]>('/api/voices').subscribe((r) => {
      this.voices.set(r);
      if (r.length) this.previewVoiceId = r[0].id;
    });
  }

  synthesizePreview() {
    if (!this.previewVoiceId) return;
    this.synthesizing.set(true);
    this.http.post<any>('/api/voices/preview', {
      voice_profile_id: this.previewVoiceId,
      text: this.previewText,
      speaking_rate: this.previewRate,
      pitch: this.previewPitch,
    }).subscribe({
      next: (res) => {
        this.synthesizing.set(false);
        this.previewUrl.set(res.audio_url);
        this.previewMeta.set(`${res.duration_sec}s via ${res.provider_used}`);
        this.toast.show('Voice preview generated!', 'success');
      },
      error: () => {
        this.synthesizing.set(false);
        this.toast.show('Voice synthesis failed', 'error');
      }
    });
  }
}
