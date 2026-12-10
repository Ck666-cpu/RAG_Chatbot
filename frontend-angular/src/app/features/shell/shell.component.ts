import { Component, computed, inject, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from '../../core/auth.service';
import { Role } from '../../core/models';
import { IconComponent } from '../../shared/icon.component';

interface NavItem { path: string; label: string; icon: string; roles: Role[]; }

const NAV: NavItem[] = [
  { path: '/chat', label: 'Chat', icon: 'chat', roles: ['staff', 'admin', 'master'] },
  { path: '/documents', label: 'Documents', icon: 'docs', roles: ['admin', 'master'] },
  { path: '/users', label: 'Users', icon: 'users', roles: ['admin', 'master'] },
  { path: '/metrics', label: 'Metrics', icon: 'shield', roles: ['admin', 'master'] },
  { path: '/logs', label: 'System logs', icon: 'logs', roles: ['master'] },
];

@Component({
  selector: 'app-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, IconComponent],
  template: `
    <div class="layout" [class.open]="menuOpen()">
      <nav class="rail" aria-label="Main">
        <div class="brand"><span class="mark"><app-icon name="pinmap" [size]="18" /></span><span>KL Assistant</span></div>
        <div class="links">
          @for (item of nav(); track item.path) {
            <a [routerLink]="item.path" routerLinkActive="on" (click)="menuOpen.set(false)">
              <app-icon [name]="item.icon" /> <span>{{ item.label }}</span>
            </a>
          }
        </div>
        <div class="me">
          <div class="avatar">{{ initials() }}</div>
          <div class="who">
            <div class="name">{{ auth.user()?.name }}</div>
            <span class="badge" [class]="auth.role()">{{ auth.role() }}</span>
          </div>
          <button class="btn ghost icon" (click)="auth.logout()" title="Sign out" aria-label="Sign out"><app-icon name="logout" /></button>
        </div>
      </nav>
      <button class="btn icon menu" (click)="menuOpen.set(!menuOpen())" aria-label="Menu"><app-icon name="menu" /></button>
      <div class="scrim" (click)="menuOpen.set(false)"></div>
      <main class="content"><router-outlet /></main>
    </div>
  `,
  styles: [`
    .layout { display: grid; grid-template-columns: 232px 1fr; height: 100vh; }
    .rail { background: var(--surface); border-right: 1px solid var(--border); display: flex; flex-direction: column; padding: 18px 14px; gap: 18px; z-index: 30; }
    .brand { display: flex; align-items: center; gap: 10px; font-weight: 800; padding: 4px 6px 10px; }
    .mark { width: 30px; height: 30px; border-radius: 9px; display: grid; place-items: center; background: var(--accent); color: var(--accent-ink); }
    .links { display: grid; gap: 2px; }
    .links a { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 10px; color: var(--text-2); text-decoration: none; font-weight: 600; font-size: 14px; }
    .links a:hover { background: var(--surface-2); color: var(--text); }
    .links a.on { background: var(--accent-soft); color: var(--accent); }
    .me { margin-top: auto; display: flex; align-items: center; gap: 10px; padding-top: 14px; border-top: 1px solid var(--border); }
    .avatar { width: 36px; height: 36px; border-radius: 50%; background: var(--surface-3); display: grid; place-items: center; font-weight: 800; font-size: 13px; flex: none; }
    .who { min-width: 0; flex: 1; } .name { font-weight: 700; font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .content { overflow: auto; min-width: 0; display: flex; flex-direction: column; }
    .menu, .scrim { display: none; }
    @media (max-width: 860px) {
      .layout { grid-template-columns: 1fr; }
      .rail { position: fixed; inset: 0 auto 0 0; width: 250px; transform: translateX(-100%); transition: transform .2s; box-shadow: var(--shadow); }
      .layout.open .rail { transform: none; }
      .menu { display: inline-flex; position: fixed; top: 10px; left: 10px; z-index: 20; }
      .layout.open .scrim { display: block; position: fixed; inset: 0; background: rgba(0,0,0,.35); z-index: 25; }
    }
  `],
})
export class ShellComponent {
  auth = inject(AuthService);
  menuOpen = signal(false);
  nav = computed(() => NAV.filter(n => this.auth.hasRole(...n.roles)));
  initials = computed(() => (this.auth.user()?.name || '?').split(/\s+/).map(p => p[0]).slice(0, 2).join('').toUpperCase());
}
