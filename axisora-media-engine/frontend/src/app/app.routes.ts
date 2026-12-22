import { Routes } from '@angular/router';
import { authGuard } from './core/auth.service';
import { ShellComponent } from './layout/shell.component';
import { LoginComponent } from './pages/login.component';
import { DashboardComponent } from './pages/dashboard.component';
import { ResearchComponent } from './pages/research.component';
import { TracksComponent } from './pages/tracks.component';
import { ContentComponent } from './pages/content.component';
import { CharactersComponent } from './pages/characters.component';
import { FilmmakerComponent } from './pages/filmmaker.component';
import { StudioEditorComponent } from './pages/studio-editor.component';
import { VideosComponent } from './pages/videos.component';
import { PublishingComponent } from './pages/publishing.component';
import { AnalyticsComponent } from './pages/analytics.component';
import { BudgetComponent } from './pages/budget.component';
import { AutomationComponent } from './pages/automation.component';
import { SettingsComponent } from './pages/settings.component';

export const routes: Routes = [
  { path: 'login', component: LoginComponent },
  {
    path: '',
    component: ShellComponent,
    canActivate: [authGuard],
    children: [
      { path: '', component: DashboardComponent },
      { path: 'tracks', component: TracksComponent },
      { path: 'research', component: ResearchComponent },
      { path: 'content', component: ContentComponent },
      { path: 'characters', component: CharactersComponent },
      { path: 'filmmaker', component: FilmmakerComponent },
      { path: 'studio-editor', component: StudioEditorComponent },
      { path: 'videos', component: VideosComponent },
      { path: 'publishing', component: PublishingComponent },
      { path: 'analytics', component: AnalyticsComponent },
      { path: 'budget', component: BudgetComponent },
      { path: 'automation', component: AutomationComponent },
      { path: 'settings', component: SettingsComponent },
    ],
  },
  { path: '**', redirectTo: '' },
];
