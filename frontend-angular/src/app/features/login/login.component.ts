import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { ApiService, errorMessage } from '../../core/api.service';
import { AuthService } from '../../core/auth.service';
import { DemoInfo } from '../../core/models';
import { IconComponent } from '../../shared/icon.component';

@Component({
  selector: 'app-login',
  imports: [FormsModule, IconComponent],
  templateUrl: './login.component.html',
  styleUrl: './login.component.scss',
})
export class LoginComponent implements OnInit {
  private auth = inject(AuthService);
  private api = inject(ApiService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  username = '';
  password = '';
  loading = signal(false);
  error = signal<string | null>(null);
  demo = signal<DemoInfo | null>(null);

  async ngOnInit() {
    if (this.route.snapshot.queryParamMap.get('expired')) this.error.set('Your session expired. Please sign in again.');
    try { this.demo.set(await this.api.demoInfo()); } catch { /* optional */ }
  }

  useDemo() {
    const d = this.demo();
    if (!d?.username || !d.password) return;
    this.username = d.username;
    this.password = d.password;
    this.submit();
  }

  async submit() {
    if (!this.username || !this.password || this.loading()) return;
    this.loading.set(true);
    this.error.set(null);
    try {
      await this.auth.login(this.username.trim(), this.password);
      await this.router.navigate(['/chat']);
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.loading.set(false);
    }
  }
}
