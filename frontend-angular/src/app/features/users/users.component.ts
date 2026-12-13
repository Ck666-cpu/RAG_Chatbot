import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService, errorMessage } from '../../core/api.service';
import { AuthService } from '../../core/auth.service';
import { Role, User } from '../../core/models';
import { IconComponent } from '../../shared/icon.component';
import { ToastService } from '../../shared/toast.service';

@Component({
  selector: 'app-users',
  imports: [FormsModule, IconComponent],
  template: `
    <div class="page">
      <div class="page-head">
        <div><h1>Users</h1><p>{{ isMaster() ? 'Create accounts, change roles and remove users.' : 'Admins can create and edit staff accounts.' }}</p></div>
        <button class="btn primary" (click)="showCreate.set(!showCreate())"><app-icon name="plus" [size]="16" /> New user</button>
      </div>

      @if (showCreate()) {
        <form class="card create" (ngSubmit)="create()" #f="ngForm">
          <h2>New account</h2>
          <div class="cols">
            <div class="field"><label for="nu">Username</label><input id="nu" class="input" name="username" [(ngModel)]="form.username" required minlength="3" pattern="[a-zA-Z0-9_.\\-]+" /></div>
            <div class="field"><label for="nn">Full name</label><input id="nn" class="input" name="name" [(ngModel)]="form.name" required minlength="2" /></div>
            <div class="field"><label for="ne">Email</label><input id="ne" class="input" name="email" type="email" [(ngModel)]="form.email" required /></div>
            <div class="field"><label for="np">Password</label><input id="np" class="input" name="password" type="password" [(ngModel)]="form.password" required minlength="8" autocomplete="new-password" />
              <span class="hint">At least 8 characters.</span></div>
            <div class="field"><label for="nr">Role</label>
              <select id="nr" class="input" name="role" [(ngModel)]="form.role">
                <option value="staff">Staff</option>
                @if (isMaster()) { <option value="admin">Admin</option> }
              </select></div>
          </div>
          <div class="row-actions left">
            <button class="btn primary" type="submit" [disabled]="f.invalid || saving()">Create user</button>
            <button class="btn" type="button" (click)="showCreate.set(false)">Cancel</button>
          </div>
        </form>
      }

      <div class="card">
        @if (loading()) { <div class="empty"><span class="spinner"></span></div> }
        @else {
          <div class="table-wrap"><table class="table">
            <thead><tr><th>User</th><th>Role</th><th>Last login</th><th></th></tr></thead>
            <tbody>
              @for (u of users(); track u.username) {
                <tr>
                  <td><div class="who"><strong>{{ u.name }}</strong><span class="muted">{{ u.username }} · {{ u.email }}</span></div></td>
                  <td>
                    @if (isMaster() && u.username !== me()) {
                      <select class="input role" [ngModel]="u.role" (ngModelChange)="changeRole(u, $event)" [attr.aria-label]="'Role for ' + u.username">
                        <option value="staff">staff</option><option value="admin">admin</option><option value="master">master</option>
                      </select>
                    } @else { <span class="badge" [class]="u.role">{{ u.role }}</span> }
                  </td>
                  <td class="muted">{{ u.last_login || 'never' }}</td>
                  <td><div class="row-actions">
                    @if (canEdit(u)) { <button class="btn sm" (click)="startEdit(u)">Edit</button> }
                    @if (isMaster() && u.username !== me()) { <button class="btn sm danger" (click)="remove(u)">Delete</button> }
                  </div></td>
                </tr>
                @if (editing()?.username === u.username) {
                  <tr class="editor"><td colspan="4">
                    <form class="cols" (ngSubmit)="saveEdit(u)">
                      <div class="field"><label>Full name</label><input class="input" name="en" [(ngModel)]="edit.name" /></div>
                      <div class="field"><label>Email</label><input class="input" name="ee" type="email" [(ngModel)]="edit.email" /></div>
                      <div class="field"><label>New password</label><input class="input" name="ep" type="password" [(ngModel)]="edit.password" placeholder="Leave blank to keep" autocomplete="new-password" /></div>
                      <div class="row-actions left end"><button class="btn primary sm" type="submit">Save</button><button class="btn sm" type="button" (click)="editing.set(null)">Cancel</button></div>
                    </form>
                  </td></tr>
                }
              }
            </tbody>
          </table></div>
        }
      </div>
    </div>
  `,
  styles: [`
    .create { margin-bottom: 16px; }
    .cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 0 14px; align-items: end; }
    .who { display: grid; } .who .muted { font-size: 13px; }
    .role { height: 32px; width: auto; }
    .editor td { background: var(--surface-2); }
    .left { justify-content: flex-start; } .end { margin-bottom: 14px; }
  `],
})
export class UsersComponent implements OnInit {
  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);

  users = signal<User[]>([]);
  loading = signal(true);
  saving = signal(false);
  showCreate = signal(false);
  editing = signal<User | null>(null);
  form = { username: '', name: '', email: '', password: '', role: 'staff' as Role };
  edit = { name: '', email: '', password: '' };

  isMaster = computed(() => this.auth.role() === 'master');
  me = computed(() => this.auth.user()?.username);

  async ngOnInit() { await this.load(); }

  async load() {
    this.loading.set(true);
    try { this.users.set(await this.api.users()); } catch (e) { this.toast.error(errorMessage(e)); } finally { this.loading.set(false); }
  }

  canEdit(u: User) { return this.isMaster() || u.role === 'staff' || u.username === this.me(); }

  async create() {
    this.saving.set(true);
    try {
      await this.api.createUser(this.form);
      this.toast.success(`Created ${this.form.username}.`);
      this.form = { username: '', name: '', email: '', password: '', role: 'staff' };
      this.showCreate.set(false);
      await this.load();
    } catch (e) { this.toast.error(errorMessage(e)); } finally { this.saving.set(false); }
  }

  startEdit(u: User) {
    this.edit = { name: u.name, email: u.email, password: '' };
    this.editing.set(this.editing()?.username === u.username ? null : u);
  }

  async saveEdit(u: User) {
    const body: { name?: string; email?: string; password?: string } = {};
    if (this.edit.name && this.edit.name !== u.name) body.name = this.edit.name;
    if (this.edit.email && this.edit.email !== u.email) body.email = this.edit.email;
    if (this.edit.password) body.password = this.edit.password;
    if (!Object.keys(body).length) { this.editing.set(null); return; }
    try { await this.api.updateUser(u.username, body); this.toast.success('Saved.'); this.editing.set(null); await this.load(); }
    catch (e) { this.toast.error(errorMessage(e)); }
  }

  async changeRole(u: User, role: Role) {
    if (role === u.role) return;
    try { await this.api.updateRole(u.username, role); this.toast.success(`${u.username} is now ${role}.`); }
    catch (e) { this.toast.error(errorMessage(e)); }
    await this.load();
  }

  async remove(u: User) {
    if (!confirm(`Delete ${u.username}? Their chats are deleted too.`)) return;
    try { await this.api.deleteUser(u.username); this.toast.success(`Deleted ${u.username}.`); await this.load(); }
    catch (e) { this.toast.error(errorMessage(e)); }
  }
}
