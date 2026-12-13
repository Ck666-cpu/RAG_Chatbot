import { Routes } from '@angular/router';
import { authGuard, guestGuard, roleGuard } from './core/guards';

export const routes: Routes = [
  { path: 'login', canActivate: [guestGuard], loadComponent: () => import('./features/login/login.component').then(m => m.LoginComponent) },
  {
    path: '',
    canActivate: [authGuard],
    loadComponent: () => import('./features/shell/shell.component').then(m => m.ShellComponent),
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'chat' },
      { path: 'chat', title: 'Chat', loadComponent: () => import('./features/chat/chat.component').then(m => m.ChatComponent) },
      { path: 'documents', title: 'Documents', canActivate: [roleGuard('admin', 'master')], loadComponent: () => import('./features/admin-docs/admin-docs.component').then(m => m.AdminDocsComponent) },
      { path: 'users', title: 'Users', canActivate: [roleGuard('admin', 'master')], loadComponent: () => import('./features/users/users.component').then(m => m.UsersComponent) },
      { path: 'logs', title: 'System logs', canActivate: [roleGuard('master')], loadComponent: () => import('./features/logs/logs.component').then(m => m.LogsComponent) },
      { path: 'metrics', title: 'Metrics', canActivate: [roleGuard('admin', 'master')], loadComponent: () => import('./features/metrics/metrics.component').then(m => m.MetricsComponent) },
    ],
  },
  { path: '**', redirectTo: '' },
];
