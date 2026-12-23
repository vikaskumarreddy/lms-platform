import { HttpClient, HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { BehaviorSubject, catchError, filter, switchMap, take, tap, throwError } from 'rxjs';

export interface AccountInfo {
  id: number;
  slug: string;
  name: string;
  handle: string;
  tagline: string;
  accent_color: string;
  is_default: boolean;
  youtube_connected?: boolean;
  youtube_name?: string | null;
  instagram_connected?: boolean;
  instagram_name?: string | null;
  videos_count?: number;
  scripts_count?: number;
  topics_count?: number;
  series_count?: number;
}

export interface UserInfo {
  id: number;
  email: string;
  full_name: string;
  role: string;
  permissions: string[];
  accounts?: AccountInfo[];
  default_account_id?: number | null;
}

const TOKEN_KEY = 'axisora_access_token';
const REFRESH_KEY = 'axisora_refresh_token';
const USER_KEY = 'axisora_user';
const ACCOUNT_ID_KEY = 'axisora_active_account_id';

let isRefreshing = false;
const refreshSubject = new BehaviorSubject<string | null>(null);

@Injectable({ providedIn: 'root' })
export class AuthService {
  private http = inject(HttpClient);
  private router = inject(Router);

  currentUser = signal<UserInfo | null>(this.loadStoredUser());
  accounts = signal<AccountInfo[]>([]);
  activeAccount = signal<AccountInfo | null>(null);

  private loadStoredUser(): UserInfo | null {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  getToken(): string | null {
    return localStorage.getItem(TOKEN_KEY);
  }

  getRefreshToken(): string | null {
    return localStorage.getItem(REFRESH_KEY);
  }

  isAuthenticated(): boolean {
    return !!(this.getToken() || this.getRefreshToken());
  }

  getActiveAccountId(): string | null {
    return localStorage.getItem(ACCOUNT_ID_KEY);
  }

  private setSessionAccounts(accts: AccountInfo[], preferredId?: number | null) {
    this.accounts.set(accts || []);
    const storedId = Number(localStorage.getItem(ACCOUNT_ID_KEY) || 0);
    const chosen =
      (accts || []).find((a) => a.id === storedId) ||
      (accts || []).find((a) => a.id === preferredId) ||
      (accts || []).find((a) => a.is_default) ||
      (accts || [])[0] ||
      null;
    this.activeAccount.set(chosen);
    if (chosen) {
      localStorage.setItem(ACCOUNT_ID_KEY, String(chosen.id));
    }
  }

  loadAccounts() {
    if (!this.isAuthenticated()) return;
    this.http.get<AccountInfo[]>('/api/accounts').subscribe({
      next: (accts) => this.setSessionAccounts(accts),
      error: () => {},
    });
  }

  switchAccount(accountId: number) {
    const found = this.accounts().find((a) => a.id === accountId);
    if (!found) return;
    localStorage.setItem(ACCOUNT_ID_KEY, String(found.id));
    this.activeAccount.set(found);
    // Clean reload guarantees EVERY component, chart, video & publishing table shows ONLY this account!
    window.location.reload();
  }

  createAccount(payload: { name: string; handle?: string; tagline?: string; accent_color?: string; seed_defaults?: boolean }) {
    return this.http.post<AccountInfo>('/api/accounts', payload).pipe(
      tap((acct) => {
        localStorage.setItem(ACCOUNT_ID_KEY, String(acct.id));
        this.accounts.set([...this.accounts(), acct]);
        this.activeAccount.set(acct);
      })
    );
  }

  login(email: string, password: string) {
    return this.http
      .post<{ access_token: string; refresh_token: string; user: UserInfo }>('/api/auth/login', { email, password })
      .pipe(
        tap((res) => {
          localStorage.setItem(TOKEN_KEY, res.access_token);
          localStorage.setItem(REFRESH_KEY, res.refresh_token);
          localStorage.setItem(USER_KEY, JSON.stringify(res.user));
          localStorage.removeItem(ACCOUNT_ID_KEY);
          this.currentUser.set(res.user);
          if (res.user.accounts) {
            this.setSessionAccounts(res.user.accounts, res.user.default_account_id);
          }
        })
      );
  }

  register(payload: { email: string; full_name: string; password: string; channel_name?: string }) {
    return this.http
      .post<{ access_token: string; refresh_token: string; user: UserInfo }>('/api/auth/register', payload)
      .pipe(
        tap((res) => {
          localStorage.setItem(TOKEN_KEY, res.access_token);
          localStorage.setItem(REFRESH_KEY, res.refresh_token);
          localStorage.setItem(USER_KEY, JSON.stringify(res.user));
          localStorage.removeItem(ACCOUNT_ID_KEY);
          this.currentUser.set(res.user);
          if (res.user.accounts) {
            this.setSessionAccounts(res.user.accounts, res.user.default_account_id);
          }
        })
      );
  }

  refreshAccessToken() {
    const refresh_token = this.getRefreshToken();
    return this.http
      .post<{ access_token: string; refresh_token: string }>('/api/auth/refresh', { refresh_token })
      .pipe(
        tap((res) => {
          localStorage.setItem(TOKEN_KEY, res.access_token);
          if (res.refresh_token) {
            localStorage.setItem(REFRESH_KEY, res.refresh_token);
          }
        })
      );
  }

  logout() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_KEY);
    localStorage.removeItem(USER_KEY);
    localStorage.removeItem(ACCOUNT_ID_KEY);
    this.currentUser.set(null);
    this.accounts.set([]);
    this.activeAccount.set(null);
    this.router.navigate(['/login']);
  }
}

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const token = localStorage.getItem(TOKEN_KEY);
  const accountId = localStorage.getItem(ACCOUNT_ID_KEY);
  const isAuthCall = req.url.startsWith('/api/auth/login') || req.url.startsWith('/api/auth/refresh') || req.url.startsWith('/api/auth/register');

  const hdrs: Record<string, string> = {};
  if (token && req.url.startsWith('/api') && !isAuthCall) {
    hdrs['Authorization'] = `Bearer ${token}`;
  }
  if (accountId && req.url.startsWith('/api') && !isAuthCall) {
    hdrs['X-Account-Id'] = accountId;
  }
  const authReq = Object.keys(hdrs).length ? req.clone({ setHeaders: hdrs }) : req;

  return next(authReq).pipe(
    catchError((err: HttpErrorResponse) => {
      if (err.status !== 401 || !req.url.startsWith('/api') || isAuthCall) {
        return throwError(() => err);
      }
      const refreshToken = auth.getRefreshToken();
      if (!refreshToken) {
        auth.logout();
        return throwError(() => err);
      }
      if (!isRefreshing) {
        isRefreshing = true;
        refreshSubject.next(null);
        return auth.refreshAccessToken().pipe(
          switchMap((res) => {
            isRefreshing = false;
            refreshSubject.next(res.access_token);
            return next(req.clone({ setHeaders: { Authorization: `Bearer ${res.access_token}` } }));
          }),
          catchError((refreshErr) => {
            isRefreshing = false;
            refreshSubject.next(null);
            auth.logout();
            return throwError(() => refreshErr);
          })
        );
      }
      return refreshSubject.pipe(
        filter((tok): tok is string => tok !== null),
        take(1),
        switchMap((tok) => next(req.clone({ setHeaders: { Authorization: `Bearer ${tok}` } })))
      );
    })
  );
};

export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (auth.isAuthenticated()) {
    return true;
  }
  return router.createUrlTree(['/login']);
};
