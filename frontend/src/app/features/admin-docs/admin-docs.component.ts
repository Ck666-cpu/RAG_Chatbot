import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService, errorMessage } from '../../core/api.service';
import { IconComponent } from '../../shared/icon.component';
import { ToastService } from '../../shared/toast.service';

interface DocRow { name: string; access: string[]; }

@Component({
  selector: 'app-admin-docs',
  imports: [FormsModule, IconComponent],
  template: `
    <div class="page">
      <div class="page-head">
        <div><h1>Documents</h1><p>The knowledge base the assistant answers from. Staff only see documents assigned to them.</p></div>
        <button class="btn" (click)="load()"><app-icon name="refresh" [size]="16" /> Refresh</button>
      </div>

      <div class="card upload" [class.drag]="dragging()" (dragover)="$event.preventDefault(); dragging.set(true)"
        (dragleave)="dragging.set(false)" (drop)="onDrop($event)">
        <app-icon name="upload" [size]="22" />
        <div class="u-text">
          <strong>Upload a document</strong>
          <span class="hint">PDF, DOCX, TXT or an image (OCR), up to 50 MB. Drop a file here or choose one.</span>
        </div>
        <label class="btn primary">
          @if (uploading()) { <span class="spinner"></span> Ingesting… } @else { Choose file }
          <input type="file" class="sr-only" accept=".pdf,.docx,.txt,.png,.jpg,.jpeg,.tif,.tiff" (change)="onPick($event)" [disabled]="uploading()" />
        </label>
      </div>

      <div class="card">
        <div class="list-head">
          <div class="search"><app-icon name="search" [size]="16" />
            <input class="input" placeholder="Filter by file name" [ngModel]="filter()" (ngModelChange)="filter.set($event)" aria-label="Filter documents" /></div>
          <span class="muted">{{ visible().length }} of {{ docs().length }}</span>
        </div>

        @if (loading()) { <div class="empty"><span class="spinner"></span></div> }
        @else if (!visible().length) { <div class="empty">No documents{{ filter() ? ' match this filter' : ' yet — upload one above' }}.</div> }
        @else {
          <div class="table-wrap"><table class="table">
            <thead><tr><th>File</th><th>Staff access</th><th></th></tr></thead>
            <tbody>
              @for (d of visible(); track d.name) {
                <tr>
                  <td class="fname"><app-icon name="docs" [size]="16" /> {{ d.name }}</td>
                  <td>
                    @if (d.access.length) { <span class="badge ok">{{ d.access.length }} staff</span> }
                    @else { <span class="badge"><app-icon name="lock" [size]="12" /> Admins only</span> }
                  </td>
                  <td><div class="row-actions">
                    <button class="btn sm" (click)="editAccess(d)">Access</button>
                    <button class="btn sm danger" (click)="remove(d)"><app-icon name="trash" [size]="14" /> Delete</button>
                  </div></td>
                </tr>
                @if (editing() === d.name) {
                  <tr class="editor"><td colspan="3">
                    <p><strong>Who can read {{ d.name }}?</strong> <span class="hint">Admins and the master account can always read every document.</span></p>
                    @if (!staff().length) { <p class="muted">No staff accounts yet — create one on the Users page.</p> }
                    <div class="checks">
                      @for (u of staff(); track u) {
                        <label class="check"><input type="checkbox" [checked]="selected().has(u)" (change)="toggle(u)" /> {{ u }}</label>
                      }
                    </div>
                    <div class="row-actions left">
                      <button class="btn primary sm" (click)="saveAccess(d)">Save</button>
                      <button class="btn sm" (click)="editing.set(null)">Cancel</button>
                    </div>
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
    .upload { display: flex; align-items: center; gap: 16px; margin-bottom: 16px; border-style: dashed; flex-wrap: wrap; }
    .upload.drag { border-color: var(--accent); background: var(--accent-soft); }
    .upload > app-icon { color: var(--accent); }
    .u-text { flex: 1; display: grid; min-width: 200px; }
    .list-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 8px; }
    .search { display: flex; align-items: center; gap: 8px; flex: 1; max-width: 360px; color: var(--text-3); }
    .fname { display: flex; align-items: center; gap: 8px; font-weight: 600; word-break: break-all; }
    .editor td { background: var(--surface-2); }
    .checks { display: flex; flex-wrap: wrap; gap: 8px 18px; margin: 8px 0 12px; }
    .check { display: flex; gap: 6px; align-items: center; font-size: 14px; }
    .left { justify-content: flex-start; }
  `],
})
export class AdminDocsComponent implements OnInit {
  private api = inject(ApiService);
  private toast = inject(ToastService);

  docs = signal<DocRow[]>([]);
  staff = signal<string[]>([]);
  filter = signal('');
  loading = signal(true);
  uploading = signal(false);
  dragging = signal(false);
  editing = signal<string | null>(null);
  selected = signal<Set<string>>(new Set());

  visible = computed(() => {
    const f = this.filter().toLowerCase();
    return this.docs().filter(d => d.name.toLowerCase().includes(f));
  });

  async ngOnInit() { await this.load(); }

  async load() {
    this.loading.set(true);
    try {
      const [{ files }, users] = await Promise.all([this.api.allDocuments(), this.api.users()]);
      this.staff.set(users.filter(u => u.role === 'staff').map(u => u.username));
      const rows = await Promise.all(files.sort().map(async name => ({
        name, access: (await this.api.documentAccess(name).catch(() => ({ usernames: [] }))).usernames,
      })));
      this.docs.set(rows);
    } catch (e) {
      this.toast.error(errorMessage(e));
    } finally {
      this.loading.set(false);
    }
  }

  onPick(e: Event) {
    const input = e.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (file) this.upload(file);
  }

  onDrop(e: DragEvent) {
    e.preventDefault();
    this.dragging.set(false);
    const file = e.dataTransfer?.files?.[0];
    if (file) this.upload(file);
  }

  async upload(file: File) {
    this.uploading.set(true);
    try {
      const res = await this.api.ingest(file);
      this.toast.success(res.message || `${file.name} ingested.`);
      await this.load();
    } catch (e) {
      this.toast.error(errorMessage(e));
    } finally {
      this.uploading.set(false);
    }
  }

  editAccess(d: DocRow) {
    this.selected.set(new Set(d.access));
    this.editing.set(this.editing() === d.name ? null : d.name);
  }

  toggle(u: string) {
    this.selected.update(s => { const n = new Set(s); n.has(u) ? n.delete(u) : n.add(u); return n; });
  }

  async saveAccess(d: DocRow) {
    try {
      await this.api.setDocumentAccess(d.name, [...this.selected()]);
      this.docs.update(list => list.map(x => (x.name === d.name ? { ...x, access: [...this.selected()] } : x)));
      this.editing.set(null);
      this.toast.success('Access updated.');
    } catch (e) { this.toast.error(errorMessage(e)); }
  }

  async remove(d: DocRow) {
    if (!confirm(`Delete ${d.name} from the knowledge base?`)) return;
    try {
      await this.api.deleteDocument(d.name);
      await this.api.setDocumentAccess(d.name, []).catch(() => undefined);
      this.docs.update(list => list.filter(x => x.name !== d.name));
      this.toast.success(`${d.name} deleted.`);
    } catch (e) { this.toast.error(errorMessage(e)); }
  }
}
