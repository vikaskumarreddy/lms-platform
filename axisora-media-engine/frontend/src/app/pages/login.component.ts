import { Component, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../core/auth.service';
import { ToastService } from '../core/toast.service';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="login-wrap">
      <section class="hero">
        <div class="hero-inner">
          <div class="brand-lockup">
            <img src="assets/axisora_logo.jpg" alt="Axisora Forge" class="brand-logo" />
            <div>
              <div class="b-name">AXISORA FORGE</div>
              <div class="b-tag">Learn. Build. Laugh. Grow.</div>
            </div>
          </div>
          <h1>Autonomous AI<br/>Media Production<br/><span class="grad">Engine</span></h1>
          <p class="hero-copy">
            Research trending technology, craft original Telugu-English &amp; English scripts,
            synthesize expressive Indian voices, render 9:16 &amp; 16:9 videos with FFmpeg,
            enforce mandatory QA, and publish to YouTube &amp; Instagram — all under a hard
            <strong>₹1,000/month</strong> AI budget.
          </p>
          <div class="pill-grid">
            <span class="badge badge-brand">Developer Comedy</span>
            <span class="badge badge-info">How Tech Works</span>
            <span class="badge badge-violet">Tech Trends</span>
            <span class="badge badge-success">Career &amp; Placement</span>
          </div>
        </div>
      </section>

      <section class="form-pane">
        <div class="login-card">
          <h2>Sign in to Studio</h2>
          <p class="text-muted mt-1">Use your Axisora Forge administrator or editor account.</p>

          <form (ngSubmit)="submit()" class="mt-3 form-stack">
            <div class="field">
              <label>Email</label>
              <input type="email" [(ngModel)]="email" name="email" placeholder="admin@axisoraforge.in" required autocomplete="username" />
            </div>
            <div class="field">
              <label>Password</label>
              <input type="password" [(ngModel)]="password" name="password" placeholder="Enter your password" required autocomplete="current-password" />
            </div>
            <div class="alert-box danger" *ngIf="error()">{{ error() }}</div>
            <button type="submit" class="btn btn-primary btn-full" [disabled]="loading()">
              {{ loading() ? 'Signing in...' : 'Open Media Engine' }}
            </button>
          </form>

          <div class="security-note mt-3">
            Protected by bcrypt hashing, JWT RBAC, Redis rate limiting, and encrypted OAuth token storage.
          </div>
        </div>
      </section>
    </div>
  `,
  styles: [`
    .login-wrap { display: grid; grid-template-columns: 1.15fr 0.85fr; min-height: 100vh; background: var(--bg); }
    .hero {
      padding: 60px; display: flex; align-items: center;
      background:
        radial-gradient(circle at 20% 25%, rgba(255,107,43,0.18), transparent 45%),
        radial-gradient(circle at 80% 75%, rgba(34,211,238,0.14), transparent 48%),
        linear-gradient(145deg, #070b14, #11192e);
      border-right: 1px solid var(--border);
    }
    .hero-inner { max-width: 560px; }
    .brand-lockup { display: flex; align-items: center; gap: 14px; margin-bottom: 36px; }
    .brand-logo { width: 52px; height: 52px; border-radius: 14px; object-fit: cover; border: 2px solid rgba(255,107,43,0.6); }
    .b-name { font-family: 'Space Grotesk', sans-serif; font-size: 20px; font-weight: 700; letter-spacing: 0.06em; color: #fff; }
    .b-tag { font-size: 13px; color: #ff9248; font-weight: 600; }
    h1 { font-size: 48px; line-height: 1.08; color: #fff; }
    .grad { background: linear-gradient(120deg, #ff6b2b, #22d3ee); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
    .hero-copy { margin-top: 22px; color: #cbd5e1; font-size: 15px; line-height: 1.65; }
    .pill-grid { margin-top: 28px; display: flex; gap: 8px; flex-wrap: wrap; }
    .form-pane { display: grid; place-items: center; padding: 32px; }
    .login-card { width: 100%; max-width: 410px; background: var(--surface); border: 1px solid var(--border); border-radius: 20px; padding: 34px; box-shadow: var(--shadow); }
    h2 { font-size: 24px; }
    .form-stack { display: flex; flex-direction: column; gap: 16px; }
    .btn-full { width: 100%; padding: 12px; font-size: 14px; }
    .security-note { font-size: 11.5px; color: var(--text-faint); text-align: center; line-height: 1.5; }
    @media (max-width: 900px) { .login-wrap { grid-template-columns: 1fr; } .hero { display: none; } }
  `]
})
export class LoginComponent {
  private auth = inject(AuthService);
  private router = inject(Router);
  private toast = inject(ToastService);

  email = '';
  password = '';
  loading = signal(false);
  error = signal('');

  submit() {
    this.error.set('');
    this.loading.set(true);
    this.auth.login(this.email, this.password).subscribe({
      next: () => {
        this.loading.set(false);
        this.toast.show('Welcome to Axisora Forge Media Engine!', 'success');
        this.router.navigate(['/']);
      },
      error: (err) => {
        this.loading.set(false);
        this.error.set(err?.error?.detail || 'Login failed. Verify credentials.');
      }
    });
  }
}
