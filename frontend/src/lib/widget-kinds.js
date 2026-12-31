// Tipos de widget do Início e o componente de cada um. HomeWidgets e a
// grade customizável [C23] usam o mesmo mapa: widget novo entra num lugar só.
import NotesWidget from '../components/widgets/NotesWidget.svelte';
import StatusWidget from '../components/widgets/StatusWidget.svelte';
import WeatherWidget from '../components/widgets/WeatherWidget.svelte';
import ClockWidget from '../components/widgets/ClockWidget.svelte';
import FeedWidget from '../components/widgets/FeedWidget.svelte';
import MinecraftWidget from '../components/widgets/MinecraftWidget.svelte';
import TrelloWidget from '../components/widgets/TrelloWidget.svelte';
import UptimeKumaWidget from '../components/widgets/UptimeKumaWidget.svelte';
import CalendarWidget from '../components/widgets/CalendarWidget.svelte';
import LinkWidget from '../components/widgets/LinkWidget.svelte';
import TasksWidget from '../components/widgets/TasksWidget.svelte';
import PomodoroWidget from '../components/widgets/PomodoroWidget.svelte';
import ImageWidget from '../components/widgets/ImageWidget.svelte';
import AlertsWidget from '../components/widgets/AlertsWidget.svelte';
import RatesWidget from '../components/widgets/RatesWidget.svelte';
import QrWidget from '../components/widgets/QrWidget.svelte';
import VikunjaWidget from '../components/widgets/VikunjaWidget.svelte';
import GithubWidget from '../components/widgets/GithubWidget.svelte';
import CountdownWidget from '../components/widgets/CountdownWidget.svelte';

export const WIDGET_KINDS = { weather: WeatherWidget, notes: NotesWidget, clock: ClockWidget, countdown: CountdownWidget, feed: FeedWidget, minecraft: MinecraftWidget, trello: TrelloWidget, 'uptime-kuma': UptimeKumaWidget, calendar: CalendarWidget, github: GithubWidget, link: LinkWidget, tasks: TasksWidget, pomodoro: PomodoroWidget, image: ImageWidget, alerts: AlertsWidget, rates: RatesWidget, qrcode: QrWidget, vikunja: VikunjaWidget };
