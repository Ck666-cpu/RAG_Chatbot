import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { ApiService } from './api.service';
import { Role, User } from './models';

const TOKEN_KEY = 'crag.token';
const USER_KEY = 'crag.user';

function read<T>(key: string): T | null {
  try {
    const raw = sessionStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

/** Holds the session token. sessionStorage: survives reloads, cleared when the tab closes. */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private api = inject(ApiService);
  private router = inject(Router);

  readonly token = signal<string | null>(read<string>(TOKEN_KEY));
  readonly user = signal<User | null>(read<User>(USER_KEY));
  readonly isLoggedIn = computed(() => !!this.token() && !!this.user());
  readonly role = computed<Role | null>(() => this.user()?.role ?? null);

  async login(username: string, password: string): Promise<void> {
    const res = await this.api.login(username, password);
    this.store(res.access_token, res.user);
  }

  async logout(): Promise<void> {
    try {
      if (this.token()) await this.api.logout();
    } catch {
      /* token already invalid: clear locally anyway */
    }
    this.clear();
    await this.router.navigate(['/login']);
  }

  /** Called by the interceptor on a 401. */
  expire(): void {
    this.clear();
    this.router.navigate(['/login'], { queryParams: { expired: 1 } });
  }

  hasRole(...roles: Role[]): boolean {
    const r = this.role();
    return !!r && roles.includes(r);
  }

  private store(token: string, user: User) {
    this.token.set(token);
    this.user.set(user);
    try {
      sessionStorage.setItem(TOKEN_KEY, JSON.stringify(token));
      sessionStorage.setItem(USER_KEY, JSON.stringify(user));
    } catch { /* storage disabled: keep in memory */ }
  }

  private clear() {
    this.token.set(null);
    this.user.set(null);
    try {
      sessionStorage.removeItem(TOKEN_KEY);
      sessionStorage.removeItem(USER_KEY);
    } catch { /* ignore */ }
  }
}
