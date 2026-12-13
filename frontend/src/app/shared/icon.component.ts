import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

// stroke icons (24x24, 2px stroke), drawn for this app
const PATHS: Record<string, string> = {
  chat: 'M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z',
  plus: 'M12 5v14M5 12h14',
  send: 'M5 12h13M12 5l7 7-7 7',
  stop: 'M7 7h10v10H7z',
  pin: 'M9 4h6l-1 6 3 3H7l3-3-1-6zM12 13v7',
  edit: 'M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4',
  trash: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13',
  logout: 'M15 4h4v16h-4M10 16l-4-4 4-4M6 12h10',
  docs: 'M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6',
  users: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-6 7-6s7 2 7 6M17 11a3 3 0 1 0 0-6M22 20c0-3-2-5-5-5',
  logs: 'M5 4h14v16H5zM9 8h6M9 12h6M9 16h3',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3zM9 12l2 2 4-4',
  up: 'M7 10v10H4V10h3zM7 10l4-7c2 0 3 1 3 3l-1 4h6l-2 10H7',
  down: 'M7 14V4H4v10h3zM7 14l4 7c2 0 3-1 3-3l-1-4h6l-2-10H7',
  download: 'M12 4v11M7 10l5 5 5-5M5 20h14',
  refresh: 'M20 12a8 8 0 1 1-3-6.2M20 4v5h-5',
  chart: 'M4 20V10M10 20V4M16 20v-7M22 20H2',
  summary: 'M5 5h14M5 10h14M5 15h9M5 20h6',
  upload: 'M12 20V9M7 14l5-5 5 5M5 4h14',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM21 21l-5-5',
  lock: 'M6 11h12v10H6zM9 11V7a3 3 0 0 1 6 0v4',
  close: 'M6 6l12 12M18 6L6 18',
  menu: 'M4 6h16M4 12h16M4 18h16',
  check: 'M5 12l5 5 9-10',
  pinmap: 'M12 21s-7-6-7-12a7 7 0 0 1 14 0c0 6-7 12-7 12zM12 11a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',
  chevron: 'M9 6l6 6-6 6',
};

@Component({
  selector: 'app-icon',
  template: `<svg [attr.width]="size()" [attr.height]="size()" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path [attr.d]="d()" /></svg>`,
  styles: [':host{display:inline-flex;flex:none;line-height:0}'],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class IconComponent {
  name = input.required<string>();
  size = input(18);
  d = computed(() => PATHS[this.name()] ?? '');
}
