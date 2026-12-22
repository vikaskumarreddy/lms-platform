import { HttpClient, HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { BehaviorSubject, catchError, filter, switchMap, take, tap, throwError } from 'rxjs';

export interface UserInfo {
  id: number;
  email: string;
  full_name: string;
  role: string;
  permissions: string[];
}

const TOKEN_KEY = 'axisora_access_token';
const REFRESH_KEY = 'axisora_refresh_token';
const USER_KEY = 'axisora_user';

let isRefreshing = false;
const refreshSubject = new BehaviorSubject<string | null>(null);

@Injectable({ providedIn: 'root' })
export class AuthService {
  private http = inject(HttpClient);
  private router = inject(Router);

  currentUser = signal<UserInfo | null>(this.loadStoredUser());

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

  login(email: string, password: string) {
    return this.http
      .post<{ access_token: string; refresh_token: string; user: UserInfo }>('/api/auth/login', { email, password })
      .pipe(
        tap((res) => {
          localStorage.setItem(TOKEN_KEY, res.access_token);
          localStorage.setItem(REFRESH_KEY, res.refresh_token);
          localStorage.setItem(USER_KEY, JSON.stringify(res.user));
          this.currentUser.set(res.user);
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
    this.currentUser.set(null);
    this.router.navigate(['/login']);
  }
}

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const token = localStorage.getItem(TOKEN_KEY);
  const isAuthCall = req.url.startsWith('/api/auth/login') || req.url.startsWith('/api/auth/refresh');

  const authReq = token && req.url.startsWith('/api') && !isAuthCall
    ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } })
    : req;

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
