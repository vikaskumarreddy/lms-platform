import { Injectable, signal } from '@angular/core';

export interface ToastMessage {
  id: number;
  text: string;
  level: 'success' | 'error' | 'info' | 'warning';
}

@Injectable({ providedIn: 'root' })
export class ToastService {
  private nextId = 1;
  toasts = signal<ToastMessage[]>([]);

  show(text: string, level: ToastMessage['level'] = 'info', ms = 4200) {
    const id = this.nextId++;
    this.toasts.update((list) => [...list, { id, text, level }]);
    setTimeout(() => this.dismiss(id), ms);
  }

  dismiss(id: number) {
    this.toasts.update((list) => list.filter((t) => t.id !== id));
  }
}
