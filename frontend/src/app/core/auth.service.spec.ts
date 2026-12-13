import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { ApiService } from './api.service';
import { AuthService } from './auth.service';
import { User } from './models';

describe('AuthService', () => {
  const user: User = { username: 'demo', role: 'staff', name: 'Demo User', email: 'demo@example.com', created_at: '2026-01-01' };
  let api: jasmine.SpyObj<ApiService>;

  beforeEach(() => {
    sessionStorage.clear();
    api = jasmine.createSpyObj<ApiService>('ApiService', ['login', 'logout']);
    TestBed.configureTestingModule({ providers: [provideRouter([]), { provide: ApiService, useValue: api }] });
    spyOn(TestBed.inject(Router), 'navigate').and.resolveTo(true);
  });

  it('stores the session on login and exposes the role', async () => {
    api.login.and.resolveTo({ access_token: 't1', user });
    const auth = TestBed.inject(AuthService);
    await auth.login('demo', 'pw');
    expect(auth.isLoggedIn()).toBeTrue();
    expect(auth.hasRole('staff')).toBeTrue();
    expect(auth.hasRole('admin', 'master')).toBeFalse();
    expect(JSON.parse(sessionStorage.getItem('crag.token')!)).toBe('t1');
  });

  it('clears the session on logout even if the server call fails', async () => {
    api.login.and.resolveTo({ access_token: 't1', user });
    api.logout.and.rejectWith(new Error('offline'));
    const auth = TestBed.inject(AuthService);
    await auth.login('demo', 'pw');
    await auth.logout();
    expect(auth.isLoggedIn()).toBeFalse();
    expect(sessionStorage.getItem('crag.token')).toBeNull();
  });
});
